"""Owner-managed grants and credentials for Garden's read-only HTTPS MCP.

Only the management UI changes grants/tokens. Tool queries reuse the legacy
Connector's read-only SQLite access; operational audit metadata is the only
write performed when a tool runs.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from dashboard.db import find_bank_database_path, find_database_path, find_message_context_database_path
from scripts.broeden_mcp import (
    Connector, DATABASES, MAX_IDS, SAFE_SETTINGS, SCOPE_KEYS, TOOLS,
    ToolError, readable_db, snowflake, validate_config,
)

LOG = logging.getLogger(__name__)
TOKEN_PATTERN = re.compile(r"(?:bedmcp|bedoat)_[A-Za-z0-9_-]{43}")
TOKEN_LIMIT = 10
TOKEN_HISTORY_LIMIT = 1000
TEXT_TYPES = {"text", "news", "forum", "media", "public_thread", "private_thread", "news_thread"}
VOICE_TYPES = {"voice", "stage_voice"}
TOOL_LABELS = {
    "get_health": "Health and archive freshness",
    "list_channels": "Approved channel catalog",
    "search_messages": "General message search",
    "search_staff_messages": "Private staff message search",
    "find_members": "Member lookup from message activity",
    "get_message_activity": "Message activity",
    "get_voice_activity": "Voice activity",
    "get_staff_notes": "Private staff notes by exact member ID",
    "search_knowledge": "Public knowledge search",
    "get_ai_usage": "Aggregate AI usage",
    "get_configuration": "Non-secret configuration",
    "get_bank_totals": "Bank aggregates (no donor identities)",
}
FLAG_LABELS = {
    "allow_staff_notes": "Private staff notes by member ID",
    "allow_bank_totals": "Bank aggregates (no donor identities)",
    "allow_configuration": "Non-secret feature, model and budget settings",
    "allow_ai_usage": "Aggregate AI usage",
}
SCOPE_LABELS = {
    "channel_ids": "General message archive and analytics",
    "staff_channel_ids": "Private staff archive",
    "voice_channel_ids": "Voice analytics",
    "knowledge_source_ids": "Enabled public knowledge",
}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def token_digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def eligible_owner(db, owner_id):
    row = db.execute(
        "SELECT role,status,auth_provider,access_source FROM dashboard_users WHERE id=?",
        (owner_id,),
    ).fetchone()
    return bool(row and tuple(row) == ("owner", "active", "password", "legacy"))


def current_guild():
    guild = os.getenv("GUILD_ID", "").strip()
    if not snowflake(guild):
        raise ToolError("Configure the deployed Garden guild before enabling MCP.")
    return guild


def default_scope(owner_id, guild):
    return validate_config({
        "owner_id": owner_id, "guild_id": guild,
        "enabled_tools": ["get_health", "list_channels"],
    })


def csv_ids(value):
    ids = [part.strip() for part in re.split(r"[,\s]+", str(value).strip()) if part.strip()]
    if len(ids) > MAX_IDS or not all(snowflake(v) for v in ids):
        raise ToolError(f"Use exact numeric IDs, at most {MAX_IDS} per scope.")
    return sorted(set(ids))


class MCPStore:
    def __init__(self, database=None):
        self.database = Path(database or find_database_path()).absolute()

    def read(self):
        return closing(readable_db(self.database))

    def write(self):
        # Do not create a missing production database.
        db = sqlite3.connect(self.database.as_uri() + "?mode=rw", uri=True, timeout=2)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def initialize(self):
        with closing(self.write()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS dashboard_mcp_grant (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    owner_id INTEGER NOT NULL,
                    guild_id TEXT NOT NULL,
                    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
                    scope_json TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dashboard_mcp_tokens (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL,
                    guild_id TEXT NOT NULL,
                    label TEXT NOT NULL,
                    digest TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT
                );
                CREATE TABLE IF NOT EXISTS dashboard_mcp_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER,
                    token_id INTEGER,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dashboard_mcp_oauth_clients (
                    client_id TEXT PRIMARY KEY,
                    owner_id INTEGER NOT NULL, guild_id TEXT NOT NULL,
                    secret_digest TEXT NOT NULL, created_at TEXT NOT NULL,
                    revoked_at TEXT
                );
                CREATE TABLE IF NOT EXISTS dashboard_mcp_oauth_codes (
                    digest TEXT PRIMARY KEY, nonce TEXT UNIQUE NOT NULL,
                    client_id TEXT NOT NULL, owner_id INTEGER NOT NULL,
                    guild_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    resource TEXT NOT NULL, redirect_uri TEXT NOT NULL,
                    challenge TEXT NOT NULL, expires_at INTEGER NOT NULL,
                    used_token_id INTEGER
                );
                CREATE TABLE IF NOT EXISTS dashboard_mcp_oauth_sessions (
                    token_id INTEGER PRIMARY KEY, client_id TEXT NOT NULL,
                    revision INTEGER NOT NULL, resource TEXT NOT NULL,
                    refresh_digest TEXT UNIQUE NOT NULL, expires_at TEXT NOT NULL,
                    FOREIGN KEY(token_id) REFERENCES dashboard_mcp_tokens(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS dashboard_mcp_oauth_used_refresh (
                    digest TEXT PRIMARY KEY, token_id INTEGER NOT NULL,
                    expires_at TEXT NOT NULL
                );
            """)

    def require_owner(self, owner_id):
        with self.read() as db:
            if not eligible_owner(db, owner_id):
                raise ToolError("Only an active protected password-authenticated Garden Owner may manage MCP.")

    def _grant(self, db):
        return db.execute("SELECT * FROM dashboard_mcp_grant WHERE singleton=1").fetchone()

    def _check_scope(self, db, owner_id, scope):
        if not eligible_owner(db, owner_id):
            raise ToolError("The protected Garden Owner is not active.")
        scope = validate_config(scope)
        if scope["owner_id"] != owner_id or scope["guild_id"] != current_guild():
            raise ToolError("The grant must match this Garden Owner and guild.")
        catalog = self.catalog(db, scope["guild_id"])
        for key in SCOPE_KEYS:
            allowed = {str(row["id"]) for row in catalog[key]}
            if set(scope[key]) - allowed:
                raise ToolError(f"{SCOPE_LABELS[key]} contains an unavailable or inappropriate ID. Review the catalog.")
        return scope

    def catalog(self, db, guild):
        # No archive messages, knowledge content, or credentials are selected.
        channels = [dict(row) for row in db.execute(
            "SELECT id,name,type,parent_name,nsfw FROM dashboard_discord_channels "
            "WHERE guild_id=? ORDER BY parent_name,position,name", (guild,),
        )]
        text = [row for row in channels if row["type"] in TEXT_TYPES]
        voice = [row for row in channels if row["type"] in VOICE_TYPES]
        knowledge = [dict(row) for row in db.execute(
            "SELECT CAST(id AS TEXT) id,source_name AS name FROM ai_kb_sources "
            "WHERE source_visibility='public' AND ai_enabled=1 ORDER BY source_name",
        )]
        return {"channel_ids": text, "staff_channel_ids": text,
                "voice_channel_ids": voice, "knowledge_source_ids": knowledge}

    def overview(self, owner_id):
        self.require_owner(owner_id)
        self.initialize()
        guild = current_guild()
        with self.read() as db:
            row = self._grant(db)
            # Never expose a previous owner's grant or token labels.
            if row and (row["owner_id"] != owner_id or row["guild_id"] != guild):
                row = None
            scope = validate_config(json.loads(row["scope_json"])) if row else default_scope(owner_id, guild)
            tokens = [dict(r) for r in db.execute(
                "SELECT t.id,t.label,t.created_at,t.expires_at,t.revoked_at,"
                "o.expires_at AS oauth_expires_at,o.revision AS oauth_revision "
                "FROM dashboard_mcp_tokens t LEFT JOIN dashboard_mcp_oauth_sessions o ON o.token_id=t.id "
                "WHERE t.owner_id=? AND t.guild_id=? ORDER BY t.id DESC LIMIT 100",
                (owner_id, guild),
            )]
            now = utc_now()
            for token in tokens:
                if token["oauth_expires_at"]:
                    token["expires_at"] = token["oauth_expires_at"]
                token["status"] = ("Revoked" if token["revoked_at"] else
                                   "Expired" if token["expires_at"] <= now else
                                   "Reconnect required" if token["oauth_revision"] is not None and
                                   (not row or token["oauth_revision"] != row["revision"]) else "Active")
            oauth_client = db.execute(
                "SELECT client_id,created_at FROM dashboard_mcp_oauth_clients "
                "WHERE owner_id=? AND guild_id=? AND revoked_at IS NULL ORDER BY created_at DESC LIMIT 1",
                (owner_id, guild),
            ).fetchone()
            audits = [dict(r) for r in db.execute(
                "SELECT token_id,action,outcome,created_at FROM dashboard_mcp_audit "
                "WHERE owner_id=? ORDER BY id DESC LIMIT 40", (owner_id,),
            )]
            return {"scope": scope, "enabled": bool(row and row["enabled"]), "revision": row["revision"] if row else 0,
                    "updated_at": row["updated_at"] if row else None, "tokens": tokens, "audit": audits,
                    "catalog": self.catalog(db, guild), "oauth_client": dict(oauth_client) if oauth_client else None,
                    "active_count": sum(t["status"] == "Active" for t in tokens)}

    def _audit(self, db, owner_id, token_id, action, outcome):
        db.execute(
            "INSERT INTO dashboard_mcp_audit(owner_id,token_id,action,outcome,created_at) VALUES(?,?,?,?,?)",
            (owner_id, token_id, action, outcome, utc_now()),
        )
        # Bound storage, retain recent metadata only (no inputs or results).
        db.execute("DELETE FROM dashboard_mcp_audit WHERE id <= (SELECT MAX(id)-10000 FROM dashboard_mcp_audit)")

    def audit(self, owner_id, token_id, action, outcome):
        with closing(self.write()) as db, db:
            self._audit(db, owner_id, token_id, action, outcome)

    def save(self, owner_id, scope, enabled, revision):
        self.require_owner(owner_id)
        self.initialize()
        with closing(self.write()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if enabled:
                scope = self._check_scope(db, owner_id, scope)
            else:
                # Disabling access must work even if an approved Discord
                # channel was deleted or the knowledge catalog changed.
                scope = validate_config(scope)
                if not eligible_owner(db, owner_id) or scope['owner_id'] != owner_id or scope['guild_id'] != current_guild():
                    raise ToolError("The grant must match this Garden Owner and guild.")
            row = self._grant(db)
            matches = row and row["owner_id"] == owner_id and row["guild_id"] == scope["guild_id"]
            expected = row["revision"] if matches else 0
            if revision != expected:
                raise ToolError("The MCP scope changed. Reload and review the latest configuration.")
            if row and not matches:
                db.execute("UPDATE dashboard_mcp_tokens SET revoked_at=? WHERE revoked_at IS NULL", (utc_now(),))
            new_revision = (row["revision"] if row else 0) + 1
            db.execute(
                "INSERT INTO dashboard_mcp_grant VALUES(1,?,?,?,?,?,?) "
                "ON CONFLICT(singleton) DO UPDATE SET owner_id=excluded.owner_id,guild_id=excluded.guild_id,"
                "enabled=excluded.enabled,scope_json=excluded.scope_json,revision=excluded.revision,updated_at=excluded.updated_at",
                (owner_id, scope["guild_id"], int(enabled), json.dumps(scope, sort_keys=True), new_revision, utc_now()),
            )
            self._audit(db, owner_id, None, "scope.save", "enabled" if enabled else "disabled")

    def create_token(self, owner_id, label, days):
        label = str(label).strip()
        if not 1 <= len(label) <= 80 or any(ord(ch) < 32 for ch in label):
            raise ToolError("Enter a token name of 1–80 characters.")
        if type(days) is not int or not 1 <= days <= 365:
            raise ToolError("Choose an expiration from 1 to 365 days.")
        self.require_owner(owner_id)
        self.initialize()
        with closing(self.write()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            guild = current_guild()
            row = load_active_grant(db, owner_id, guild)
            self._check_scope(db, owner_id, json.loads(row["scope_json"]))
            now = utc_now()
            count = db.execute(
                "SELECT COUNT(*) FROM dashboard_mcp_tokens WHERE owner_id=? AND guild_id=? AND revoked_at IS NULL AND expires_at>?",
                (owner_id, guild, now),
            ).fetchone()[0]
            if count >= TOKEN_LIMIT:
                raise ToolError("Revoke an active token before creating another (limit 10).")
            history = db.execute("SELECT COUNT(*) FROM dashboard_mcp_tokens").fetchone()[0]
            if history >= TOKEN_HISTORY_LIMIT:
                raise ToolError("Token history limit reached; ask the host administrator to archive old credential records.")
            token = "bedmcp_" + secrets.token_urlsafe(32)
            token_id = db.execute(
                "INSERT INTO dashboard_mcp_tokens(owner_id,guild_id,label,digest,created_at,expires_at) VALUES(?,?,?,?,?,?)",
                (owner_id, guild, label, token_digest(token), now,
                 (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()),
            ).lastrowid
            self._audit(db, owner_id, token_id, "token.create", "ok")
            return token

    def revoke(self, owner_id, token_id):
        self.require_owner(owner_id)
        self.initialize()
        with closing(self.write()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not eligible_owner(db, owner_id):
                raise ToolError("The protected Garden Owner is not active.")
            updated = db.execute(
                "UPDATE dashboard_mcp_tokens SET revoked_at=? WHERE id=? AND owner_id=? AND guild_id=? AND revoked_at IS NULL",
                (utc_now(), token_id, owner_id, current_guild()),
            ).rowcount
            if not updated:
                raise ToolError("Token is not available or already revoked.")
            self._audit(db, owner_id, token_id, "token.revoke", "ok")

    def authenticate(self, token):
        if not isinstance(token, str) or TOKEN_PATTERN.fullmatch(token) is None:
            raise ToolError("Invalid MCP credential.")
        digest = token_digest(token)
        with self.read() as db:
            token_row = db.execute(
                "SELECT id,owner_id,guild_id FROM dashboard_mcp_tokens WHERE digest=? AND revoked_at IS NULL AND expires_at>?",
                (digest, utc_now()),
            ).fetchone()
            if not token_row:
                raise ToolError("Invalid MCP credential.")
            row = load_active_grant(db, token_row["owner_id"], token_row["guild_id"])
            if token.startswith("bedoat_"):
                # OAuth grants are pinned to the exact consented revision/audience.
                oauth = db.execute(
                    "SELECT s.revision,s.resource,s.expires_at FROM dashboard_mcp_oauth_sessions s "
                    "JOIN dashboard_mcp_oauth_clients c ON c.client_id=s.client_id "
                    "WHERE s.token_id=? AND c.revoked_at IS NULL AND c.owner_id=? AND c.guild_id=?",
                    (token_row["id"], token_row["owner_id"], token_row["guild_id"]),
                ).fetchone()
                public_url = urlsplit(os.getenv("DASHBOARD_PUBLIC_URL", "").strip().rstrip("/"))
                endpoint = urlunsplit((public_url.scheme, public_url.netloc, "/mcp", "", ""))
                if not oauth or oauth["revision"] != row["revision"] or oauth["resource"] != endpoint or oauth["expires_at"] <= utc_now():
                    raise ToolError("OAuth connection expired or access scope changed.")
            scope = validate_config(json.loads(row["scope_json"]))
            if scope["owner_id"] != token_row["owner_id"] or scope["guild_id"] != token_row["guild_id"]:
                raise ToolError("MCP grant identity mismatch.")
            return dict(token_row), row["revision"], scope


def load_active_grant(db, owner_id, guild):
    if not eligible_owner(db, owner_id) or guild != current_guild():
        raise ToolError("MCP owner or guild is not eligible.")
    row = db.execute(
        "SELECT * FROM dashboard_mcp_grant WHERE singleton=1 AND enabled=1 AND owner_id=? AND guild_id=?",
        (owner_id, guild),
    ).fetchone()
    if not row:
        raise ToolError("HTTPS MCP is disabled.")
    return row


class HTTPSConnector(Connector):
    """Request-bound adapter; token validity and current scope are rechecked on every call."""

    def __init__(self, store, token):
        self.store = store
        self._token = token
        self.token_row, self.revision, _ = store.authenticate(token)
        self.paths = {
            "data.db": store.database,
            "message_context.db": find_message_context_database_path(),
            "staff_context.db": Path(os.getenv("STAFF_CONTEXT_DB_PATH", str(Path(__file__).resolve().parents[1] / "staff_context.db"))),
            "brobank.db": find_bank_database_path(),
        }

    def db(self, name="data.db"):
        if name not in DATABASES:
            raise ToolError("Unknown database.")
        return closing(readable_db(self.paths[name]))

    def load_config(self):
        row, revision, scope = self.store.authenticate(self._token)
        if revision != self.revision or row["id"] != self.token_row["id"]:
            raise ToolError("MCP access changed; retry with the current grant.")
        return scope

    def policy(self):
        keys = (*SAFE_SETTINGS, "MESSAGE_CONTEXT_EXCLUDED_CHANNEL_IDS", "EXCLUDED_VOICE_CHANNEL_IDS", "VC_EXCLUDED_USER_IDS")
        return {key: os.environ[key] for key in keys if key in os.environ}

    def policy_source(self):
        return "dashboard environment"

    def deployed_revision(self):
        # Host SOURCE-COMMIT is not mounted inside the dashboard container.
        return os.getenv("BROEDEN_SOURCE_COMMIT", "")

    def audit(self, name, owner_id, outcome):
        self.store.audit(self.token_row["owner_id"], self.token_row["id"],
                         name if name in TOOLS else "unknown", outcome)
        LOG.info("MCP tool=%s outcome=%s", name if name in TOOLS else "unknown", outcome)
