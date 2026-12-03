"""Narrow OAuth authorization-code service for the owner-only MCP resource.

A single explicitly registered ChatGPT client, exact callback, S256 PKCE,
opaque hashed credentials, and rotating refresh tokens. No open registration,
arbitrary redirects, JWT signing keys or third-party token forwarding.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone

from dashboard.mcp_manager import MCPStore, TOKEN_HISTORY_LIMIT, current_guild, eligible_owner, load_active_grant, token_digest, utc_now
from dashboard.auth import MCP_OAUTH_PENDING_KEY as PENDING_KEY
from scripts.broeden_mcp import ToolError, validate_config

CALLBACK = "https://chatgpt.com/connector_platform_oauth_redirect"
SCOPE = "broeden.read"
AUTHORIZATION_PATH = "/mcp/oauth/authorize"
CONSENT_PATH = "/mcp/oauth/consent"
TOKEN_PATH = "/mcp/oauth/token"
RESOURCE_METADATA_PATH = "/.well-known/oauth-protected-resource/mcp"
RESOURCE_METADATA_ROOT = "/.well-known/oauth-protected-resource"
SERVER_METADATA_PATH = "/.well-known/oauth-authorization-server"
PUBLIC_OAUTH_PATHS = frozenset({AUTHORIZATION_PATH, CONSENT_PATH, TOKEN_PATH, RESOURCE_METADATA_PATH, RESOURCE_METADATA_ROOT, SERVER_METADATA_PATH})
CLIENT_ID = re.compile(r"bedclient_[A-Za-z0-9_-]{22}")
CLIENT_SECRET = re.compile(r"bedsecret_[A-Za-z0-9_-]{43}")
CODE = re.compile(r"bedcode_[A-Za-z0-9_-]{43}")
REFRESH = re.compile(r"bedrefresh_[A-Za-z0-9_-]{43}")
VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}")
CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")
ACCESS_SECONDS = 3600
CONNECTION_DAYS = 90
FLOW_SECONDS = 600
CODE_SECONDS = 120


class OAuthError(ToolError):
    def __init__(self, code="invalid_request", message="OAuth request is invalid."):
        super().__init__(message)
        self.code = code


def future(seconds):
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()


def pkce_challenge(verifier):
    if not isinstance(verifier, str) or not VERIFIER.fullmatch(verifier):
        raise OAuthError("invalid_grant", "Invalid authorization code or PKCE verifier.")
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")


def resource_metadata(origin):
    return {"resource": origin + "/mcp", "authorization_servers": [origin],
            "scopes_supported": [SCOPE], "bearer_methods_supported": ["header"],
            "resource_name": "Bro Eden"}


def server_metadata(origin):
    return {
        "issuer": origin, "authorization_endpoint": origin + AUTHORIZATION_PATH,
        "token_endpoint": origin + TOKEN_PATH,
        "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"],
        "token_endpoint_auth_methods_supported": ["client_secret_basic", "client_secret_post"],
        "code_challenge_methods_supported": ["S256"], "scopes_supported": [SCOPE],
        "authorization_response_iss_parameter_supported": True,
    }


def parse_authorization(params, resource):
    required = ("client_id", "redirect_uri", "response_type", "code_challenge", "code_challenge_method", "state", "resource")
    if any(not isinstance(params.get(key), str) for key in required):
        raise OAuthError()
    if not CLIENT_ID.fullmatch(params["client_id"]) or params["redirect_uri"] != CALLBACK:
        raise OAuthError("invalid_request", "Unregistered client or redirect URI.")
    if params["response_type"] != "code" or params["code_challenge_method"] != "S256" or not CHALLENGE.fullmatch(params["code_challenge"]):
        raise OAuthError("invalid_request", "Authorization code with S256 PKCE is required.")
    if params["resource"] != resource:
        raise OAuthError("invalid_target", "The requested resource does not match Bro Eden MCP.")
    if params.get("scope", SCOPE) not in ("", SCOPE):
        raise OAuthError("invalid_scope", "Only the Bro Eden read-only scope is supported.")
    state = params["state"]
    if not 1 <= len(state) <= 512 or not state.isascii() or any(ord(c) < 32 or ord(c) > 126 for c in state):
        raise OAuthError("invalid_request", "A valid OAuth state is required.")
    return {"client_id": params["client_id"], "challenge": params["code_challenge"],
            "state": state, "resource": resource, "nonce": secrets.token_urlsafe(24),
            "issued_at": int(time.time())}


def pending_valid(pending, resource):
    return bool(isinstance(pending, dict) and pending.get("resource") == resource and
                type(pending.get("issued_at")) is int and 0 <= int(time.time()) - pending["issued_at"] <= FLOW_SECONDS and
                type(pending.get("revision")) is int and isinstance(pending.get("client_id"), str) and
                CLIENT_ID.fullmatch(pending["client_id"]) and isinstance(pending.get("nonce"), str))


def parse_client_auth(form, auth_headers):
    client_id, secret = form.get("client_id", ""), form.get("client_secret", "")
    if auth_headers:
        if len(auth_headers) != 1 or secret:
            raise OAuthError("invalid_client", "Client authentication failed.")
        scheme, _, encoded = auth_headers[0].partition(" ")
        if scheme.lower() != "basic" or len(encoded) > 512:
            raise OAuthError("invalid_client", "Client authentication failed.")
        try:
            basic_id, basic_secret = base64.b64decode(encoded, validate=True).decode("ascii").split(":", 1)
        except (ValueError, UnicodeError):
            raise OAuthError("invalid_client", "Client authentication failed.") from None
        if client_id and client_id != basic_id:
            raise OAuthError("invalid_client", "Client authentication failed.")
        client_id, secret = basic_id, basic_secret
    if not isinstance(client_id, str) or not CLIENT_ID.fullmatch(client_id) or not isinstance(secret, str) or not CLIENT_SECRET.fullmatch(secret):
        raise OAuthError("invalid_client", "Client authentication failed.")
    return client_id, secret


class OAuthStore(MCPStore):
    def _client(self, db, client_id, secret=None):
        row = db.execute("SELECT * FROM dashboard_mcp_oauth_clients WHERE client_id=? AND revoked_at IS NULL", (client_id,)).fetchone()
        actual = row["secret_digest"] if row else "0" * 64
        if secret is not None and not hmac.compare_digest(actual, token_digest(secret)):
            raise OAuthError("invalid_client", "Client authentication failed.")
        if not row:
            raise OAuthError("invalid_client", "Client authentication failed.")
        if not eligible_owner(db, row["owner_id"]) or row["guild_id"] != current_guild():
            raise OAuthError("invalid_grant", "OAuth owner or guild is no longer eligible.")
        return row

    def _active(self, db, client):
        try:
            return load_active_grant(db, client["owner_id"], client["guild_id"])
        except ToolError:
            raise OAuthError("invalid_grant", "MCP is disabled or the grant is no longer active.") from None

    def _revoke_client(self, db, owner_id, guild):
        now = utc_now()
        db.execute("UPDATE dashboard_mcp_tokens SET revoked_at=? WHERE revoked_at IS NULL AND id IN "
                   "(SELECT s.token_id FROM dashboard_mcp_oauth_sessions s JOIN dashboard_mcp_oauth_clients c "
                   "ON s.client_id=c.client_id WHERE c.owner_id=? AND c.guild_id=?)", (now, owner_id, guild))
        db.execute("UPDATE dashboard_mcp_oauth_clients SET revoked_at=? WHERE owner_id=? AND guild_id=? AND revoked_at IS NULL",
                   (now, owner_id, guild))
        db.execute("DELETE FROM dashboard_mcp_oauth_codes WHERE owner_id=? AND guild_id=?", (owner_id, guild))

    def create_client(self, owner_id, rotate=False):
        self.require_owner(owner_id)
        self.initialize()
        with closing(self.write()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            guild = current_guild()
            load_active_grant(db, owner_id, guild)
            existing = db.execute("SELECT 1 FROM dashboard_mcp_oauth_clients WHERE owner_id=? AND guild_id=? AND revoked_at IS NULL", (owner_id, guild)).fetchone()
            if existing and not rotate:
                raise ToolError("Confirm rotation; it disconnects existing OAuth sessions.")
            self._revoke_client(db, owner_id, guild)
            if db.execute("SELECT COUNT(*) FROM dashboard_mcp_oauth_clients").fetchone()[0] >= TOKEN_HISTORY_LIMIT:
                raise ToolError("OAuth client history limit reached.")
            client_id = "bedclient_" + secrets.token_urlsafe(16)
            secret = "bedsecret_" + secrets.token_urlsafe(32)
            db.execute("INSERT INTO dashboard_mcp_oauth_clients VALUES(?,?,?,?,?,NULL)",
                       (client_id, owner_id, guild, token_digest(secret), utc_now()))
            self._audit(db, owner_id, None, "oauth.client.create", "ok")
            return {"client_id": client_id, "client_secret": secret}

    def revoke_client(self, owner_id):
        self.require_owner(owner_id)
        self.initialize()
        with closing(self.write()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not eligible_owner(db, owner_id):
                raise ToolError("The protected Garden Owner is not active.")
            self._revoke_client(db, owner_id, current_guild())
            self._audit(db, owner_id, None, "oauth.client.revoke", "ok")

    def authorization_info(self, client_id):
        with self.read() as db:
            client = self._client(db, client_id)
            grant = self._active(db, client)
            return client["owner_id"], grant["revision"], validate_config(json.loads(grant["scope_json"]))

    def issue_code(self, pending, owner_id):
        with closing(self.write()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            client = self._client(db, pending["client_id"])
            grant = self._active(db, client)
            if client["owner_id"] != owner_id or grant["revision"] != pending["revision"]:
                raise OAuthError("invalid_grant", "The access scope changed; restart the connection.")
            # Retain used/expired nonces until the signed browser flow itself
            # can no longer be replayed, not merely until the short code expires.
            db.execute("DELETE FROM dashboard_mcp_oauth_codes WHERE expires_at<=?", (int(time.time()) - FLOW_SECONDS,))
            if db.execute("SELECT COUNT(*) FROM dashboard_mcp_oauth_codes").fetchone()[0] >= 100:
                raise OAuthError("temporarily_unavailable", "Too many pending connections. Try again shortly.")
            if db.execute("SELECT 1 FROM dashboard_mcp_oauth_codes WHERE nonce=?", (pending["nonce"],)).fetchone():
                raise OAuthError("invalid_grant", "This consent request was already used.")
            code = "bedcode_" + secrets.token_urlsafe(32)
            db.execute("INSERT INTO dashboard_mcp_oauth_codes VALUES(?,?,?,?,?,?,?,?,?,?,NULL)",
                       (token_digest(code), pending["nonce"], client["client_id"], owner_id, client["guild_id"],
                        grant["revision"], pending["resource"], CALLBACK, pending["challenge"], int(time.time()) + CODE_SECONDS))
            self._audit(db, owner_id, None, "oauth.consent", "approved")
            return code

    def _mint(self, db, client, grant, resource):
        now = utc_now()
        count = db.execute("SELECT COUNT(*) FROM dashboard_mcp_oauth_sessions s JOIN dashboard_mcp_tokens t ON s.token_id=t.id "
                           "WHERE s.client_id=? AND s.revision=? AND s.expires_at>? AND t.revoked_at IS NULL",
                           (client["client_id"], grant["revision"], now)).fetchone()[0]
        if count >= 10 or db.execute("SELECT COUNT(*) FROM dashboard_mcp_tokens").fetchone()[0] >= TOKEN_HISTORY_LIMIT:
            raise OAuthError("temporarily_unavailable", "Credential limit reached; revoke a connection in The Garden.")
        access = "bedoat_" + secrets.token_urlsafe(32)
        refresh = "bedrefresh_" + secrets.token_urlsafe(32)
        token_id = db.execute("INSERT INTO dashboard_mcp_tokens(owner_id,guild_id,label,digest,created_at,expires_at) VALUES(?,?,?,?,?,?)",
                              (client["owner_id"], client["guild_id"], "ChatGPT OAuth", token_digest(access), now, future(ACCESS_SECONDS))).lastrowid
        db.execute("INSERT INTO dashboard_mcp_oauth_sessions VALUES(?,?,?,?,?,?)",
                   (token_id, client["client_id"], grant["revision"], resource, token_digest(refresh), future(CONNECTION_DAYS * 86400)))
        self._audit(db, client["owner_id"], token_id, "oauth.connect", "ok")
        return token_id, self._response(access, refresh)

    @staticmethod
    def _response(access, refresh):
        return {"access_token": access, "token_type": "Bearer", "expires_in": ACCESS_SECONDS,
                "refresh_token": refresh, "scope": SCOPE}

    def exchange(self, form, client_id, secret, resource):
        grant_type = form.get("grant_type")
        if grant_type not in ("authorization_code", "refresh_token"):
            raise OAuthError("unsupported_grant_type", "Unsupported OAuth grant type.")
        if form.get("scope", SCOPE) != SCOPE:
            raise OAuthError("invalid_scope", "Invalid OAuth scope.")
        with closing(self.write()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            client = self._client(db, client_id, secret)
            grant = self._active(db, client)
            if grant_type == "authorization_code":
                if form.get("resource") != resource or form.get("redirect_uri") != CALLBACK:
                    raise OAuthError("invalid_grant", "Invalid authorization code audience or redirect.")
                code = form.get("code", "")
                if not isinstance(code, str) or not CODE.fullmatch(code):
                    raise OAuthError("invalid_grant", "Invalid authorization code.")
                record = db.execute("SELECT * FROM dashboard_mcp_oauth_codes WHERE digest=?", (token_digest(code),)).fetchone()
                if not record or record["client_id"] != client_id or record["owner_id"] != client["owner_id"] or record["guild_id"] != client["guild_id"] or record["resource"] != resource or record["revision"] != grant["revision"] or record["expires_at"] <= int(time.time()):
                    raise OAuthError("invalid_grant", "Authorization code is expired or invalid.")
                if not hmac.compare_digest(record["challenge"], pkce_challenge(form.get("code_verifier", ""))):
                    raise OAuthError("invalid_grant", "Invalid authorization code or PKCE verifier.")
                if record["used_token_id"] is not None:
                    db.execute("UPDATE dashboard_mcp_tokens SET revoked_at=? WHERE id=? AND revoked_at IS NULL", (utc_now(), record["used_token_id"]))
                    self._audit(db, client["owner_id"], record["used_token_id"], "oauth.code.replay", "revoked")
                    db.commit()
                    raise OAuthError("invalid_grant", "Authorization code was already used.")
                token_id, response = self._mint(db, client, grant, resource)
                db.execute("UPDATE dashboard_mcp_oauth_codes SET used_token_id=? WHERE digest=?", (token_id, record["digest"]))
                return response

            if form.get("resource", resource) != resource:
                raise OAuthError("invalid_target", "Invalid OAuth resource.")
            refresh = form.get("refresh_token", "")
            if not isinstance(refresh, str) or not REFRESH.fullmatch(refresh):
                raise OAuthError("invalid_grant", "Invalid refresh credential.")
            digest = token_digest(refresh)
            session = db.execute("SELECT s.*,t.revoked_at,t.owner_id,t.guild_id FROM dashboard_mcp_oauth_sessions s "
                                 "JOIN dashboard_mcp_tokens t ON t.id=s.token_id WHERE refresh_digest=? AND client_id=?",
                                 (digest, client_id)).fetchone()
            if not session:
                replay = db.execute("SELECT r.token_id FROM dashboard_mcp_oauth_used_refresh r "
                                    "JOIN dashboard_mcp_oauth_sessions s ON s.token_id=r.token_id "
                                    "WHERE r.digest=? AND s.client_id=? AND r.expires_at>?", (digest, client_id, utc_now())).fetchone()
                if replay:
                    db.execute("UPDATE dashboard_mcp_tokens SET revoked_at=? WHERE id=? AND revoked_at IS NULL", (utc_now(), replay["token_id"]))
                    self._audit(db, client["owner_id"], replay["token_id"], "oauth.refresh.replay", "revoked")
                    db.commit()
                raise OAuthError("invalid_grant", "Invalid or already-used refresh credential.")
            if session["revoked_at"] or session["owner_id"] != client["owner_id"] or session["guild_id"] != client["guild_id"] or session["resource"] != resource or session["revision"] != grant["revision"] or session["expires_at"] <= utc_now():
                raise OAuthError("invalid_grant", "OAuth connection expired or access changed.")
            db.execute("DELETE FROM dashboard_mcp_oauth_used_refresh WHERE expires_at<=?", (utc_now(),))
            if db.execute("SELECT COUNT(*) FROM dashboard_mcp_oauth_used_refresh").fetchone()[0] >= 50000:
                raise OAuthError("temporarily_unavailable", "Refresh history is full; reconnect later.")
            access = "bedoat_" + secrets.token_urlsafe(32)
            new_refresh = "bedrefresh_" + secrets.token_urlsafe(32)
            db.execute("INSERT INTO dashboard_mcp_oauth_used_refresh VALUES(?,?,?)", (digest, session["token_id"], session["expires_at"]))
            db.execute("UPDATE dashboard_mcp_oauth_sessions SET refresh_digest=? WHERE token_id=?", (token_digest(new_refresh), session["token_id"]))
            db.execute("UPDATE dashboard_mcp_tokens SET digest=?,expires_at=? WHERE id=?", (token_digest(access), future(ACCESS_SECONDS), session["token_id"]))
            self._audit(db, client["owner_id"], session["token_id"], "oauth.refresh", "ok")
            return self._response(access, new_refresh)
