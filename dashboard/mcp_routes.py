"""Streamable HTTP MCP transport and owner-only Garden management routes."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import sqlite3
import threading
import time
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from dashboard.auth import can_manage_mcp, csrf_is_valid, current_user
from dashboard.mcp_manager import (
    FLAG_LABELS, SCOPE_LABELS, TOOL_LABELS, HTTPSConnector, MCPStore, TOKEN_PATTERN,
    csv_ids, current_guild,
)
from dashboard.mcp_oauth import CALLBACK, RESOURCE_METADATA_PATH, SCOPE, OAuthStore
from scripts.broeden_mcp import MAX_LINE, Protocol, ToolError, VERSIONS
from utils.discord_metadata import initialize_discord_metadata_schema

LOG = logging.getLogger(__name__)
MAX_PARALLEL = 4
REQUESTS_PER_MINUTE = 60
_IN_FLIGHT = threading.BoundedSemaphore(MAX_PARALLEL)
_RATE_LOCK = threading.Lock()
_RATE = {}
MCP_ACCEPT_TYPES = ("application/json", "text/event-stream")


def rate_allowed(token_id):
    now = time.monotonic()
    with _RATE_LOCK:
        for key in list(_RATE):
            if now - _RATE[key][0] >= 60:
                del _RATE[key]
        started, count = _RATE.get(token_id, (now, 0))
        if count >= REQUESTS_PER_MINUTE:
            return False
        _RATE[token_id] = (started, count + 1)
        return True


def transport_error(status, detail, **headers):
    return JSONResponse({"detail": detail}, status_code=status,
                        headers={"Cache-Control": "private, no-store", **headers})


def unauthorized(resource):
    origin = resource.removesuffix('/mcp')
    return transport_error(401, "Valid active MCP bearer credential required.",
                           **{"WWW-Authenticate": f'Bearer realm="Bro Eden MCP", resource_metadata="{origin}{RESOURCE_METADATA_PATH}", scope="{SCOPE}"'})


def execute_request(connector, payload):
    # Streamable HTTP without a session ID is intentionally stateless. Each
    # message is separately authenticated, so reconnects and revocation don't
    # depend on persistent client sessions or sticky Cloudflare routing.
    protocol = Protocol(connector)
    if isinstance(payload, dict) and payload.get("method") != "initialize":
        protocol.initialized = protocol.ready = True
    result = protocol.handle(payload)
    # Withhold already-computed results if a token, owner, or scope changed
    # during the query. This also applies to catalog/discovery responses.
    connector.authorize()
    if isinstance(payload, dict) and payload.get("method") == "tools/list" and result and "result" in result:
        # Copy definitions rather than mutating the shared stdio catalog.
        result["result"]["tools"] = [dict(tool, securitySchemes=[{"type":"oauth2", "scopes":[SCOPE]}],
              _meta={**tool.get("_meta", {}), "securitySchemes":[{"type":"oauth2", "scopes":[SCOPE]}]})
              for tool in result["result"]["tools"]]
    if isinstance(payload, dict) and isinstance(payload.get('method'), str) and payload['method'] in {'initialize', 'tools/list'}:
        connector.store.audit(connector.token_row['owner_id'], connector.token_row['id'],
                              payload['method'], 'ok' if result and 'result' in result else 'failed')
    return result


async def read_payload(request):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_LINE:
            raise HTTPException(413, "MCP request is too large.")
        raw.extend(chunk)
    def invalid_constant(value):
        raise ValueError("Invalid JSON constant")
    return json.loads(raw.decode('utf-8'), parse_constant=invalid_constant)


def install_mcp_routes(app, templates, template_context, dashboard_enabled, dashboard_public_url):
    def public_endpoint():
        url = dashboard_public_url()
        return f"{url}/mcp" if url and urlsplit(url).scheme == "https" else ""

    def canonical_https(request):
        endpoint = public_endpoint()
        if not endpoint:
            return False
        return request.url.scheme == "https" and request.url.netloc.lower() == urlsplit(endpoint).netloc.lower()

    @app.api_route("/mcp", methods=["GET", "POST", "DELETE"], name="broeden_mcp_http")
    async def mcp_http(request: Request):
        if not dashboard_enabled() or not public_endpoint():
            return transport_error(404, "MCP unavailable.")
        canonical = urlsplit(public_endpoint())
        if not canonical_https(request):
            return transport_error(403, "Use the canonical HTTPS MCP endpoint.")
        if request.url.query:
            return transport_error(400, "MCP does not accept URL query parameters.")
        origin = request.headers.getlist("origin")
        if origin and origin != [f"{canonical.scheme}://{canonical.netloc}"]:
            return transport_error(403, "Invalid request origin.")
        authorization = request.headers.getlist("authorization")
        if len(authorization) != 1:
            return unauthorized(public_endpoint())
        scheme, _, token = authorization[0].partition(" ")
        if scheme.lower() != "bearer" or TOKEN_PATTERN.fullmatch(token) is None:
            return unauthorized(public_endpoint())
        if not _IN_FLIGHT.acquire(blocking=False):
            return transport_error(429, "MCP is busy; retry shortly.", **{"Retry-After": "5"})
        try:
            try:
                connector = await run_in_threadpool(HTTPSConnector, MCPStore(), token)
            except (OSError, sqlite3.Error, ToolError, ValueError):
                return unauthorized(public_endpoint())
            if not rate_allowed(connector.token_row["id"]):
                return transport_error(429, "MCP request rate limit reached.", **{"Retry-After": "60"})
            if request.method != "POST":
                # JSON responses only; no standalone SSE stream or session
                # deletion. A 405 is the specified stateless transport response.
                return transport_error(405, "MCP supports POST only.", Allow="POST")
            if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
                return transport_error(415, "Use application/json.")
            accept = request.headers.get("accept", "").lower()
            if not all(item in accept for item in MCP_ACCEPT_TYPES):
                return transport_error(406, "Accept application/json and text/event-stream.")
            version = request.headers.get("mcp-protocol-version")
            if version is not None and version not in VERSIONS:
                return transport_error(400, "Unsupported MCP protocol version.")
            try:
                payload = await asyncio.wait_for(read_payload(request), timeout=10)
            except asyncio.TimeoutError:
                return transport_error(408, "MCP request timed out.")
            except (ValueError, RecursionError):
                return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {
                    "code": -32700, "message": "Invalid JSON"}}, status_code=400)
            if not isinstance(payload, dict):
                return transport_error(400, "Send a single JSON-RPC request object.")
            try:
                result = await run_in_threadpool(execute_request, connector, payload)
            except ToolError:
                return unauthorized(public_endpoint())
            except (OSError, sqlite3.Error, ValueError):
                LOG.warning("MCP request unavailable due to a storage or validation error")
                return transport_error(503, "MCP data temporarily unavailable.")
            if result is None:
                return Response(status_code=202)
            return JSONResponse(result)
        finally:
            _IN_FLIGHT.release()

    def owner(request):
        user = current_user(request)
        if not dashboard_enabled() or not user:
            raise HTTPException(403, "MCP management requires an authenticated Garden Owner.")
        if not can_manage_mcp(request):
            raise HTTPException(403, "Use the protected password-authenticated Garden Owner account.")
        store = MCPStore()
        try:
            store.require_owner(user["id"])
        except ToolError:
            raise HTTPException(403, "Only the protected Garden Owner may manage MCP.") from None
        return store, user["id"]

    def render(request, store, owner_id, *, error=None, notice=None, new_token=None, new_oauth_client=None, submitted=None, status=200):
        try:
            initialize_discord_metadata_schema()
            overview = store.overview(owner_id)
        except (ToolError, sqlite3.Error, ValueError):
            LOG.warning("MCP management catalog is unavailable")
            raise HTTPException(503, "MCP scope catalog unavailable. Verify guild and Discord metadata.") from None
        scope = overview["scope"]
        form_values = {
            **{key: ", ".join(scope[key]) for key in SCOPE_LABELS},
            **{key: scope[key] for key in FLAG_LABELS},
            "enabled": overview["enabled"], "enabled_tools": scope["enabled_tools"],
        }
        if submitted is not None:
            form_values.update(submitted)
        return templates.TemplateResponse(
            request=request, name="mcp_connections.html",
            context=template_context(
                request, page_title="MCP Connections", mcp=overview, form_values=form_values,
                scope_labels=SCOPE_LABELS, flag_labels=FLAG_LABELS, tool_labels=TOOL_LABELS,
                endpoint=public_endpoint(), error=error, notice=notice, new_token=new_token,
                new_oauth_client=new_oauth_client, oauth_callback=CALLBACK,
            ), status_code=status,
            headers={"Cache-Control": "private, no-store"},
        )

    @app.get("/settings/mcp", response_class=HTMLResponse, name="settings_mcp")
    def settings_mcp(request: Request):
        store, owner_id = owner(request)
        return render(request, store, owner_id)

    async def approved_form(request):
        form = await request.form()
        if not csrf_is_valid(request, str(form.get("csrf", ""))):
            raise HTTPException(400, "Invalid CSRF token.")
        return form

    @app.post("/settings/mcp/oauth/client", name="create_mcp_oauth_client")
    async def create_oauth_client(request: Request):
        store, owner_id = await run_in_threadpool(owner, request)
        form = await approved_form(request)
        try:
            if not canonical_https(request):
                raise ToolError("Use the canonical HTTPS Garden URL to create OAuth credentials.")
            if form.get("confirm") != "yes":
                raise ToolError("Confirm creation or rotation of OAuth credentials.")
            credentials = await run_in_threadpool(OAuthStore().create_client, owner_id, form.get("rotate") == "yes")
        except ToolError as error:
            return await run_in_threadpool(render, request, store, owner_id, error=str(error), status=400)
        except (OSError, sqlite3.Error, ValueError):
            LOG.warning("MCP OAuth client creation failed")
            return await run_in_threadpool(render, request, store, owner_id, error="Could not create OAuth client.", status=503)
        return await run_in_threadpool(render, request, store, owner_id, new_oauth_client=credentials,
                                        notice="OAuth client created. Copy the secret now; it cannot be retrieved again.")

    @app.post("/settings/mcp/oauth/revoke", name="revoke_mcp_oauth_client")
    async def revoke_oauth_client(request: Request):
        store, owner_id = await run_in_threadpool(owner, request)
        form = await approved_form(request)
        try:
            if form.get("confirm") != "yes":
                raise ToolError("Confirm revoking the OAuth client and its connections.")
            await run_in_threadpool(OAuthStore().revoke_client, owner_id)
        except ToolError as error:
            return await run_in_threadpool(render, request, store, owner_id, error=str(error), status=400)
        except (OSError, sqlite3.Error, ValueError):
            LOG.warning("MCP OAuth client revocation failed")
            return await run_in_threadpool(render, request, store, owner_id, error="Could not revoke OAuth client.", status=503)
        return RedirectResponse(request.url_for("settings_mcp"), status_code=303)

    @app.post("/settings/mcp/scope", name="save_mcp_scope")
    async def save_mcp_scope(request: Request):
        store, owner_id = await run_in_threadpool(owner, request)
        form = await approved_form(request)
        submitted = {
            **{key: str(form.get(key, ""))[:12000] for key in SCOPE_LABELS},
            **{key: form.get(key) == "yes" for key in FLAG_LABELS},
            "enabled": form.get("enabled") == "yes",
            "enabled_tools": form.getlist("enabled_tools"),
        }
        try:
            if form.get("confirm") != "yes":
                raise ToolError("Confirm the exact data scopes before saving.")
            if submitted["enabled"] and not canonical_https(request):
                raise ToolError("Use the canonical Garden HTTPS URL before enabling MCP.")
            if any(len(str(form.get(key, ""))) > 12000 for key in SCOPE_LABELS):
                raise ToolError("An MCP allowlist is too large.")
            raw_revision = str(form.get("revision", ""))
            if not re.fullmatch(r"[0-9]{1,15}", raw_revision):
                raise ToolError("Reload and review the current MCP scope.")
            scope = {
                "owner_id": owner_id, "guild_id": current_guild(),
                **{key: csv_ids(submitted[key]) for key in SCOPE_LABELS},
                **{key: submitted[key] for key in FLAG_LABELS},
                "enabled_tools": submitted["enabled_tools"],
            }
            await run_in_threadpool(store.save, owner_id, scope, submitted["enabled"], int(raw_revision))
        except ToolError as error:
            return await run_in_threadpool(render, request, store, owner_id,
                                            error=str(error), submitted=submitted, status=400)
        except (OSError, sqlite3.Error, ValueError):
            LOG.warning("MCP scope save failed")
            return await run_in_threadpool(render, request, store, owner_id,
                                            error="Could not save the scope. Try again.", submitted=submitted, status=503)
        return RedirectResponse(request.url_for("settings_mcp"), status_code=303)

    @app.post("/settings/mcp/tokens", name="create_mcp_token")
    async def create_mcp_token(request: Request):
        store, owner_id = await run_in_threadpool(owner, request)
        form = await approved_form(request)
        try:
            if not canonical_https(request):
                raise ToolError("Use the canonical Garden HTTPS URL to generate a credential.")
            raw_days = str(form.get("days", ""))
            if not re.fullmatch(r"[0-9]{1,3}", raw_days):
                raise ToolError("Choose an expiration from 1 to 365 days.")
            token = await run_in_threadpool(store.create_token, owner_id, str(form.get("label", "")), int(raw_days))
        except ToolError as error:
            return await run_in_threadpool(render, request, store, owner_id, error=str(error), status=400)
        except (OSError, sqlite3.Error, ValueError):
            LOG.warning("MCP token creation failed")
            return await run_in_threadpool(render, request, store, owner_id,
                                            error="Could not create the token. Try again.", status=503)
        return await run_in_threadpool(render, request, store, owner_id,
                                        notice="Token created. Copy it now; it cannot be shown again.", new_token=token)

    @app.post("/settings/mcp/tokens/{token_id}/revoke", name="revoke_mcp_token")
    async def revoke_mcp_token(request: Request, token_id: int):
        store, owner_id = await run_in_threadpool(owner, request)
        form = await approved_form(request)
        try:
            if form.get("confirm") != "yes":
                raise ToolError("Confirm that you want to revoke this token.")
            if not 1 <= token_id < 2**63:
                raise ToolError("Invalid token ID.")
            await run_in_threadpool(store.revoke, owner_id, token_id)
        except ToolError as error:
            return await run_in_threadpool(render, request, store, owner_id, error=str(error), status=400)
        except (OSError, sqlite3.Error, ValueError):
            LOG.warning("MCP token revocation failed")
            return await run_in_threadpool(render, request, store, owner_id,
                                            error="Could not revoke the token. Try again.", status=503)
        return RedirectResponse(request.url_for("settings_mcp"), status_code=303)
