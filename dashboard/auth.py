from __future__ import annotations

import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Request
from starlette.concurrency import run_in_threadpool

from dashboard.oauth import fetch_session_member
from dashboard.rbac import permissions_for_user, role_names_for_user
from dashboard.users import authenticate_password, get_user_by_id, revoke_discord_verification, upsert_discord_user


SESSION_USER_KEY = "dashboard_user"
SESSION_USERNAME_KEY = "dashboard_username"
SESSION_USER_ID_KEY = "dashboard_user_id"
SESSION_ROLE_KEY = "dashboard_role"
SESSION_PROVIDER_KEY = "auth_provider"
SESSION_DISCORD_USER_ID_KEY = "discord_user_id"
CSRF_TOKEN_KEY = "csrf_token"
OAUTH_STATE_KEY = "discord_oauth_state"
OAUTH_STATE_ISSUED_KEY = "discord_oauth_issued_at"
MCP_OAUTH_PENDING_KEY = "garden_mcp_oauth_pending"


def bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        return max(minimum, min(int(os.getenv(name, str(default))), maximum))
    except ValueError:
        return default


def session_max_age() -> int:
    return 86400 * bounded_env_int("DASHBOARD_SESSION_DAYS", 7, 1, 30)


def configured_username() -> str:
    return os.getenv("DASHBOARD_USERNAME", "admin")


def credentials_are_valid(username: str, password: str) -> bool:
    return authenticate_password(username, password) is not None


def login_user(
    request: Request,
    user: dict | None = None,
    *,
    auth_provider: str = "password",
) -> None:
    if user is None:
        user = authenticate_password(
            configured_username(),
            os.getenv("DASHBOARD_PASSWORD", ""),
        )
    if user is None:
        raise ValueError("Dashboard user could not be authenticated.")
    request.session.clear()
    display_name = (
        user.get("discord_global_name")
        or user.get("discord_username")
        or user.get("username")
        or "dashboard"
    )
    request.session[SESSION_USER_ID_KEY] = int(user["id"])
    request.session[SESSION_USER_KEY] = str(display_name)
    request.session[SESSION_USERNAME_KEY] = str(display_name)
    role = str(user.get("role") or "viewer").casefold()
    request.session[SESSION_ROLE_KEY] = (
        role if role in {"owner", "admin", "viewer"} else "viewer"
    )
    request.session[SESSION_PROVIDER_KEY] = auth_provider
    discord_user_id = user.get("discord_user_id")
    if discord_user_id:
        request.session[SESSION_DISCORD_USER_ID_KEY] = str(discord_user_id)
        request.session["discord_verified_at"] = str(
            user.get("discord_verified_at") or ""
        )
    else:
        request.session.pop(SESSION_DISCORD_USER_ID_KEY, None)


def logout_user(request: Request) -> None:
    request.session.clear()


def _database_user(request: Request) -> dict | None:
    cached = getattr(request.state, "dashboard_database_user", None)
    if cached is not None:
        return cached or None
    try:
        user_id = int(request.session.get(SESSION_USER_ID_KEY) or 0)
    except (TypeError, ValueError):
        user_id = 0
    user = get_user_by_id(user_id) if user_id else None
    if user is None or str(user.get("status") or "").casefold() != "active":
        # A signed, unauthenticated OAuth continuation is not an identity.
        # Preserve it only for a new login; an invalid/revoked session must
        # still be cleared completely.
        pending_mcp = request.session.get(MCP_OAUTH_PENDING_KEY) if SESSION_USER_ID_KEY not in request.session else None
        request.session.clear()
        if isinstance(pending_mcp, dict):
            request.session[MCP_OAUTH_PENDING_KEY] = pending_mcp
        request.state.dashboard_database_user = {}
        return None
    if str(user.get("auth_provider") or "").casefold() == "discord":
        if str(user.get("discord_verification_status") or "").casefold() != "verified":
            request.session.clear()
            request.state.dashboard_database_user = {}
            return None
    request.state.dashboard_database_user = user
    return user


def discord_recheck_due(user: dict) -> bool:
    try:
        verified = datetime.fromisoformat(str(user.get("discord_verified_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return True
    if verified.tzinfo is None:
        verified = verified.replace(tzinfo=timezone.utc)
    minutes = bounded_env_int("DASHBOARD_DISCORD_REVERIFY_MINUTES", 60, 5, 1440)
    age = datetime.now(timezone.utc) - verified
    return age < timedelta(0) or age >= timedelta(minutes=minutes)


async def refresh_discord_session(request: Request) -> None:
    if SESSION_USER_ID_KEY not in request.session:
        return
    user = _database_user(request)
    if not user or user.get("auth_provider") != "discord":
        return
    guild = os.getenv("GUILD_ID", "").strip()
    member_id = str(user.get("discord_user_id") or "")
    scope_changed = str(user.get("discord_guild_id") or "") not in {"", guild}
    if not scope_changed and not discord_recheck_due(user):
        return
    if request.session.get(SESSION_PROVIDER_KEY) != "discord" or request.session.get(SESSION_DISCORD_USER_ID_KEY) != member_id:
        logout_user(request)
        request.state.dashboard_database_user = {}
        return
    account = (int(user["id"]), user.get("discord_verified_at"))
    try:
        member = await fetch_session_member(guild, member_id)
        refreshed = await run_in_threadpool(
            upsert_discord_user, {**member["user"], "_guild_id": guild, "_guild_member": member}, refresh=account,
        )
    except PermissionError:
        await run_in_threadpool(revoke_discord_verification, *account)
        logout_user(request)
        request.state.dashboard_database_user = {}
    else:
        request.state.dashboard_database_user = refreshed
        request.session["discord_verified_at"] = refreshed["discord_verified_at"]


def is_authenticated(request: Request) -> bool:
    return _database_user(request) is not None


def current_user(request: Request) -> dict:
    database_user = _database_user(request)
    if database_user is None:
        return {}
    user_id = int(database_user["id"])
    display_name = (
        database_user.get("discord_global_name")
        or database_user.get("discord_username")
        or database_user.get("username")
        or "dashboard"
    )
    role_names = role_names_for_user(user_id)
    return {
        "id": user_id,
        "username": str(display_name),
        "role": role_names[0] if role_names else str(database_user.get("role") or "viewer"),
        "roles": role_names,
        "auth_provider": str(database_user.get("auth_provider") or "password"),
        "discord_user_id": database_user.get("discord_user_id"),
        "access_source": str(database_user.get("access_source") or "legacy"),
    }


def has_write_access(request: Request) -> bool:
    return any(
        permission.endswith(".manage")
        or permission in {"bot.restart", "access.manage", "discord_metadata.refresh"}
        for permission in current_permissions(request)
    )


def is_admin(request: Request) -> bool:
    return has_permission(request, "access.manage")


def can_manage_mcp(request: Request) -> bool:
    """Only the protected password Owner, never a delegated role assignment."""
    user = _database_user(request)
    return bool(user and request.session.get(SESSION_PROVIDER_KEY) == "password"
                and user.get("role") == "owner" and user.get("auth_provider") == "password"
                and user.get("access_source") == "legacy")


def current_permissions(request: Request) -> set[str]:
    user = _database_user(request)
    if user is None:
        return set()
    cached = getattr(request.state, "dashboard_permissions", None)
    if cached is None:
        cached = permissions_for_user(int(user["id"]))
        request.state.dashboard_permissions = cached
    return set(cached)


def has_permission(request: Request, permission: str) -> bool:
    return str(permission) in current_permissions(request)


def csrf_token(request: Request) -> str:
    token = request.session.get(CSRF_TOKEN_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        request.session[CSRF_TOKEN_KEY] = token
    return str(token)


def csrf_is_valid(request: Request, submitted_token: str) -> bool:
    expected_token = str(request.session.get(CSRF_TOKEN_KEY, ""))
    return (
        bool(expected_token)
        and submitted_token.isascii()
        and hmac.compare_digest(expected_token, submitted_token)
    )
