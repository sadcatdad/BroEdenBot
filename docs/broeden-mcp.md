# Bro Eden MCP — Phase 1 (read-only)

The private MCP server provides a small named tool catalog for the ChatGPT/Codex desktop app and other stdio MCP clients. It runs as a separate Python process on the **existing self-hosted Linux server**, reads the live Docker bind-mounted SQLite files, and communicates over authenticated SSH stdin/stdout. It does not launch another Discord client, invoke Gemini or OpenAI APIs, expose a public HTTP endpoint, require a new hosting subscription, or restart the running bot to serve requests. Regular ChatGPT web/mobile custom plugins are a separate integration and are out of scope.

## Security boundary

- SSH is the transport authentication; the same host account must own the private `mcp-owner.json` scope file (mode `0600`). The desktop launcher uses noninteractive SSH, no pseudo-terminal, no `sudo`, and a fixed remote Python command. A dedicated restricted SSH account/key is preferable for long-term use; the existing deployment account may be used for initial owner-only setup if it already has access. This is not a replacement for host-level SSH authorization. Do not give the key or shell access to other users. Do not broaden permissions or enable passwordless sudo to make the connector work.
- Grant is tied to the deployed `GUILD_ID` and the protected active password-authenticated Garden Owner ID. The server re-reads that account and the private scope file each call; Discord-mapped accounts are not supported in Phase 1 because they require live Discord membership/role validation. Disabled Owners, missing/malformed configuration, inaccessible databases, and invalid scope fail closed. `service.env` is used only for explicitly named nonsecret keys (including guild and exclusions); the server never exposes raw environment files, tokens, passwords, API keys, or hashes.
- Exact approved IDs only: general text archive/analytics, private staff archive, voice channels, and public knowledge source IDs are separate allowlists. No wildcard, arbitrary SQL, unrestricted schema inspection or arbitrary file read. General text/voice channel grants require current stored metadata; dashboard-managed and deployment message archive exclusions, including parent channels, are applied to general context. Staff channel content is only available via the separate staff grant. Analytics applies configured exclusions; voice reflects only completed live sessions and excludes configured users and ignored rows. Parent/role and live Discord permission changes are not independently verified by the connector: review grants when channel access changes and revoke scopes promptly. Historical staff channel IDs can be granted manually only after confirming entitlement.
- The connector makes SQLite connections using `mode=ro` and `PRAGMA query_only=ON`, does not initialize or migrate schema, and sets a query deadline. Request size, result text, page size, offset, date range and allowlist lengths are bounded. Search is literal, not arbitrary SQL or FTS syntax. Public knowledge data must be enabled and have public visibility on both source and chunk. Deleted messages, bots, and webhooks are excluded from general archive searches; deleted staff messages and notes are excluded. Known credential patterns are redacted, but stored text remains untrusted and redaction is not a guarantee against all personal information. Return text is limited to 1,200 characters per field; results are for authorized analysis, not redistribution.
- The only intentional tool-call write is an append-only operational `mcp-audit.log` beside the config (mode `0600`), recording time, owner ID, fixed tool name and outcome only. No arguments, prompts, retrieved content or raw errors are stored there. If the private audit log is unavailable, data is not returned. This is separate from Garden mutation audit history. Monitor/rotate the log privately; remove access and stop the MCP client when not needed.

## Connect to the existing host

This service is shipped with the repo. Use the existing self-hosted Git deployment workflow, not Railway. It adds no application route or Python package dependency. If the approved source revision is already present in `~/broedenbot/source`, the standalone connector can run without restarting the app. Otherwise deploy the approved revision via `bebotdeploy` (follow the existing safe restart-window and release/health verification). The MCP process is separate from the deployed app container and uses the same persistent `state/` directory.

### 1. Authorize the connector on the server

On your Mac you can reuse the existing deploy SSH route directly:

```sh
python3 -B "$HOME/Documents/BroEdenBot/scripts/broeden_mcp_connect.py" --setup
```

This opens the server's interactive scope setup. It does not redeploy or restart the bot. When the setup asks for public knowledge sources, you can collect all enabled public source IDs without copying each row manually: in a separate Mac Terminal tab, run `python3 -B "$HOME/Documents/BroEdenBot/scripts/broeden_mcp_connect.py" --public-knowledge-ids`. Review the returned comma-separated list and paste it into the setup prompt if approved. It outputs IDs only, not knowledge content. If you need to replay approved answers, `--setup-from-stdin` invokes the same server setup without a terminal; it still validates the IDs and requires an explicit final save answer. Keep any production IDs and private configuration out of Git. After saving, run the same command with `--check` instead of `--setup` to verify noninteractive SSH and the server-side grant.

From an authenticated terminal on the Linux host (not inside the bot container):

```sh
cd ~/broedenbot
python3 -B source/scripts/broeden_mcp_setup.py
```

The setup detects the single active password Owner, reads the configured guild, and displays the stored channel and enabled public knowledge source IDs. Only enter the specific IDs you approve for each category. Enable staff notes, bank aggregates, configuration and AI usage separately if desired. All optional grants start disabled. The script creates a private `mcp-owner.json` only after confirmation, without overwriting an existing file. If setup needs to be performed manually, copy `source/docs/mcp-owner.json.example` to `~/broedenbot/mcp-owner.json` with mode `0600` and replace the intentionally invalid Owner/guild placeholders with verified IDs. Never commit the private configuration, logs, data or secrets, or paste them into ChatGPT.

Validate the grant locally on the host:

```sh
python3 -B source/scripts/broeden_mcp_setup.py --check
```

The SSH account needs read access to the existing live databases and SQLite WAL/SHM sidecars, and private write access to its MCP audit log. Do not switch SQLite to immutable mode or copy the files out of the running server; that can miss recent committed data. If the account cannot read the files, ask the host administrator to arrange appropriately restricted access. Check the configured Compose environment and exclusions (including `service.env`) before approving scopes. If channel metadata is absent/stale, refresh it through Garden before configuring archive tools.

### 2. Connect the Mac desktop client

On the Mac, run (with an authenticated noninteractive SSH route):

```sh
codex mcp add broeden -- /usr/bin/python3 "$HOME/Documents/BroEdenBot/scripts/broeden_mcp_connect.py"
codex mcp list
```

Alternatively, in desktop Settings → MCP servers, add a **STDIO** server named `broeden`, command `/usr/bin/python3`, argument the absolute path to `scripts/broeden_mcp_connect.py` in your local checkout. Reload/restart the desktop app if needed. The helper reuses `bebotdeploy`'s existing SSH route (including its configured identity/proxy settings) without evaluating the remote shell alias. For a dedicated account, append `--ssh-target YOUR_SSH_ALIAS --server-root /absolute/path/to/broedenbot`. Make sure the host key is verified, authentication works without a prompt, and any network/tunnel prerequisites are running; MCP stdio cannot accept a password or MFA prompt. If the current SSH hostname cannot resolve, restore the existing network path before trying again.

### 3. Verify end to end

Make a safe `get_health` tool call in a new desktop session, then request `list_channels` and one approved `search_messages` or `get_message_activity` query. Confirm the results come from the production host, the audit log records the names/outcomes only, no unauthorized channel is readable, and the bot/dashboard remain healthy. The dashboard TCP listener check is not equivalent to application or Discord gateway readiness; continue using the established deploy health verification. A successful local fixture test is not evidence of production connectivity. Disable the connector by removing/renaming its private scope file or using `codex mcp remove broeden`; removing a client registration alone does not revoke another authorized SSH account.

## Tool reference

| Tool | Data | Scope |
|---|---|---|
| `get_health` | DB readability, dashboard TCP reachability, approved archive freshness | Owner |
| `list_channels` | Approved IDs/names and stored metadata timestamp | Owner |
| `search_messages` | Archived non-deleted human messages, excerpts, timestamps and Discord jump links | General channel IDs |
| `search_staff_messages` | Archived staff messages and provenance | Separate staff channel IDs |
| `find_members` | IDs and names observed in approved message analytics (not live roster) | Analytics channels |
| `get_message_activity` | Daily message counts, active members, optional member filter | Analytics channels |
| `get_voice_activity` | Completed recorded voice sessions, duration/countable time and active members (not imported or live sessions) | Voice IDs |
| `get_staff_notes` | Non-deleted notes for an exact user ID | Separate explicit opt-in |
| `search_knowledge` | Bounded excerpts from enabled public knowledge chunk/source pairs | Source IDs |
| `get_ai_usage` | Aggregated request/token/failure/budget/cost statistics by command and model | Explicit opt-in |
| `get_configuration` | Strictly validated allowlisted persisted/runtime values; not raw env | Explicit opt-in |
| `get_bank_totals` | Single-server Bro Bank aggregate totals/balance; no donor identities or notes | Explicit opt-in |

Archive searches support a maximum 90-day window; use `before_date` (exclusive UTC date) to page through older historical periods. All queries return at most 50 rows per page (daily analytics at most 90 days); `next_offset` indicates more results. Missing dates and channels are not proof of no activity. The stored sources may be incomplete; verify context against Discord before moderation decisions. AI usage is guild-scoped, so older entries that lack guild IDs are not included. Config values from environment or SQLite are not proof that an already running process reloaded them.

## Local validation

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_broeden_mcp.py -v
```

The synthetic fixtures test stdio discovery and calls, every tool category, read-only enforcement, cross-guild and channel restrictions, dynamic Owner revocation, staff/knowledge visibility, deleted message filtering, credential redaction, historical windows, audit privacy, and SSH launch without a TTY. There are no dashboard UI changes.
