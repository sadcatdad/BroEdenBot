#!/usr/bin/env python3
"""Create the initial private MCP scope file on the production host.

Run interactively from the runtime directory; no scope is granted implicitly.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

from broeden_mcp import Connector, ToolError, runtime_policy, snowflake, MAX_IDS


def choose_ids(label, candidates):
    print(f"\n{label} (enter exact IDs separated by commas, or Enter for none)")
    text = input("> ").strip()
    ids = sorted(set(item.strip() for item in text.split(",") if item.strip()))
    if len(ids) > MAX_IDS or any(not snowflake(v) or v not in candidates for v in ids):
        raise ToolError("IDs must come from the displayed options; no configuration was written.")
    return ids


def choose_flag(label):
    return input(f"{label} [y/N] ").strip().lower() == "y"


def setup(path):
    if path.exists() or path.is_symlink():
        raise ToolError("Configuration already exists. Edit it privately or remove it explicitly to start over.")
    connector = Connector(path)
    guild = runtime_policy(path.parent / "service.env").get("GUILD_ID")
    if not snowflake(guild):
        raise ToolError("The deployed service.env must contain an explicit GUILD_ID.")
    with connector.db() as db:
        owners = [r[0] for r in db.execute("SELECT id FROM dashboard_users WHERE role='owner' AND status='active' AND auth_provider='password' AND access_source='legacy' ORDER BY id")]
        if len(owners) != 1:
            raise ToolError("Expected exactly one active protected password Owner. Configure the owner ID manually using the example instead.")
        channels = [dict(row) for row in db.execute("SELECT id,name,type,parent_name,nsfw FROM dashboard_discord_channels WHERE guild_id=? ORDER BY parent_name,position,name", (guild,))]
        sources = [dict(row) for row in db.execute("SELECT id,source_name FROM ai_kb_sources WHERE source_visibility='public' AND ai_enabled=1 ORDER BY source_name")]
    print("Bro Eden read-only MCP scope setup. Only approve content you are authorized to send to ChatGPT. Staff content is separate and opt-in. No raw SQL, bot actions, or secrets will be exposed.")
    for channel in channels:
        print(f"{channel['id']}  {channel['type']}  {channel['parent_name'] or '-'} / {channel['name']}" + (" [NSFW]" if channel['nsfw'] else ""))
    candidates = {str(row["id"]) for row in channels}
    config = {"owner_id": owners[0], "guild_id": guild}
    config["channel_ids"] = choose_ids("General message archive and message analytics channels", candidates)
    config["staff_channel_ids"] = choose_ids("Private staff archive channels (optional)", candidates)
    config["voice_channel_ids"] = choose_ids("Voice analytics channels", candidates)
    if set(config["channel_ids"]) & set(config["staff_channel_ids"]):
        raise ToolError("General and staff archive grants must not overlap.")
    print("\nPublic knowledge source IDs:")
    for source in sources:
        print(f"{source['id']}  {source['source_name']}")
    config["knowledge_source_ids"] = choose_ids("Public knowledge sources", {str(row["id"]) for row in sources})
    for key, label in (("allow_staff_notes", "Allow private staff notes by member ID?"),
                       ("allow_bank_totals", "Allow bank aggregates (no donors)?"),
                       ("allow_configuration", "Allow non-secret feature/model/budget settings?"),
                       ("allow_ai_usage", "Allow aggregate AI usage?")):
        config[key] = choose_flag(label)
    if not choose_flag("Save this private scope configuration?"):
        raise ToolError("Cancelled; no file written.")
    # Exclusive creation prevents replacing/re-enabling an existing grant.
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(config, output, indent=2)
        output.write("\n")
    enabled = connector.list_tools()
    print("Enabled tools: " + ", ".join(item["name"] for item in enabled))
    print("Scope saved. Use --check to verify before connecting the desktop application.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("mcp-owner.json"))
    parser.add_argument("--check", action="store_true", help="Check the active grant and tool catalog without editing anything.")
    args = parser.parse_args()
    try:
        if args.check:
            print("Enabled tools: " + ", ".join(item["name"] for item in Connector(args.config).list_tools()))
        else:
            setup(args.config.absolute())
    except (OSError, sqlite3.Error, ValueError, ToolError, EOFError) as error:
        print("Setup unavailable: " + (str(error) if isinstance(error, ToolError) else type(error).__name__), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
