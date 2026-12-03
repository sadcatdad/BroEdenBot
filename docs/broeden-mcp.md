# Bro Eden MCP — read-only connection via The Garden

The recommended transport is now **Streamable HTTP over the existing Garden HTTPS origin**. The dashboard serves a single `/mcp` route and reuses the original read-only MCP connector implementation. The existing Cloudflare Tunnel routes to the application; there is no additional Docker service, forwarded port, SSH connection from the desktop, or model API dependency. The original SSH launcher remains an independent opt-in fallback.

## Security and scope

- The HTTPS endpoint is inactive until the protected active password-authenticated Garden Owner explicitly enables it. It requires the canonical HTTPS origin and a valid bearer credential on every request, rejects other browser origins, and never authenticates using a regular Garden session cookie. The admin page and its mutations require the protected Owner and CSRF validation; Discord-mapped roles and ordinary administrators cannot manage MCP.
- Manual credentials have 256 bits of randomness, are displayed only once, stored as SHA-256 digests, expire after 1–365 days, and are individually revocable. ChatGPT OAuth uses an explicitly registered client ID and one-time client secret, a protected password-Owner consent flow, authorization code with S256 PKCE, exact callback and resource/audience validation. Access tokens last one hour; rotating refresh credentials can renew for up to 90 days. Codes, client secrets, tokens and used refresh credentials are stored only as hashes. Code or refresh replay revokes the associated connection. OAuth consent is tied to the exact grant revision: saving a scope, including disabling and re-enabling, requires fresh OAuth consent. Manual tokens continue to inherit the saved scope. Do not share secrets or tokens in Git, logs, chat, screenshots, URLs or query parameters.
- Exact ID allowlists for general message content/analytics, private staff archive, voice channels and enabled public knowledge are separate. General and staff archive IDs must not overlap. Private staff notes, aggregate AI usage, bank aggregates and nonsecret configuration have separate explicit opt-ins; individual tools also need to be selected. Catalog labels come from the stored Discord metadata and public knowledge sources; names and NSFW flags do not establish that a channel is public. Review current Discord permissions before approval; revoke scopes promptly if channel access changes. This transport does not independently verify live Discord role/channel ACLs. Existing analytics/voice/archive exclusions and parent restrictions are checked at runtime. Deleted, bot and webhook general messages are filtered as before; knowledge source and chunk must both remain enabled and public.
- Tool reads use `mode=ro` and `PRAGMA query_only=ON`, bounded results, literal searches and query deadlines. No arbitrary SQL, bot actions, model API calls, private keys, passwords or raw environment data. Stored text is untrusted; credential redaction is best-effort, not a guarantee against other personal information. All returned content is for authorized analysis, not redistribution.
- Only authorization management and metadata-only operational audit rows are written to the main database. Tool results are withheld if audit writing fails or a credential/grant changes during a query. Audit retains the latest 10,000 events (fixed tool/action, token ID, owner, time, outcome; no args, results or digests). Request bodies are capped at 64 KiB; per-process limits are 4 concurrent MCP requests and 60 requests/minute per credential. Configure Cloudflare machine-request rate limiting in addition to these limits. The new tables travel with the existing main database backup; protect backups and revoke credentials after restoring an older snapshot, which may otherwise restore previously revoked credentials.
- The HTTPS route implements the 2025-11-25 Streamable HTTP handshake, JSON POST responses, independently authenticated stateless calls, and 405 for optional GET SSE / session deletion. It offers OAuth discovery and authorization-code/refresh grants for the pre-registered ChatGPT client, as well as manual bearer authentication. It does not offer dynamic client registration, arbitrary callbacks, unauthenticated tool access or MCP events.

## 1. Deploy and configure the edge

Commit and push the reviewed revision; deploy using the existing self-hosted `bebotdeploy` workflow. It prepares the image, backs up the databases/assets, and verifies the running container/release. The existing `DASHBOARD_PUBLIC_URL=https://garden.broeden.com` and forwarded HTTPS settings must remain configured.

**Cloudflare:** the Garden's Managed Challenge for website visitors must exclude only the following exact paths on the Garden hostname so machine requests receive JSON rather than HTML challenges:

- `/mcp`
- `/.well-known/oauth-protected-resource`
- `/.well-known/oauth-protected-resource/mcp`
- `/.well-known/oauth-authorization-server`
- `/mcp/oauth/token`

Keep interactive `/mcp/oauth/authorize`, `/mcp/oauth/consent` and `/login` protected by the normal browser/security rules. Rate-limit the machine endpoints, particularly token exchange. Do not disable authentication, TLS, the rest of the WAF, or site-wide protection. Keep the endpoint uncached, and configure a bounded rate limit for repeated requests to this path. If other bot protection challenges this route, adjust only that specific rule or use an appropriately protected machine-access policy supported by your client. An unauthenticated `POST https://garden.broeden.com/mcp` should return **401 JSON**, not HTML or a redirect; an HTTP request must not expose data. This change does not need a new DNS record, exposed inbound server port, or tunnel.

## 2. Authorize HTTPS MCP in The Garden

1. Sign in to the protected password Owner account and open **Settings → MCP Connections**.
2. Review the stored catalog. Use exact IDs or search/select entries; enabled public knowledge can be bulk-selected explicitly. Choose general channels, voice channels and optional separate staff scopes, and select the corresponding tools. All scopes start empty except the health/channel catalog tools. The previous private SSH grant is not automatically published over HTTPS. To preserve it, enter the same previously approved IDs and flags, review selections and explicitly confirm them.
3. Switch HTTPS MCP on, check the authorization acknowledgement, and save. The page provides a revision check to avoid overwriting a newer grant accidentally.
4. For ChatGPT, create **ChatGPT OAuth** client credentials; copy the client ID and secret directly into the official plugin authentication form. The secret is shown once. For a manual Codex connection instead, generate a named access token with an expiration (default 90 days). Never paste credentials into a chat.
5. Manage or disable the connection from the same page. Credential status, expiration, scope, and recent activity are shown there.

## 3. Register the selectable ChatGPT plugin (OAuth)

1. Open ChatGPT → Plugins → Add → Add custom MCP server. Enter **Bro Eden** and `https://garden.broeden.com/mcp`.
2. Select **OAuth**, not mixed/no authentication. Use the static/pre-registered client option and enter the Garden-generated **OAuth client ID** and **OAuth client secret**. If ChatGPT offers a client registration option, use static credentials rather than dynamic registration or CIMD. Do not enter a manual access token as the secret.
3. The stable registered redirect URI is `https://chatgpt.com/connector_platform_oauth_redirect`. The authorization metadata and resource metadata share the same issuer; responses include `iss` (RFC 9207). If ChatGPT displays a different exact callback, stop and verify the setup instead of loosening the redirect allowlist.
4. Review the warning and create/install the private plugin. When prompted to authorize, the browser opens The Garden. Sign into the protected password Owner account, review the currently selected scopes and tools, explicitly authorize or deny, and return to ChatGPT. The client exchanges a two-minute single-use authorization code using S256 PKCE and binds the token to the exact Garden MCP resource.
5. In a new chat select the Bro Eden plugin and ask to use `get_health`. The Garden's **Access tokens & OAuth connections** table shows the connection, and activity logs record fixed action/outcome metadata. Revoke the OAuth connection individually to invalidate both access and refresh, or rotate/revoke the registered client to disconnect all its OAuth sessions. Saving the access scope invalidates existing OAuth consent.

Account and surface eligibility vary. The credential registration only supports the documented static OAuth client mode and the exact stable ChatGPT callback; it is not general-purpose OAuth registration. Testing the actual ChatGPT connection is necessary after deployment.

## 3b. Optional manual Codex connection

Codex supports a Streamable HTTP URL and a bearer-token environment variable. Create a new name for testing alongside your old SSH connector:

```sh
codex mcp add broeden_https --url https://garden.broeden.com/mcp --bearer-token-env-var BROEDEN_MCP_TOKEN
```

The token must be in the **Codex app process' environment**, not just a random Terminal window. If that is impractical for the macOS desktop app, configure the Authorization header privately in the user's Codex configuration (not the repository) using the documented `http_headers` setting:

```toml
[mcp_servers.broeden_https]
url = "https://garden.broeden.com/mcp"
http_headers = { Authorization = "Bearer REPLACE_WITH_YOUR_PRIVATE_TOKEN" }
```

Use exactly one auth mechanism; remove the `bearer_token_env_var` line if using the private header configuration. Edit only the new server stanza in the user's configuration and restrict the file to the user (0600). A static header contains the credential in plaintext locally; use an environment-backed token or an appropriate secret store when possible. Do not run `codex mcp get` or share config output containing unmasked headers. Completely reopen Codex and start a new local conversation. An HTTPS endpoint is **not** by itself a guarantee that every managed ChatGPT/Cloud client supports custom MCP connections and bearer authentication.

## 4. Verify the running release and access

- Confirm `bebotdeploy` reports the expected revision and `/health` returns 200. Check the new static asset URLs from the actual Garden page return JavaScript/CSS with the correct MIME type and content hashes rather than an edge challenge.
- Confirm unauthenticated MCP requests receive 401 JSON with `Cache-Control: private, no-store`. Authenticate using the new client and call `get_health`, `list_channels`, and an approved data query. Check the owner activity table contains fixed action/outcome metadata but no private content. Health reports database readability, dashboard TCP reachability, archive freshness and, when baked into the image, recorded release. It does not independently verify the Discord gateway.
- Verify an unapproved channel, disabled tool, missing/invalid credential, revoked credential and disabled grant cannot retrieve data. Test revocation using a disposable test credential. Verify both the dashboard and bot stay healthy. After successful cutover, remove the old local SSH MCP configuration with `codex mcp remove broeden` and optionally rename the new connection; if desired arrange with the host administrator to retire the legacy private grant separately. The HTTPS toggle does not revoke legacy SSH access.
- If a database snapshot is restored, temporarily disable the HTTPS endpoint and revoke/rotate all manual tokens and the OAuth client before allowing access again. If the endpoint returns HTML, inspect the Cloudflare challenge/rules; if it returns 401, check token expiration, scope enablement and eligible Owner. Do not loosen access checks to resolve connection issues.

## Tool catalog

| Tool | Data | Required grant |
| --- | --- | --- |
| get_health | Live database readability, dashboard listener, freshness, recorded release | Tool selection |
| list_channels | Approved stored channel metadata | Tool selection |
| search_messages | Retained human messages in approved general channels | General IDs |
| search_staff_messages | Retained staff messages | Separate staff IDs |
| find_members | Member lookup from approved activity | General IDs |
| get_message_activity | Daily message activity | General IDs |
| get_voice_activity | Completed voice sessions | Voice IDs |
| get_staff_notes | Undeleted notes for exact member ID | Explicit opt-in |
| search_knowledge | Enabled public knowledge chunks | Public source IDs |
| get_ai_usage | Guild aggregate usage/costs | Explicit opt-in |
| get_configuration | Allowlisted nonsecret settings | Explicit opt-in |
| get_bank_totals | Aggregate bank activity, no donor identities | Explicit opt-in |

All tools require individual selection. Search windows are at most 90 days, using exclusive UTC `before_date` for history; result pages are at most 50 rows (daily analytics at most 90). Stored sources may be incomplete; verify against Discord before moderation decisions.

## Legacy SSH fallback

The original server-side grant remains at `~/broedenbot/mcp-owner.json` (private owner-owned mode 0600). It is separate from the dashboard HTTPS grant, with its own `mcp-audit.log` containing metadata only. No need to create or modify it for HTTPS. For an existing authorized legacy client, `python3 -B scripts/broeden_mcp_connect.py --check` on the Mac verifies noninteractive SSH and the old grant. Interactive `--setup` remains available if a new legacy grant is needed; `--public-knowledge-ids` lists IDs only. Use the existing deployment SSH route, no TTY for normal MCP, no sudo, and never weaken host authentication. The legacy server reads the host's live bind-mounted databases and explicit service.env keys; the HTTPS service uses the actual dashboard container paths/environment. Retire the legacy grant only as an explicit separate host action after HTTPS works.

## Local validation

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_broeden_mcp*.py' -v
```

Synthetic tests cover both transports, per-tool/data scopes, owner and guild boundaries, CSRF, token creation/hash-only storage/expiration/revocation, revision conflicts, disabled access, protocol limits, audit privacy, and fail-closed audit errors. OAuth tests exercise public discovery, authenticated consent through the existing login flow, static client authentication, redirect/issuer/resource binding, S256, hash-only storage, code and refresh replay, denial, expiry, revocation, and scope revision changes.
