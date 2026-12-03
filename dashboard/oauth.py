"""Minimal Discord OAuth identify flow for the dashboard."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlencode

import httpx

from utils.discord_membership import discord_id, validate_member


DISCORD_AUTHORIZE_URL = "https://discord.com/oauth2/authorize"
DISCORD_TOKEN_URL = "https://discord.com/api/oauth2/token"
DISCORD_USER_URL = "https://discord.com/api/users/@me"
DISCORD_CURRENT_MEMBER_URL = "https://discord.com/api/users/@me/guilds/{guild_id}/member"
DISCORD_GUILD_MEMBER_URL = "https://discord.com/api/v10/guilds/{guild_id}/members/{user_id}"


class DiscordOAuthError(RuntimeError):
    pass


async def fetch_session_member(guild_id: str, user_id: str) -> dict[str, Any]:
    """Refresh membership with the bot credential, independent of the OAuth grant."""
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token or not discord_id(guild_id) or not discord_id(user_id):
        raise DiscordOAuthError("Discord membership refresh is unavailable.")
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(DISCORD_GUILD_MEMBER_URL.format(guild_id=guild_id, user_id=user_id),
                                        headers={"Authorization": f"Bot {token}"})
            if response.status_code == 404 and response.json().get("code") == 10007:
                raise PermissionError("Your Discord account is no longer a member of the server.")
            response.raise_for_status()
            member = validate_member(response.json(), user_id)
    except (httpx.HTTPError, AttributeError, KeyError, ValueError, TypeError) as error:
        raise DiscordOAuthError("Discord membership refresh is unavailable.") from error
    if member.get("pending") or member["user"].get("bot"):
        raise PermissionError("Current Discord membership is required.")
    return member


def discord_oauth_configured() -> bool:
    mode = os.getenv("DASHBOARD_AUTH_MODE", "").strip().casefold()
    return mode in {"discord", "hybrid"} and all(
        os.getenv(name, "").strip()
        for name in (
            "DISCORD_OAUTH_CLIENT_ID",
            "DISCORD_OAUTH_CLIENT_SECRET",
            "DISCORD_OAUTH_REDIRECT_URI",
            "GUILD_ID",
        )
    )


def discord_authorize_url(state: str) -> str:
    if not discord_oauth_configured():
        raise DiscordOAuthError("Discord login is not configured.")
    parameters = {
        "client_id": os.getenv("DISCORD_OAUTH_CLIENT_ID", "").strip(),
        "redirect_uri": os.getenv("DISCORD_OAUTH_REDIRECT_URI", "").strip(),
        "response_type": "code",
        "scope": "identify guilds.members.read",
        "state": state,
    }
    return f"{DISCORD_AUTHORIZE_URL}?{urlencode(parameters)}"


async def fetch_discord_identity(code: str) -> dict[str, Any]:
    if not discord_oauth_configured():
        raise DiscordOAuthError("Discord login is not configured.")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            token_response = await client.post(
                DISCORD_TOKEN_URL,
                data={
                    "client_id": os.getenv("DISCORD_OAUTH_CLIENT_ID", "").strip(),
                    "client_secret": os.getenv(
                        "DISCORD_OAUTH_CLIENT_SECRET",
                        "",
                    ).strip(),
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": os.getenv(
                        "DISCORD_OAUTH_REDIRECT_URI",
                        "",
                    ).strip(),
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            token_response.raise_for_status()
            token_data = token_response.json()
            if not isinstance(token_data, dict):
                raise DiscordOAuthError("Discord token exchange failed.")
            access_token = token_data.get("access_token")
            if not isinstance(access_token, str):
                raise DiscordOAuthError("Discord token exchange failed.")
            access_token = access_token.strip()
            if not access_token:
                raise DiscordOAuthError("Discord token exchange failed.")
            identity_response = await client.get(
                DISCORD_USER_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            identity_response.raise_for_status()
            identity = identity_response.json()
            guild_id = os.getenv("GUILD_ID", "").strip()
            member_response = await client.get(
                DISCORD_CURRENT_MEMBER_URL.format(guild_id=guild_id),
                headers={"Authorization": f"Bearer {access_token}"},
            )
            member_response.raise_for_status()
            member = member_response.json()
    except DiscordOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DiscordOAuthError("Discord login could not be completed.") from exc
    if not isinstance(identity, dict) or not discord_id(identity.get("id")):
        raise DiscordOAuthError("Discord identity could not be verified.")
    try:
        if isinstance(member, dict) and "user" not in member:
            member = {**member, "user": identity}
        member = validate_member(member, identity["id"])
    except ValueError as exc:
        raise DiscordOAuthError("Discord server membership could not be verified.") from exc
    identity["_guild_id"] = guild_id
    identity["_guild_member"] = member
    return identity
