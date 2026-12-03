"""OAuth discovery, protected owner consent, and machine token exchange."""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
from urllib.parse import urlencode, urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from dashboard.auth import can_manage_mcp, csrf_is_valid, current_user, is_authenticated
from dashboard.mcp_manager import TOOL_LABELS
from dashboard.mcp_oauth import (
    AUTHORIZATION_PATH, CALLBACK, CONSENT_PATH, PENDING_KEY, RESOURCE_METADATA_PATH,
    RESOURCE_METADATA_ROOT, SERVER_METADATA_PATH, TOKEN_PATH, OAuthError, OAuthStore,
    parse_authorization, parse_client_auth, pending_valid, resource_metadata, server_metadata,
)
from scripts.broeden_mcp import ToolError

LOG = logging.getLogger(__name__)
_TOKEN_IN_FLIGHT = threading.BoundedSemaphore(4)


def oauth_error(error, status=None):
    status = status or (401 if error.code == "invalid_client" else 400)
    headers = {"Cache-Control": "private, no-store", "Pragma": "no-cache"}
    if status == 401:
        headers["WWW-Authenticate"] = 'Basic realm="Bro Eden OAuth"'
    return JSONResponse({"error": error.code, "error_description": str(error)}, status_code=status, headers=headers)


def unique_fields(values):
    if len(values) > 20:
        raise OAuthError()
    result = {}
    for key, value in values.multi_items():
        if key in result or not isinstance(value, str) or len(value) > 2048:
            raise OAuthError("invalid_request", "Duplicate or invalid OAuth parameters.")
        result[key] = value
    return result


def install_mcp_oauth_routes(app, templates, template_context, dashboard_enabled, dashboard_public_url):
    def origin():
        value = dashboard_public_url()
        return value if value and urlsplit(value).scheme == "https" else ""

    def require_https(request):
        canonical = origin()
        if not dashboard_enabled() or not canonical:
            raise HTTPException(404, "OAuth unavailable.")
        if request.url.scheme != "https" or request.url.netloc.lower() != urlsplit(canonical).netloc.lower():
            raise HTTPException(403, "Use the canonical Garden HTTPS URL.")
        return canonical

    def unavailable():
        return oauth_error(OAuthError("temporarily_unavailable", "OAuth is unavailable. Check The Garden MCP settings."), 503)

    def consent_context(request, canonical):
        pending = request.session.get(PENDING_KEY)
        if not pending_valid(pending, canonical + "/mcp"):
            request.session.pop(PENDING_KEY, None)
            raise HTTPException(400, "OAuth request expired. Restart the connection in ChatGPT.")
        if not can_manage_mcp(request):
            request.session.pop(PENDING_KEY, None)
            raise HTTPException(403, "Use the protected password-authenticated Garden Owner account.")
        owner_id, revision, scope = OAuthStore().authorization_info(pending["client_id"])
        if owner_id != current_user(request)["id"] or revision != pending["revision"]:
            request.session.pop(PENDING_KEY, None)
            raise HTTPException(403, "The owner or scope changed. Restart the connection in ChatGPT.")
        return pending, owner_id, scope

    @app.get(RESOURCE_METADATA_PATH)
    @app.get(RESOURCE_METADATA_ROOT)
    def oauth_resource_metadata(request: Request):
        return resource_metadata(require_https(request))

    @app.get(SERVER_METADATA_PATH)
    def oauth_server_metadata(request: Request):
        return server_metadata(require_https(request))

    @app.get(AUTHORIZATION_PATH, name="mcp_oauth_authorize")
    async def authorize(request: Request):
        canonical = require_https(request)
        try:
            pending = parse_authorization(unique_fields(request.query_params), canonical + "/mcp")
            _, revision, _ = await run_in_threadpool(OAuthStore().authorization_info, pending["client_id"])
            pending["revision"] = revision
        except OAuthError as error:
            # Never redirect to an unvalidated client/callback.
            return oauth_error(error, 400)
        except (OSError, sqlite3.Error, ValueError, ToolError):
            LOG.warning("MCP OAuth authorization request unavailable")
            return unavailable()
        authenticated = is_authenticated(request)
        if authenticated:
            if not can_manage_mcp(request):
                request.session.pop(PENDING_KEY, None)
                raise HTTPException(403, "Sign out and use the protected password-authenticated Garden Owner account.")
            request.session[PENDING_KEY] = pending
            return RedirectResponse(request.url_for("mcp_oauth_consent"), status_code=303)
        request.session[PENDING_KEY] = pending
        return RedirectResponse(request.url_for("login_page"), status_code=303)

    @app.get(CONSENT_PATH, name="mcp_oauth_consent")
    def consent_page(request: Request):
        canonical = require_https(request)
        if not is_authenticated(request):
            return RedirectResponse(request.url_for("login_page"), status_code=303)
        try:
            pending, owner_id, scope = consent_context(request, canonical)
        except OAuthError as error:
            return oauth_error(error, 403)
        except (OSError, sqlite3.Error, ValueError, ToolError):
            return unavailable()
        return templates.TemplateResponse(request=request, name="mcp_oauth_consent.html",
            context=template_context(request, page_title="Authorize Bro Eden", scope=scope,
                                     oauth_nonce=pending["nonce"], tool_labels=TOOL_LABELS))

    @app.post(CONSENT_PATH, name="mcp_oauth_decide")
    async def consent(request: Request):
        canonical = require_https(request)
        form = await request.form()
        if not csrf_is_valid(request, str(form.get("csrf", ""))):
            raise HTTPException(400, "Invalid CSRF token.")
        try:
            pending, owner_id, _ = await run_in_threadpool(consent_context, request, canonical)
            if form.get("nonce") != pending["nonce"] or form.get("decision") not in {"approve", "deny"}:
                raise HTTPException(400, "Invalid OAuth consent request.")
            if form.get("decision") == "approve":
                if form.get("reviewed") != "yes":
                    raise HTTPException(400, "Confirm that you reviewed and approve the data scope.")
                code = await run_in_threadpool(OAuthStore().issue_code, pending, owner_id)
                params = {"code": code}
            else:
                params = {"error": "access_denied"}
        except OAuthError as error:
            request.session.pop(PENDING_KEY, None)
            return oauth_error(error, 403)
        except (OSError, sqlite3.Error, ValueError, ToolError):
            request.session.pop(PENDING_KEY, None)
            return unavailable()
        request.session.pop(PENDING_KEY, None)
        # Exact registered redirect, never a client-controlled redirect URL.
        return RedirectResponse(CALLBACK + "?" + urlencode({**params, "state": pending["state"], "iss": canonical}), status_code=303)

    @app.post(TOKEN_PATH, name="mcp_oauth_token")
    async def token(request: Request):
        canonical = require_https(request)
        if request.url.query:
            return oauth_error(OAuthError())
        origins = request.headers.getlist("origin")
        if origins and origins not in ([canonical], ["https://chatgpt.com"]):
            return oauth_error(OAuthError("invalid_request", "Invalid OAuth request origin."), 403)
        if request.headers.get("content-type", "").split(";", 1)[0].lower().strip() != "application/x-www-form-urlencoded":
            return oauth_error(OAuthError("invalid_request", "Use a URL-encoded token request."), 415)
        if not _TOKEN_IN_FLIGHT.acquire(blocking=False):
            return JSONResponse({"error": "temporarily_unavailable"}, status_code=429, headers={"Retry-After":"5"})
        try:
            raw = await asyncio.wait_for(request.form(), timeout=10)
            form = unique_fields(raw)
            client_id, secret = parse_client_auth(form, request.headers.getlist("authorization"))
            data = await run_in_threadpool(OAuthStore().exchange, form, client_id, secret, canonical + "/mcp")
            return JSONResponse(data, headers={"Cache-Control":"private, no-store", "Pragma":"no-cache"})
        except OAuthError as error:
            return oauth_error(error)
        except asyncio.TimeoutError:
            return oauth_error(OAuthError("temporarily_unavailable", "OAuth token request timed out."), 408)
        except (OSError, sqlite3.Error, ValueError, ToolError):
            LOG.warning("MCP OAuth token exchange unavailable")
            return unavailable()
        finally:
            _TOKEN_IN_FLIGHT.release()
