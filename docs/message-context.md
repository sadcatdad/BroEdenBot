# Full-server message context archive

BroEdenBot's message context archive is a private staff moderation tool that
stores live Discord message content in a separate `message_context.db`
database. Authorized staff can search stored messages, reconstruct timelines,
and ask Gemini for neutral, evidence-based recaps of selected timeframes.

This is not the activity-stats system. Activity stats store message counts
only. Public `/ask` never opens or searches the message-context database.

## Privacy and access

This feature stores message content. Leave it disabled until server leadership
has approved the channels, access roles, retention policy, and member-facing
privacy disclosures that apply to the server.

Only users listed in `BOT_OWNER_USER_IDS` or members with a role listed in
`MESSAGE_CONTEXT_ALLOWED_ROLE_IDS` can use `/context`. By default, replies
are ephemeral except a successful `/context user` evaluation, which posts to
the invoking channel. Search, summarize, timeline, user, and channel accept
`post_to:<text channel>` to deliberately share a successful response in a
selected channel in the same server. The invoker receives a private message
link. `channel` selects source history; `post_to` selects the destination.
Choose a staff channel for archive excerpts and staff summaries: everyone with
View Channel in the destination can read the posted response. Help, status,
validation errors, empty results, and failures remain private. An empty
allowed-role list does not grant administrators access; only configured bot
owners remain authorized.

Channel delivery checks the invoker's current archive access and View Channel
and Send Messages permissions, plus the bot's View Channel, Send Messages, and
Embed Links permissions. It reloads membership and destination overwrites
before retrieval and again before publishing, so access lost during AI
generation prevents posting. Posted results suppress member and role pings.
Restart the bot to synchronize the new slash-command options with Discord.

A successful `/context user` response posts a community contribution overview
and a five-category rubric in one message. Set `post_to` to choose the
destination. With the option omitted, the result appears in the invoking
channel. The command starts with a private acknowledgement and confirms a
destination post with a private message link. Current archive access and
destination permissions still govern publication.

The report uses fixed category descriptions, evidence ratings, and aggregate
coverage. It shares no raw messages, source links, command histories,
allegations, or model-written summaries. Use the staff archive tools to review
conduct and original messages in context.

The bot renders the rubric image locally and attaches it to the second embed.
Missing Attach Files permission, rendering failures, and definite upload
rejections fall back to the complete text rubric. The score and category
ratings are also available as text and in the image description.

### Community contribution rubric v2

The bot adds evidence-based bonuses to a baseline of 70. The maximum bonuses
are 10 for connection, 7 for inclusion, 6 for support, 4 for initiative,
and 3 for constructive conduct. A category earns a quarter of its maximum
for each rating level:

- 0 means no clear example observed.
- 1 means one clear example.
- 2 requires examples in two separate sessions.
- 3 requires examples in at least three sessions across three dates.
- 4 requires at least four sessions across four dates spanning at least 21 days.

Sessions group the target’s messages in a channel within 30-minute gaps.
A score needs five interpretable sessions. Evidence spanning at least 21 days
is required for scores of 90 or above. The score measures observed community
contribution. Unavailable activity does not count against it.

### Eligible sources and coverage

The bot evaluates channels the member can currently view and read through
@everyone or an ordinary role. Known staff role grants, private threads,
staff and moderation channel labels, unknown channels, and configured archive
exclusions are excluded. Deleted, bot, webhook, and unattributable activity
is excluded. An optional `channel` narrows the source within that scope.
Nearby replies in the same channel help interpret the exchange. Only the
selected member’s messages can earn rubric credit.

The default selection spans 90 days and up to 2,500 messages. The limit can be
raised to 5,000, with stable sampling across weeks and channels. Counts
distinguish successfully processed messages from matching messages. Partial
batches reduce confidence. The first uncached batch validates the model path
before the remaining calls run concurrently.

Gemini uses `AI_MODEL_FAST` to return only category labels and message IDs.
The bot validates each batch against its input and calculates the score locally.
A missing model, rate limit, or budget block produces a private diagnostic.
Successful batches are cached in memory for 20 minutes and can be reused on a
retry. Deploy code changes with `bebotdeploy`.

With archive tracking enabled, `message_context_command_usage` stores minimal
live command metadata: invocation IDs, member/application/channel/parent IDs,
command path, timestamp, observation source/confidence, optional response
message ID, and optional NSFW-access role state. It never stores command
arguments or response contents. Records follow the archive's configured
channels, exclusions, and retention. Tracking starts after this update; it
does not reconstruct historical slash calls from CSVs.

The bot can record its own command invocations, including commands whose
responses are ephemeral. Those private invocation records never appear on
public evaluation cards or feed the scoring model. For other bots, only
visible public responses with Discord interaction metadata are observable.
Follow-ups and repeated gateway events are deduplicated by application and
interaction ID. A later edited response may enrich an unknown command name
without changing the original timestamp or access-role snapshot.

Legacy response metadata can supply the exact command name. Modern metadata
may omit it; those calls remain unknown. Optionally configure
`MESSAGE_CONTEXT_RANK_BOT_IDS` to recognize textual rank-and-level responses
from trusted bots as **inferred rank responses**, separately from exact
`/rank` observations. Image-only rank cards cannot be interpreted. Other bots'
private/ephemeral command uses are unavailable.

The archive stores text and message metadata. It does not download attachment,
image, or video files. It stores attachment counts and filenames only.

## Configuration

```dotenv
MESSAGE_CONTEXT_ENABLED=false
MESSAGE_CONTEXT_CHANNEL_IDS=
MESSAGE_CONTEXT_EXCLUDED_CHANNEL_IDS=
MESSAGE_CONTEXT_ALLOWED_ROLE_IDS=
MESSAGE_CONTEXT_DB_PATH=message_context.db
MESSAGE_CONTEXT_TRACK_DELETES=true
MESSAGE_CONTEXT_TRACK_EDITS=true
MESSAGE_CONTEXT_IGNORE_BOTS=true
MESSAGE_CONTEXT_RETENTION_DAYS=
MESSAGE_CONTEXT_NSFW_ACCESS_ROLE_IDS=
MESSAGE_CONTEXT_RANK_BOT_IDS=
```

- `MESSAGE_CONTEXT_ENABLED` defaults to `false`. No live content is stored
  while it is false.
- Leave `MESSAGE_CONTEXT_CHANNEL_IDS` empty to track every visible guild text,
  thread, and forum-post message except excluded channels. When populated,
  only listed channels and their threads are tracked.
- `MESSAGE_CONTEXT_EXCLUDED_CHANNEL_IDS` always wins over the include list.
  A listed forum or text parent also excludes its threads.
- `MESSAGE_CONTEXT_ALLOWED_ROLE_IDS` is the staff command allowlist. Bot owners
  are also allowed.
- `MESSAGE_CONTEXT_DB_PATH` defaults to `message_context.db`.
- Edit and delete tracking default to enabled. Deletes mark captured rows;
  they do not erase the stored row.
- Bot messages are ignored by default. Webhook messages are always ignored for
  now.
- Leave `MESSAGE_CONTEXT_RETENTION_DAYS` empty for indefinite retention. A
  positive number enables daily pruning of older rows.

New live and CSV-imported content has obvious token, password, API-key, secret,
and bearer-authorization patterns redacted before storage. Retrieval applies
the filter again for older rows. Untrusted non-Discord URLs are not rendered as
jump links or supplied to Gemini as source links.

Optional Gemini model overrides are `MESSAGE_CONTEXT_MODEL` and
`MESSAGE_CONTEXT_FALLBACK_MODEL`. Otherwise the archive uses the configured
ModAI models and then its built-in defaults.

## Required Message Content Intent

In the Discord Developer Portal:

1. Open the BroEdenBot application.
2. Open **Bot**.
3. Enable **Message Content Intent** under privileged gateway intents.
4. Save the change.
5. Restart or deploy BroEdenBot.
6. Run `/context status`, send a test message in a tracked channel, and run
   `/context status` again. It should report that message content was observed.

The intent is requested in `main.py`, but the Developer Portal setting is also
required. If content is unavailable, the cog logs a warning and continues
without crashing.

## Commands

- `/context help` explains the private archive and its capture boundary.
- `/context status` shows enabled state, observed intent status, tracking mode,
  include/exclude counts, database size, source counts, date coverage, FTS,
  retention, edit tracking, and delete tracking.
- `/context search query:<text> [channel] [user] [after] [before] [source]
  [limit] [post_to]` performs deterministic local FTS5 or LIKE search. It returns short
  excerpts, timestamps, channels, authors, source labels, and jump links.
- `/context summarize after:<time> [before] [channel] [topic] [style]
  [include_links] [post_to]` produces a neutral staff recap.
- `/context timeline after:<time> [before] [channel] [topic] [granularity] [post_to]`
  builds a chronological narrative.
- `/context user user:<member> [timeframe:<24h|3d|7d|14d|30d|60d|90d>]
  [channel] [include_bots] [max_messages] [post_to]` is an authorized-staff command
  that posts a public overview and a separate rubric scorecard. Defaults are
  90 days and 2,500 messages (maximum 5,000), sampled across the requested
  period and channels when capped. See eligible sources and the rubric above.
- `/context channel channel:<channel> timeframe:<1h|6h|12h|24h|3d|7d|14d|30d>
  [topic] [include_bots] [max_messages] [post_to]` reviews a stored channel timeframe.

Dates accept ISO dates/times plus `yesterday` and `today`. Examples:

```text
/context summarize after:2026-06-21 20:00 before:2026-06-21 23:00
/context timeline after:yesterday before:today
/context search query:"NSFW access"
/context channel channel:#general timeframe:24h post_to:#staff
/context summarize after:yesterday post_to:#staff
```

Gemini commands retrieve locally first, cap the number of rows, summarize
bounded chunks, and combine those chunk summaries. User reviews sample across
the period and channels; other commands retain their most-recent retrieval. The database is never sent
wholesale. Large selections report that retrieval was capped and should be
narrowed for finer detail.

## Historical CSV import

Place DiscordChatExporter CSV files under `imports/message_context/`. The
importer supports the standard `AuthorID`, `Author`, `Date`, `Content`,
`Attachments`, and `Reactions` columns plus common alternate names. Reactions
are ignored. If an export has no message ID, the importer creates a
deterministic fallback ID.

Dry run:

```bash
.venv/bin/python scripts/import_message_context.py \
  --folder imports/message_context \
  --guild-id YOUR_GUILD_ID \
  --dry-run
```

Real import:

```bash
.venv/bin/python scripts/import_message_context.py \
  --folder imports/message_context \
  --guild-id YOUR_GUILD_ID \
  --archive-completed
```

Use `--channel-id` and `--channel-name` when they cannot be inferred from the
export or its filename. `--archive-duplicates` also archives files containing
only already-imported rows. Failed files stay in place. The importer skips
`archive`, `local_archive`, `broken`, and `repaired` folders.

### Full CSV export strategy

Use the combined terminal importer for full-server CSV coverage:

```bash
.venv/bin/python scripts/import_full_csv_exports.py \
  --folder imports/message_context \
  --guild-id YOUR_GUILD_ID \
  --dry-run

.venv/bin/python scripts/import_full_csv_exports.py \
  --folder imports/message_context \
  --guild-id YOUR_GUILD_ID \
  --archive-completed \
  --archive-duplicates
```

Every CSV contributes content to private `message_context.db`. The same CSV
contributes counts-only `csv_backfill` activity only if its channel ID has not
already been imported successfully from JSON. IDs come from CSV columns or the
filename’s final `[channel_id]`; unknown-ID files remain context-only.

Use `--context-only` to omit activity. `--force-activity` overrides JSON
coverage detection and may duplicate totals. Public `/ask` never uses this
archive.

## Operational test

Use a test configuration such as:

```dotenv
MESSAGE_CONTEXT_ENABLED=true
MESSAGE_CONTEXT_CHANNEL_IDS=
MESSAGE_CONTEXT_EXCLUDED_CHANNEL_IDS=
MESSAGE_CONTEXT_ALLOWED_ROLE_IDS=YOUR_STAFF_ROLE_ID
MESSAGE_CONTEXT_IGNORE_BOTS=true
MESSAGE_CONTEXT_TRACK_EDITS=true
MESSAGE_CONTEXT_TRACK_DELETES=true
```

Then:

1. Run `/context status`.
2. Send a test message in a normal visible channel.
3. Run `/context search query:<part of the test message>`.
4. Run `/context summarize after:<start> before:<end>`.
5. Run `/context timeline after:<start> before:<end>`.
6. Dry-run and then perform a CSV import.
7. Run `/context search source:imported_csv query:<known imported text>`.

## Limitations

- Messages sent before tracking was enabled are unavailable unless imported.
- The bot cannot capture channels it cannot see.
- Content cannot be captured without Message Content Intent.
- Deleted messages can be marked deleted only if they were captured first.
- Edit history is not retained; only the latest captured content is stored.
