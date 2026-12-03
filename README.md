# BroEdenBot

BroEdenBot is a Discord community bot for Bro Eden. It provides member-facing
server guidance, moderation guidance, staff notes, voice-channel activity
tracking, live statistics, queues, polls, leaderboards, and bank tracking.

The bot loads every Python cog in `cogs/` and synchronizes its application
commands when it starts. If `ENABLED_MODULES` is set, mapped cogs load only
when their module name is enabled; leaving it blank preserves load-all behavior.

For a module-by-module architecture and reliability map, see
[docs/codebase-map.md](docs/codebase-map.md).

## Command notation

- `<input>` means the input is required.
- `[input]` means the input is optional.
- **Ephemeral** responses are visible only to the person who ran the command.
- Legacy queue commands use the `!` prefix.

## Permissions

| Feature | Who can use it |
| --- | --- |
| `/ask` | All server members |
| `/verify <user>` | Staff with a configured Discord role in an approved verification ticket channel or thread |
| `/knowledge sources add`, `/knowledge sources list`, `/knowledge sources remove`, `/knowledge sources sync` | Administrators or members with **Manage Server** |
| `/bot help`, `/bot status`, `/bot logs`, `/bot restart`, `/bot deploy` | Users listed in `BOT_OWNER_USER_IDS`; administrators only when `BOT_OWNER_ALLOW_ADMINS=true` |
| `/ai test`, `/ai status`, `/ai kb` commands | Users listed in `BOT_OWNER_USER_IDS`; administrators only when `BOT_OWNER_ALLOW_ADMINS=true` |
| `/staffai help`, `/staffai status`, `/staffai ask`, `/staffai search`, `/staffai summarize` | Roles listed in `STAFF_AI_ALLOWED_ROLE_IDS` or users listed in `BOT_OWNER_USER_IDS` |
| `/context help`, `/context status`, `/context search`, `/context summarize`, `/context timeline`, `/context user`, `/context channel` | Roles listed in `MESSAGE_CONTEXT_ALLOWED_ROLE_IDS` or users listed in `BOT_OWNER_USER_IDS` |
| `/rulecard draft` and **Draft Rule Reminder** message action | Administrators or roles listed in `MODAI_ALLOWED_ROLE_IDS` |
| `/checklist` commands and management controls | Roles listed in `CHECKLIST_ALLOWED_ROLE_IDS` or users listed in `BOT_OWNER_USER_IDS` |
| `/remind personal` | Roles in `REMINDER_PERSONAL_ALLOWED_ROLE_IDS`; blank allows all members. Staff-only targeting and channel delivery remain separately protected. |
| `/remind event` | Roles in `REMINDER_EVENT_ALLOWED_ROLE_IDS`; blank falls back to `REMINDER_ALLOWED_ROLE_IDS` and configured staff/admin roles. |
| `/remind manage` | Roles in `REMINDER_MANAGE_ALLOWED_ROLE_IDS`; blank allows all members to manage their own reminders. `REMINDER_MANAGE_ALL_ROLE_IDS` controls guild-wide management. |
| `/remind subscriptions`, `/events`, and event **Remind Me** buttons | Roles in `REMINDER_SUBSCRIPTIONS_ALLOWED_ROLE_IDS`; blank allows all members. |
| Dashboard `/events` schedule and DM controls | Signed-in current server members mapped to **Verified Member** (or a higher event-management dashboard role). |
| Dashboard event create/edit/cancel | **Party Captain** can create and manage their own one-time events. Owner/Administrator can manage all one-time events. Recurring Discord events are read-only. |
| The Garden **My BROfile**, **BRO Directory**, and **Brofile Management** | Signed-in current server members with `brofiles.edit` / `brofiles.view`; the built-in Verified Member and higher roles receive both member surfaces. `brofiles.manage` protects staff search/pagination, hide/delete moderation, upload storage, and role-badge mappings. |
| `/remind help`, `/timezone`, `/time` | All server members. |
| ModAI commands and context menus | Administrators or roles listed in `MODAI_ALLOWED_ROLE_IDS` |
| Staff-note commands | Administrators or roles listed in `STAFF_NOTES_ALLOWED_ROLE_IDS` |
| `/staffnote delete` | Administrators only |
| `/staffnote edit` | Administrators or the original note author |
| VC stats commands | Administrators or roles listed in `VCSTATS_ALLOWED_ROLE_IDS` |
| `/vcrewards audit` | Administrators or roles listed in `VCREWARDS_ALLOWED_ROLE_IDS`, falling back to `VCSTATS_ALLOWED_ROLE_IDS` |
| Other VC reward commands | Administrators or roles listed in `VCSTATS_ALLOWED_ROLE_IDS` |
| `/vcstats reset` | Administrators only |
| `/vcrewards pulse` | Administrators only |
| Bank commands | Administrators or roles listed in `BANK_ALLOWED_ROLE_IDS` |
| Stats creation, banner replacement, and refresh commands | Administrators or roles listed in `STATS_ALLOWED_ROLE_IDS` |
| `/stats delete` and `/stats reset` | Administrators only |
| `/poll`, `/queue dashboard`, and member queue actions | All server members |
| Queue lock/unlock/move/remove/pull controls | Administrators or members with **Manage Channels** |
| `/leaderboards`, `/points`, `!points` | All server members |
| `/leaderboard create`, `/leaderboard edit` | Administrators or members with **Manage Server** |
| `/leaderboard add`, `/leaderboard remove` | Configured bot owners, administrators, moderators, or staff roles |
| `/leaderboard delete`, `/leaderboard role ...` | Users listed in `BOT_OWNER_USER_IDS` |
| `/leaderboard reset` | Bot owners, administrators, configured admin roles, or `LEADERBOARD_RESET_ROLE_IDS` |

For staff-restricted features, an empty role-ID environment variable makes the
feature effectively administrator-only. This does not apply to `/ask` or the
`/bot` or `/checklist` groups. Bot management and checklist management are
owner-only by default when their broader access settings are blank.

## Reminder commands

The canonical reminder family is `/remind`. Personal reminders, events,
occurrences, subscriptions, delivery attempts, and audit history live in
`data.db`. A 30-second worker claims due delivery records with database leases,
recovers interrupted claims after restarts, retries temporary Discord failures,
and suppresses stale deliveries outside the configured grace window.

- `/remind personal [destination] [who]` — Create a private one-time or
  recurring reminder. Members default to their own DMs. Server-channel delivery
  and targeting another member retain the existing staff permission check.
- `/remind event` — Configured staff create a public event card titled
  **🎉 EVENT REMINDER** (the event name appears as a subheader) with labeled
  **Remind Me** and **Open Channel** controls. Events support multiple advance
  timings, recurrence, subscriber timing customization, live subscriber counts,
  edits, and cancellation notices. The confirmation preview includes a timezone
  selector so the poster can interpret the **When** text in their own timezone;
  the choice is saved as their `/timezone` for future reminders.
- `/events` — Ephemeral browser of upcoming events for any member (gated by
  `REMINDER_SUBSCRIPTIONS_ALLOWED_ROLE_IDS`). Multi-select to subscribe to
  several events at once (already-subscribed events are flagged), plus a
  **Manage Event Subscriptions** button to change timing or unsubscribe. The
  header uses a built-in card, or a saved Message Studio asset when
  `EVENTS_HEADER_ASSET_ID` is configured (supports `{count}` and `{next_event}`).
- `/remind manage [status] [reminder_type] [recurrence]` — Manage reminders you
  created. Configured staff can manage matching reminders across the guild.
- `/remind subscriptions` — Change timing, restore event defaults, open the
  destination, or unsubscribe from active events.
- `/remind help` — Private member-facing command guidance.
- `/timezone [timezone]` — View or set the IANA timezone used to interpret
  natural-language dates. Final dates use Discord timestamps for each viewer.
- `/time <when>` and staff-only `!time <when>` — Produce Discord timestamp codes.

`/reminder add`, `/reminder manage`, and `/remind subscribe` are temporary
compatibility routes backed by the same canonical service. Set
`ENABLE_LEGACY_REMINDER_COMMANDS=false` after the transition period to disable
them. Existing reminder rows are migrated idempotently at startup and retained
untouched for rollback evidence. Full architecture, dashboard, migration,
manual-test, deployment, and troubleshooting instructions are in
[`docs/reminders.md`](docs/reminders.md).

## The Garden: Events

The authenticated `/events` page mirrors every current Discord Scheduled Event
and keeps each event linked to the canonical reminder service. It presents a
Bro Eden-styled next-gathering hero, type filters, month-grouped cards, an HTML
calendar with separate month and year selectors, native **Open in Discord**
links, and separate BroEdenBot DM controls. The page checks for synchronized
changes once per minute and reloads only when the event listing changed. Past
one-time events are excluded, while recurring events advance to their next
scheduled occurrence.
Quick Subscribe selects 15 minutes before plus start time; members can instead
choose 6 hours, 1 hour, 15 minutes, and/or start time.
Discord-created event cards show the host's current server nickname when one is
available, with the Discord display name retained as a fallback.

Map the server's existing Verified Discord role to **Verified Member**
under **Admin Dashboard → Access**. Map the Party Captain role to **Party Captain**. The
Garden continues to re-check live guild membership, pending membership
screening, and role IDs through Discord OAuth. Captains can publish one-time
Stage, Voice, or Text/Other events and edit/cancel only their own. Text/Other is
the member-facing label for Discord's external-location event type. Discord-created
recurring events remain visible and subscribable but read-only. The Garden writes
are queued in SQLite for the bot process; FastAPI never receives or uses the bot
token. Owners paste the thread ID of an existing private forum post as
**Event Artwork Storage Forum Post** under **Admin Dashboard → Features → Events**.
Event covers are normalized, posted there by the bot, and then displayed from
the Discord attachment link; the temporary database bytes are cleared when the
action finishes. Full setup,
permissions, migration, validation, and recovery guidance is
in [`docs/events.md`](docs/events.md).

## Member Verification in The Garden

Open **The Garden → Operations → Member Verification**. Owner and Administrator
can configure it by default. Delegate configuration with the
`verification.manage` capability if needed. Add `member_verification` to an
explicit `ENABLED_MODULES` list and restart the self-hosted bot to register
`/verify`. The feature starts off until enabled in The Garden.

1. Choose the staff roles that can run `/verify` and the verification ticket
   channels or categories. For Bro Eden, choose **Scouts - Staff** and
   **Rangers - Staff** if both teams should verify. Use **Settings → Discord** to
   refresh the server metadata if choices are missing.
2. Customize the ticket message and select the roles to grant and remove. The
   MEE6 setup grants **Verified** and removes **Unverified**, **Pending Verify**,
   and **NSFW Quiz Bonus**. The bot needs **Manage Roles** and a role above the
   selected member and the roles it changes. Staff must also be above the
   member and the roles changed unless they own the server.
3. Select **#arrivals** as the welcome channel and **Welcome Hug** as its ping
   role. The bot needs **View Channel**, **Send Messages**, and **Embed Links**
   there. Make **Welcome Hug** mentionable or grant the bot **Mention @everyone,
   @here, and All Roles** in **#arrivals**. The welcome allows notifications for
   only the selected member and welcome role, subject to recipients’ Discord
   notification settings. Keep `{user}` and `{welcome_role}` in the welcome text.
4. Set the **Getting Started** heading and embed color. Search for channels by
   name or category and arrange their descriptions in the order they should
   appear. Use **Emoji** in either message, the guide heading, or a guide
   description to insert Unicode or synced server emoji. Optionally upload a
   PNG, GIF, or JPEG up to 8 MiB as the **Embed thumbnail**. It appears in
   the top-right corner and is sent as a Discord attachment, so the bot also needs
   **Attach Files** in the welcome channel. Upload a replacement or select
   **Remove saved image** and save to remove it from future welcomes. Check the
   preview in The Garden, then enable and save when ready. The ticket template also accepts
   `{user}` and `{staff}`. Both templates support `{role}` for the first grant
   and `{roles}` for all grants.

The existing Bro Eden welcome uses this guide order.

| Channel | Description |
| --- | --- |
| **rules** | follow or get banned |
| **roles** | customize your profile! |
| **intros** | tell us about yourself `<a:b_lovetaps:1279586435619356805>` |
| **selfies** | don't be shy `<:a_yesh:1322165299369476139>` |
| **server-guides** | BRO EDEN 101! |
| **twilight-lounge** | general chat (sfw topics) |
| **midnight-bar** | general chat (nsfw topics) |
| **vc-guide** | explore our voice channels 🔊 |

Once the new workflow is confirmed, disable the MEE6 command so staff can find
the BroEdenBot version of `/verify` easily.

Staff run `/verify user:<member>` in that member’s own ticket. The bot checks the
member can see the ticket and belongs to it if it is a private Discord thread.
Third-party ticket ownership still needs staff confirmation. The bot checks
the welcome destination and role-ping permission, sends the ticket message,
updates roles, and posts the welcome and guide together. The command gives staff
an ephemeral status or a link to the welcome. If a step fails after the ticket
message, correct the reported issue and rerun in the original ticket. Recorded
steps are skipped and unfinished steps use the current settings. After a run
completes, staff can use `/verify` again for the same member, including when
their roles already match. Each new run posts a fresh ticket message and welcome
with the configured pings. The journal stores IDs and delivery progress.

## Automations in The Garden

Open **The Garden → Operations → Automations**. Choose what starts the rule
under **When**, add optional conditions under **If**, and set the ordered
actions under **Do**. The builder offers searchable choices and displays synced
Discord role and channel names. Use **Test rule** with sample data, save the
rule disabled, then enable it from the editor or rule list. Enabled rules pick
up saved changes on the bot within a few seconds. The list shows the last execution
time, and **History** shows retained revisions and up to 25 recent runs with
per-action outcomes. Archiving disables a rule and keeps its revisions.

- **Triggers** include messages, text commands, member joins and updates, reaction adds and
  removes, thread and forum post creation, voice transitions, and automation
  button clicks. A member-update trigger can filter for a role gain or loss.
- **Conditions** have a **Comparison** selector, such as **Message has an
  attachment** or **Message does not have an attachment**. Group checks with
  AND, OR, and single-child NOT. Target the
  actor, a related subject, or a specific Discord user ID. A reply's author takes
  precedence over the first mention for message subjects. The subject of a
  reaction or button click is the message author. Negative comparisons and NOT
  preserve unavailable data. Regex matches are bounded. Use a user, channel, or
  server cooldown to limit successful matches.
- **Actions** run in order. Send, reply, DM, edit, delete, or pin messages, assign
  or remove roles, issue timeouts, create threads or forum posts, add members to
  threads, tag or close forum posts, and reply privately to button clicks.
  Message templates support fields such as `{actor.mention}`,
  `{subject.name}`, and `{message.link}`. Discord mentions render silently.
  Cross-channel actions respect the trigger channel's visibility, and role and
  moderation actions require the bot's Discord permissions and role hierarchy.
- **Buttons** are defined on a message action with a stable button ID. Make a
  separate **Automation button clicked** rule for that ID. Use the posting rule
  ID filter to distinguish buttons with the same ID. The posting rule must
  stay enabled and keep the button in its configuration. Posted buttons survive
  bot restarts.
- **Gemini** can draft rules from a conversation when AI is configured. Only
  the submitted text and the previous generated draft are sent to Gemini.
  It can ask for missing details such as a channel ID. **Open draft in builder**
  loads an unsaved, disabled draft for inspection, validation and simulation.
  Draft requests share the staff AI cooldown and budget.

### Run a rule with a text command

Choose **Text command** under **When** and enter a name such as `?verify`.
Names start with `?` followed by a letter and can contain letters, numbers,
underscores, and hyphens. Matching is case-insensitive. The command accepts a
single Discord member mention. Leave **Require a mentioned member** on for
commands such as `?verify @member`, or turn it off to also accept the bare command.

**Who can run it** defaults to Discord administrators. To delegate a
verification command, choose **Members with selected roles** and select the
staff roles that can use it. Administrators also need one of those roles when
role-based access is selected. Choose **Everyone in the server** for commands
intended for general use. Use **Trigger filters** to limit the command to
specific channels.

For `?verify @member`, the **actor** is the person running the command and the
**subject** is the mentioned member. Add a **Send message** action with a blank
destination to post in the current channel. Add **Add role** and two
**Remove role** actions targeting **Subject**, then a second **Send message**
with an embed and an explicit destination. Test the command using a sample
invoker with the configured access and a sample member mention. Save the rule
and enable it when ready. Discord role hierarchy and destination visibility
checks apply to the actions.

Both processes use the existing `DATABASE_PATH` and scope rules to the configured
`GUILD_ID`. Add `automations` to an explicit `ENABLED_MODULES` list. An empty
module list loads all modules. The first start in a guild with no rules inserts a
disabled sample from `automations/rules.json`. Use the Discord Developer Portal
**Presence Intent** toggle together with `AUTOMATIONS_PRESENCE_INTENT=true`
only if you need presence conditions. Other rules use the bot's guild message,
message content, member, reaction, and voice intents.

The Owner and Administrator Garden roles start with `automations.view` and
`automations.manage`. Grant both only to people trusted to use the bot's server
permissions. View access alone permits reading rules and history and running
saved-rule simulations. The Garden checks current membership and mapped roles
for Discord sign-ins. In Discord, administrators of the configured guild can
use `/automation list`, `/automation toggle`, `/automation reload`, and
`/automation test`.

Tests evaluate sample input and current cooldown timestamps without consuming
them or calling Discord actions. Live runs record action outcomes without
storing incoming messages, retain run history for 30 days, and are capped at
30 starts per minute per rule. The bot ignores its own events and ignores other
bot actors unless explicitly allowed. An action request already in progress can
finish after a rule is disabled.

## The Garden: Event Drops

**Events → Event Drops** creates reusable collectible campaigns with explicit
individual channel selection, fixed/random intervals, themed embeds/buttons,
optional uploaded images, role eligibility, and optional drop/member limits.
Defaults award one point per member per drop, allow unlimited different
collectors, and expire after ten minutes. Claims, schedules, results, and buttons
survive restarts; missed automatic drops are skipped instead of replayed.

Members use `/drop` to see ongoing campaigns, time remaining, and the next drop
in their Discord timezone, plus `/event score` and `/event leaderboard` for scores.
Staff use `/drop-now campaign:`, `/drop-give campaign: user: points:` **or**
`drop:` for a variant reward, and `/drop-remove campaign: user: points:`.
Focus **campaign** to choose an active campaign by name without typing an ID.
Paused campaigns are also offered for manual staff actions. The same named
picker is available on `/eventdrop` commands and `/event score|leaderboard`;
older `campaign_id` option labels are now **campaign**. Resume lists paused
campaigns, and pause lists active/scheduled campaigns. Search by name to find
completed campaigns for scores or status. The bot syncs these command changes
with Discord on startup after deployment.
Give/remove accept an optional `reason`. Configure **Send drops in Discord**,
**Award drop points**, and **Remove drop points** separately through **Admin
Dashboard → Access**, then map the Garden role to a Discord role. Current Discord
roles are checked on every command; no dashboard login is required. Configured
bot owners/admin roles and Discord administrators retain full command access.
Selectors include active and paused campaigns; scheduled/ended campaigns cannot
receive staff operations. Awards ping only the recipient in the command channel,
and random variant rewards roll once. Awards respect campaign point caps, removals
cannot create negative balances, and retried requests never change points twice.
**Events → Event Drops → campaign → Staff operations** records the actor, recipient,
reward, reason, balance change, and manual-send delivery status, with a CSV export.
Scores include staff adjustments while original claims remain intact; the v5
upgrade adds a ledger without rewriting existing campaign data.

Configured bot admins can
use `/eventdrop status`, `/eventdrop drop`, `/eventdrop pause`, and
`/eventdrop resume`. Existing `/events` commands remain unchanged. Garden offers
campaign creation/editing, scheduled start/end, pause/resume, manual drops,
confirmation before ending, duplication, live status, per-drop claimers,
participants, and CSV results. All management/results routes require the existing
RBAC catalog's new `event_drops.manage` permission, grantable to an existing role.

Optional **Drop Variants** extend a campaign with relative selection weights,
individual rewards, freeform rarity labels, inherited appearance overrides,
and dedicated images. Configure a Default Variant plus special variants such
as weights 90/8/2 and rewards 1/5/10. The Garden previews normalized chances and
resolved appearance, offers **Rare Drop Now** to force a selected enabled variant, and adds
historical variant details, participant score breakdowns, and detailed CSVs.
Pause before changing variant configuration. Existing drops retain their
appearance and reward snapshots; all awards feed the same campaign leaderboard.
Existing campaigns remain standard until variants are explicitly enabled.

Campaigns and variants can use **Fixed amount** or **Random amount per drop**
(inclusive minimum/maximum). One amount is rolled and frozen for the entire drop;
every eligible claimer receives that amount. Variants also support **Empty / gotcha**
with zero points and a custom private claim reply. Empty interactions are recorded
once and included in claim history; they do not create a leaderboard entry by
themselves. Post message text can accompany the role ping, inherit from the
campaign, or be overridden per variant. Supported tokens are `{campaign}`,
`{variant}`, `{points}`, and `{currency}`; empty claim replies also support `{total}`.

The revised variant manager makes the campaign's ON/OFF mode and each variant's
effective state/chance explicit. Saving a variant does not automatically enable
campaign variant mode. It shows seven-day delivered counts and expected counts
at current weights. Optional **Dry-spell protection** prioritizes a special
variant after a configured number of other drops; 0 keeps independent weighted
selection. Protection changes realized frequencies and is recorded in history.
The editor groups reward/chance settings up front and collapses optional
appearance, text, image, and default/order settings. Version 4 preserves existing
static rewards and history, expands zero-point constraints with a transactional
copy of existing rows, and avoids repeated schema write locks on dashboard reads.


Optional **Drop notifications → Role to ping with each drop** in the campaign
editor mentions one selected role on automatic, manual, and rare drops. Existing
campaigns default to **No role ping**. Migration v3 only adds blank notification
fields; campaign settings, schedules, variants, images, history, and scores stay
intact. Pause an active campaign to edit this setting. The role must be mentionable
or the bot needs Mention Everyone permission in the drop channels. Only the
selected role is allowed to ping; notifications do not change claim eligibility.


The bot loads Event Drops with the `events` module and uses the shared
`DATABASE_PATH`. No new dependency or service changes are needed. Apply the
version 5 `scripts/migrate_event_drops.py` migration with `--database`
and `--backup-dir` while both old services are stopped during deployment; startup also initializes the same schema. Container startup validates/upgrades it with a backup before starting either process.
See [Event Drops configuration, reliability, and deployment](docs/event_drops.md)
for permission requirements, timing semantics, image limits, recovery behavior,
and the live smoke test.

## The Garden: My BROfile

The authenticated member view now includes **My BROfile** and the **BRO
Directory**. A member can customize a short headline, About section, interests,
skills and talents, favorite things, a proud moment, three card colors, a wide
banner, and a square spotlight image. The profile uses their verified Discord
username, display name, and avatar rather than asking them to create a second
identity. New profiles remain private drafts until the member explicitly
selects **Show my BROfile in the BRO Directory**; turning visibility off keeps
the draft and media but removes all other-member profile and image access.

Member banners and spotlight images accept still PNG, JPG, or WEBP files up to
8 MB. They are decoded, center-cropped, normalized to PNG under
`VISUAL_ASSET_DIR/brofiles`, and queued for durable storage in the private
Discord forum post/thread configured by `BROFILE_ASSET_STORAGE_THREAD_ID`.
They do not enter the staff Asset Library. Banner output is 1600 × 500;
spotlight output is 900 × 900. The shared `visual` worker stores, backfills,
reroutes, and refreshes those Discord attachments; removing media or deleting a
profile queues its stored Discord message for cleanup.

Owners, Administrators, and custom staff roles granted `brofiles.manage` use
the role-based **Dashboard → Brofile Management** space. It provides a
server-side searchable list of every saved profile, 15 profiles per page, a
staff visibility hold, permanent deletion behind a typed `DELETE`
confirmation, upload-storage readiness, and role badge configuration. A staff
visibility hold is separate from a member's publish preference, so the member
cannot re-publish until staff restore the profile.

Configure private member-image storage in that space using an existing Discord
forum post/thread ID—not its parent forum channel. New uploads pause until the
destination and `visual` module are ready. Changing the destination queues
existing profile images for safe rerouting.

Configure role recognition from **Brofile Management**:

1. Upload a transparent graphic to **Visual Content Studio → Asset Library**
   with asset type **Badge**.
2. Open **Dashboard → Brofile Management → BROfile badge mappings**.
3. Map the graphic to a role from the latest Discord metadata snapshot, add an
   accessible label, and choose a priority.

A member receives the highest-priority active badge for a mapped Discord role
they currently hold. Their role snapshot refreshes at Discord sign-in. Active
badge assets cannot be archived or permanently deleted until the mapping is
removed or replaced. The badge appears in the top-right of the BROfile card and
on directory tiles.

The schema is additive: `brofiles`, `brofile_media`, `brofile_badges`, and
`brofile_media_storage_jobs`, including moderation and Discord-receipt columns.
Dashboard and bot startup initialize it idempotently. For a controlled
deployment, back up and validate explicitly:

```bash
.venv/bin/python scripts/migrate_brofiles.py \
  --database /path/to/data.db \
  --asset-dir /path/to/visual-assets \
  --backup-dir /path/to/backups

.venv/bin/python scripts/migrate_brofiles.py \
  --database /path/to/data.db \
  --validate-only
```

The initial foundation is intentionally web-first. It does not add music,
artist, songbook, performance, queue, ranking, or new Discord command
semantics.

## DISBOARD bump rewards

Verified responses from the configured official DISBOARD bot award
`BUMP_POINTS_PER_SUCCESS` points, trigger the configured reward role, and
schedule a reminder automatically for two hours after the successful `/bump`.
Detection accepts Discord's current interaction metadata and the legacy
interaction shape, but only when the trusted DISBOARD response identifies the
`bump` command and contains a known success message. `BUMP_SUCCESS_ASSET_ID`
selects the Message Studio asset sent for the confirmation. Its message,
embed card, and first four configured buttons are used, and the bot reserves
the fifth slot for the one-use **Bump Leaderboard** button. The asset supports
`{user.feature}`, `{role.feature}`, `{member}`, `{points}`, and
`{reward_status}`. `!bumpscores` displays the branded Bump Legends board in
ten-row pages.

`BUMP_REMINDER_ASSET_ID` selects the complete asset sent two hours later.
`{user.feature}` identifies the member whose bump triggered the reminder and
`{role.feature}` mentions the configured `BUMP_PING_ROLE_ID`; the compatibility
aliases `{member}` and `{role}` are also supported. Template buttons are used
as configured. The previous automatic **Subscribe to Bump Reminders** button
is no longer added. The built-in reminder message/embed remains the fallback
when no asset is selected or the selected record is unavailable.

Each newer successful bump replaces older pending reminders in the same
channel. Reminders more than 15 minutes overdue expire without posting, so
an outage or database recovery cannot replay a backlog of role pings.
The bot records the send boundary before contacting Discord; interrupted or
ambiguous deliveries become `uncertain` and are not automatically resent.
Reminder records are retained with their final status and reason for review.

The weekly publisher posts the leaderboard to `BUMP_LEADERBOARD_CHANNEL_ID`.
Detection requires Guild Messages and Message Content intents. Reward-role
handoff requires **Manage Roles** with Bro Eden above the configured role.
Installation never renames or deletes pre-existing custom leaderboards that
happen to use historical RiffBot bump-board names.

## Daily message streaks

Qualifying member-accessible messages maintain current and longest daily
streaks in `data.db`. Channels gated behind an ordinary verified/member role
count; private channels accessible only through staff/admin roles do not. Bots,
webhooks, commands, short messages, duplicate messages, private staff channels,
and configured excluded channels or categories do not count. Deleted source
messages are removed and affected streaks are recomputed.

- `!streak` — Shows the caller's current/longest streak and any unread milestone.
- `/streak leaderboard [streak_type]` — Shows current or longest streaks in
  ten-row graphical pages.

Milestones begin at 7, 14, 30, 45, 60, and 100 days and continue at the
configured rolling thresholds. `STREAK_MILESTONE_CHANNEL_ID` can announce each
new milestone with the selected `STREAK_MILESTONE_ASSET_ID` Embed/Message
Editor asset. It supports `{user.feature}`, `{member}`, and `{days}`. Leave the channel blank to keep
milestone details private to the member's streak view.
`STREAK_LEADERBOARD_CHANNEL_ID` receives the persistent weekly tracker;
`STREAK_TIMEZONE` controls day boundaries.

The bot writes a per-guild heartbeat while streak tracking is online. When a
heartbeat gap exceeds `STREAK_RESTORE_GAP_MINUTES`, the next startup queues an
automatic Discord-history scan from the last heartbeat through the restart.
Recovered messages are evaluated with the same public-channel, word-count,
duplicate, bot, webhook, and command rules as live messages, using each
message's original timestamp for the streak date. Requests are durable, capped
by `STREAK_RESTORE_MAX_DAYS` and `STREAK_RESTORE_MAX_MESSAGES`, and return to
the pending queue if the bot stops during processing.

The dashboard has a top-level **Streaks** page with current/longest data,
heartbeat and restore status, an audited add/remove-day correction form, and a
**Restore Streaks** button. The button queues a selected date range even while
the bot is offline; the bot processes it after it returns. Manual changes edit
the qualifying-day source history and recalculate both current and longest
streaks instead of directly overwriting cached totals. Owner/admin write access
and CSRF validation are required; viewer accounts are read-only. A manual
remove remains an exclusion so a later broad history restore cannot silently
re-add that deliberately removed day; a subsequent manual add supersedes it.

## Internal checklist commands

Persistent staff checklists live in `data.db`; posted Discord messages are
synchronized copies rather than the source of truth. All management responses
and controls are private. Posted checklist embeds are visible in their channels.

- `/checklist create <name> [description] [post_channel]` — Create a checklist,
  optionally post it immediately, and open its management panel.
- `/checklist view [checklist]` — Open an active or archived checklist panel, or
  choose an active checklist when no input is supplied.
- `/checklist list [status]` — List active, archived, or deleted checklists with
  progress and post counts. `status` defaults to `active`.
- `/checklist post <checklist> <channel> [update_existing]` — Post a synchronized
  copy; optionally update an existing active copy in that channel.
- `/checklist delete [checklist]` — Confirm a soft deletion and attempt to remove
  all active Discord copies.
- `/checklist rename <checklist> <new_name> [description]` — Rename the
  checklist and optionally replace its description.
- `/checklist archive <checklist> [delete_posts]` — Archive it, retaining and
  updating posts by default.
- `/checklist restore <checklist>` — Restore an archived checklist.
- `/checklist refresh <checklist>` — Refresh every active posted copy and
  reattach persistent controls if Discord retained stale buttons.
- `/checklist export <checklist>` — Privately export all checklist items as CSV.

The panel supports adding, toggling, and soft-deleting items, renaming, posting,
archiving/restoring, and refreshing. Posted checklists include the same
persistent controls; each click is permission-checked and management prompts
remain ephemeral. See
[docs/checklists.md](docs/checklists.md) for storage, synchronization, deletion,
permission, and Discord-limit details. Posting a checklist requires the bot to
have **View Channel**, **Send Messages** (or **Send Messages in Threads**), and
**Embed Links** in the target channel; updating an existing copy also requires
**Read Message History**.

## Bot management and analytics commands

- `/bot help` — Private command guide and terminal-import reminders.
- `/bot status` — Private bot, database, configuration, import-folder,
  systemd, VCXP-role, AI framework, and Git health report.
- `/bot logs [lines]` — Private, redacted recent `broedenbot` systemd logs.
- `/bot restart` — Confirmation-gated systemd restart.
- `/bot deploy` — Confirmation-gated detached deployment.
- `/ai test` — Private owner/admin AI framework smoke test using the default
  routed Gemini model.
- `/ai status` — Private AI framework configuration and budget-spend summary.
- `/ai kb import`, `/ai kb status`, `/ai kb search`, `/ai kb delete` —
  Owner/admin AI Knowledge Base management.
- `/stats activity trends [period] [source] [channel]` — Compares a fixed
  period with the immediately preceding period.
- `/stats activity categories [period] [source] [limit] [channel]` — Groups
  activity using `data/channel_categories.json`.
- `/stats activity heatmap [period] [source] [timezone] [channel]` — Summarizes
  activity by local day, hour, and broad time block.
- `/ask <question>` — Answers from public guidance with private follow-up
  buttons.
- `/staffai help`, `/staffai status`, `/staffai ask`, `/staffai search`,
  `/staffai summarize` — Private imported and live staff-channel context tools.
- `/context help`, `/context status`, `/context search`, `/context summarize`,
  `/context timeline`, `/context channel` — Private full-server message
  archive, search, and timeline tools with optional `post_to` channel delivery.
  Authorized staff can run `/context user` to post a community
  contribution report.
- `/rulecard draft` — AI-drafted rule reminder preview for staff review.
- `/vcrewards audit` — Runs a private, read-only VCXP safety audit.

### `/bot` management group

All `/bot` responses are ephemeral. By default, only Discord user IDs listed
in `BOT_OWNER_USER_IDS` can use these commands. Server administrators are not
automatically trusted; set `BOT_OWNER_ALLOW_ADMINS=true` only if that broader
access is intentional.

```dotenv
BOT_OWNER_USER_IDS=YOUR_DISCORD_USER_ID
BOT_OWNER_ALLOW_ADMINS=false
```

- `/bot help` lists the available management commands.
- `/bot status` reports runtime, systemd, Git, loaded cogs, SQLite files,
  historical import metadata, active/archive import-folder counts,
  configured-or-missing environment status, and VCXP role safety. This includes
  configured/missing status for `ACTIVITY_EXCLUDED_ROLE_IDS` and
  `VC_EXCLUDED_ROLE_IDS` without displaying raw values. It never displays
  environment values or secrets. Startup cog failures are listed by filename
  and exception type without exposing stack traces.
- `/bot logs [lines]` reads 50 recent service lines by default and accepts up
  to 200. Obvious credentials and traceback details are removed. Longer output
  is attached as a private text file.
- `/bot restart` requires a requester-only confirmation and launches a
  detached systemd restart.
- `/bot deploy` requires a requester-only confirmation and launches
  `./deploy.sh` as a detached systemd job from the systemd checkout.

Restart and deployment confirmations expire after 60 seconds. The optional systemd service
account must have narrowly scoped passwordless permission for the documented
`systemd-run` commands.

Prepare and dry-run historical imports from the terminal using the [import workflow](docs/historical-imports.md).

The default full-CSV workflow syncs `imports/message_context/` and runs
`scripts/import_full_csv_exports.py`. Every CSV feeds private `/context`;
activity is backfilled only for channel IDs without completed JSON activity
imports.

## Member server-help command

### `/ask <question>`

Lets members ask general questions about Bro Eden rules, channels, levels,
events, verification, NSFW access, server features, and support.

- `question` — Required server-related question, up to 1,000 characters.
- The command is available to regular server members and does not require a
  staff role.
- Successful responses are ephemeral by default and visible only to the member
  who used `/ask`.
- The private response is a compact green embed with the submitted question and
  answer in one description. It does not append raw retrieval source names to
  the member-facing answer:

  ```text
  **Question:**
  [submitted question]
  **Answer:**
  [answer]
  ```

- Extra blank lines in Gemini's answer are collapsed to keep the embed compact.
- The member's question is Markdown-escaped before display, and generated
  mentions are not allowed to notify users or roles.
- Cooldown, configuration, channel-restriction, out-of-scope, and staff-only
  redirects are also shown ephemerally.
- Successful answers include `Open Ticket`, `This Helped`, and `Still Confused`
  buttons. Only the member who ran `/ask` can use them. `This Helped` and
  `Still Confused` acknowledge the member privately and then disable the
  feedback buttons on that response. The selection is stored locally for
  dashboard review; it does not publish feedback, alert staff, or retrain
  Gemini.

`/ask` uses Gemini with only `public` sources in the AI Knowledge Base
(`ai_kb_sources` and `ai_kb_chunks`). Import public rules, guides, FAQs, role
guides, or channel guides through `/ai kb import`, the dashboard AI Knowledge
Base editor, or live Discord knowledge sources configured with
`/knowledge sources`.

It does not read `staff_notes.py`, staff-note records, ModAI prompts, moderation
logs, private incident records, imported Discord history, message history,
member activity stats, or other private data. Successful member-facing answers
create a local `ask_feedback` row with the member ID, question, answer, matched
public KB chunks, model metadata, and later `helped`/`confused` button choice.
This review data is used to improve the public Knowledge Base manually.

The prompt requires Gemini to stay grounded in the retrieved public KB chunks,
avoid inventing policies or permissions, and keep replies concise. When no
public KB source matches, `/ask` says it could not find an answer and directs
the member to submit a ticket in <#1300632962127368283>. If public knowledge
does match but Gemini returns an empty response, `/ask` falls back to a concise
excerpt from the matched public knowledge sources instead of showing a blank AI
failure.

Questions involving personal disputes, accusations, harassment, reports,
appeals, staff complaints, moderation actions, rule-enforcement decisions,
private information, attempts to bypass rules, or crisis/legal/medical matters
are not sent to Gemini. The member is privately directed to the support-ticket
channel instead. Clearly unrelated questions are also redirected rather than
answered.

The command uses `AI_MEMBER_COOLDOWN_SECONDS`. If Gemini returns a blocked
response, the private embed says it cannot answer safely. If Gemini fails, the
private embed directs the member to the support-ticket channel. Missing
`GEMINI_API_KEY` configuration is reported ephemerally.

### `/knowledge sources`

Configures Discord text channels, whole forum channels, or individual forum
posts/threads as live knowledge sources. These commands are private and require
**Manage Server** or administrator permission. The bot must have **View
Channel** and **Read Message History** in configured source channels or
threads. Live updates also require Message Content Intent to be enabled in the
Discord Developer Portal and requested by the bot.

- `/knowledge sources add <channel> <source_type> <visibility> <sync_mode>` —
  Add or update a source channel or specific forum post/thread. `source_type`
  can be `public`, `rules`, `survival_guide`, `channel_index`, `bot_commands`,
  `vc_guide`, `events`, or `staff`. `visibility` is `public` or `staff_only`.
  `sync_mode` is `live` for continuous indexing or `manual` for explicit
  backfills only.
- `/knowledge sources list` — Show configured channels, type, visibility,
  sync mode, indexed-entry count, and latest sync/index time.
- `/knowledge sources remove <channel>` — Remove a source and its indexed
  entries from the live knowledge tables and mirrored AI KB chunks.
- `/knowledge sources sync [channel] [limit]` — Backfill existing messages from
  one source or all enabled sources. `limit` defaults to 200 and can scan up to
  1,000 messages per source.

Configured sources are stored in `knowledge_sources`; indexed messages are
stored in `knowledge_entries` and mirrored into `ai_kb_sources` /
`ai_kb_chunks` as `live-discord:<guild_id>:<message_id>` sources. Text messages
store message content. Embeds are converted to readable Markdown using title,
description, and fields. Whole-forum sources index thread/post titles and
thread messages across the forum; specific forum-post sources index only that
selected thread. Useful non-image attachment names and URLs are kept; empty
image-only messages and duplicate normalized content are ignored.

Public `/ask` only reads entries with `visibility=public`.
Staff-only live sources use `visibility=staff_only` and are available only to
private staff surfaces such as `/staffai` and ModAI knowledge search. Staff-only
entries are never returned to member-facing `/ask`.

The Gemini request uses `ASK_MODEL` when configured, otherwise `MODAI_MODEL`,
and then the built-in default. The fallback follows the same order using
`ASK_FALLBACK_MODEL` and `MODAI_FALLBACK_MODEL`. A Gemini 503 response retries
the primary model once before trying the fallback model. Provider failures are
logged using only sanitized metadata such as stage, model, error type, code,
and status.

## AI framework foundation

The shared AI framework lives in `utils/ai_config.py`, `utils/ai_costs.py`,
`utils/ai_service.py`, and `utils/ai_kb.py`.

- Model tiers are `fast`, `default`, and `advanced`. `advanced` falls back to
  `default` unless `AI_ENABLE_ADVANCED_MODEL=true`.
- Gemini 2.5 Flash remains the default model. Gemini 3.1 Flash-Lite is the
  fast tier, including `/context user` history-evidence extraction. Its text
  budget estimates use $0.25 per million input tokens and $1.50 per million
  output tokens, including thinking tokens, using [Google's published
  rates](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.1-flash-lite).
- Requests are checked against daily and monthly budget limits before calling
  Gemini. The preflight check estimates worst-case cost from prompt size and
  configured output limit, including response-schema input. Concurrent requests
  reserve their estimates so they cannot spend the same remaining allowance.
  Budget-blocked attempts record zero tokens/cost; historical blocked estimates
  are excluded from bot budget decisions without deleting their audit records.
  Actual provider usage includes thinking tokens, including empty/truncated
  responses that were still generated. Truncated responses are failures.
- Usage is logged to `ai_usage_logs` with metadata, token counts, estimated
  cost, success/failure, and budget-block state.
- `/ask` feedback is stored in `ask_feedback` so dashboard admins can review
  confusing answers and improve public KB sources.
- Editable AI KB source text is stored in `ai_kb_sources`; searchable chunks
  are stored in `ai_kb_chunks`.
- Live Discord knowledge sources are stored in `knowledge_sources` and
  `knowledge_entries`, then mirrored into the same AI KB chunk tables for
  retrieval.
- General AI prompts and responses are not stored. They are not logged unless
  `AI_LOG_PROMPTS=true` or `AI_LOG_RESPONSES=true`.
- Reusable cooldown helpers are available for future member and staff AI
  commands.

`/ai test` sends a tiny private framework request through the default tier and
reports model, token usage, estimated cost, and daily/monthly spend. `/ai
status` reports configuration and budget totals without showing secrets.

The contribution report uses `AI_MODEL_FAST` to classify evidence and
computes the rubric locally. On the self-hosted server, the verified fast
model setting is `AI_MODEL_FAST=gemini-3.1-flash-lite` in
`~/broedenbot/service.env`. Run `bebotrestart` from Mac Terminal to reload
runtime configuration, or `bebotdeploy` to install a new code release. The
default tier used by `/ai test` is an independent route.

`/ai kb import` accepts pasted text or a `.txt`, `.md`, or `.markdown`
attachment, chunks it, and replaces any existing source with the same name.
`/ai kb search` returns short excerpts only. `/ai kb delete` removes a source
and its chunks.

Phase 1 `/ask` uses only `public` AI KB chunks, sends the top matching context
through the shared AI router, and refuses to invent an answer when no public KB
match exists. Staff-only KB chunks (`staff` or `staff_only`) are available only
to staff tools such as context summaries and rulecard drafting.

The framework accepts task types such as `ask_server_guide`,
`staff_context_user`, `public_context_user`, `staff_context_channel`,
`staff_context_topic`, `rulecard_draft`, `ticket_summary`,
`moderation_classification`, `weekly_recap`, and `onboarding_helper`.

## Private staff-context commands

`/staffai` is a separate staff-only context system backed by
`staff_context.db`. It combines historical CSV rows (`imported_csv`) with
allowlisted post-deployment messages (`live_discord`). Live tracking defaults
to disabled. It does not use or modify the historical activity importer or
activity-statistics tables. Full setup, Message Content Intent, import,
privacy, and operational instructions are in
[docs/staff-context.md](docs/staff-context.md).

Configured parent channels also include their Discord threads. Live and
imported text passes through shared obvious-credential redaction before it is
stored or sent to Gemini.

- `/staffai help` — Private command and Message Content Intent guidance.
- `/staffai status` — Private tracking, intent, database, source-count, latest
  message, and FTS status.
- `/staffai ask <question>` — Locally retrieves relevant imported staff
  and live messages, sends only capped relevant excerpts to Gemini, and
  returns a private answer with channel/date/source references.
- `/staffai search <query> [source] [channel_name] [after] [before]` —
  Deterministic local keyword search with date, author, channel, source, and
  short excerpts.
- `/staffai summarize [channel_name] [after] [before] [topic] [source]` —
  Summarizes a scoped channel, ISO date range, topic, source, or combination.
  At least one channel/date/topic scope is required.

All responses are ephemeral. Access requires a role in
`STAFF_AI_ALLOWED_ROLE_IDS` or a user ID in `BOT_OWNER_USER_IDS`;
administrator permission alone does not grant access. Public `/ask` never
opens or searches `staff_context.db`.

## Full-server message context commands

`/context` is a separate, disabled-by-default staff moderation archive backed
by `message_context.db`. When enabled, an empty channel include list tracks all
visible guild text, thread, and forum-post messages except explicitly excluded
channels. A populated include list restricts capture to those channels and
their threads. It never writes to or reads from the count-only activity stats
tables, and public `/ask` never uses it.

Obvious token, API-key, password, secret, and bearer-authorization patterns are
redacted before new live or CSV content is stored. The same redaction runs
again when older rows are displayed or supplied to Gemini. Search output
Markdown is escaped, and only Discord message URLs become jump links.

- `/context help` — Private command and capture-boundary guidance.
- `/context status` — Tracking mode, intent observation, database/source/date
  coverage, FTS, retention, edit tracking, and delete tracking.
- `/context search <query> [channel] [user] [after] [before] [source] [limit] [post_to]`
  — Deterministic local search with brief excerpts and jump links.
- `/context summarize <after> [before] [channel] [topic] [style]
  [include_links] [post_to]` — Chunked Gemini summary of a bounded scope.
- `/context timeline <after> [before] [channel] [topic] [granularity] [post_to]` —
  Chronological staff narrative.
- `/context user <user> [timeframe] [channel] [include_bots] [max_messages] [post_to]`
  — Posts the member’s observed strengths and community contribution rubric
  to `post_to` or the invoking channel. The two embeds include a locally
  rendered score matrix, with a text fallback when attachments are unavailable.
  The command samples up to 2,500 messages across 90 days by default, with
  an adjustable limit of 5,000. Eligible sources are current community channels
  readable by the member through @everyone or an ordinary role. Staff channels,
  private threads, inaccessible sources, and archive exclusions are skipped.
  `channel` filters source history and `post_to` controls delivery.
  The compatibility option `include_bots` has no effect on scoring.

- `/context channel <channel> <timeframe> [topic] [include_bots] [max_messages] [post_to]`
  — Channel recap. Timeframes include `1h`, `6h`, `12h`, `24h`, `3d`, `7d`,
  `14d`, and `30d`.

[Illustrative matrix preview](docs/screenshots/community-contribution-matrix-preview.png)
(example data, not an evaluation of a real member).

The five categories measure connection, inclusion, support, initiative, and
constructive conduct. Gemini returns category labels and target-message IDs.
The bot checks those IDs and calculates 70 plus bonuses for examples across
distinct exchanges, dates, and weeks. A score needs at least five interpretable
sessions. Coverage reports successful AI batches, sampling, and confidence.
Shared model, authentication, and budget failures return a private error.
Successful batches can be reused for 20 minutes.

The channel report uses fixed rubric descriptions and aggregate counts.
Archived text, source links, command usage, and AI-generated allegations are
outside the public report. Staff can use the archive search and summary commands
to review conduct in context. Destination permissions and the invoker’s
current archive access are checked before posting. See the [message context
guide](docs/message-context.md) for sources, scoring, and delivery details.

Access requires `MESSAGE_CONTEXT_ALLOWED_ROLE_IDS` or `BOT_OWNER_USER_IDS`.
Search, summarize, timeline, channel, and user commands accept optional
`post_to:<text channel>`. This posts the completed response in that channel and
sends the invoker a private confirmation with a message link. `channel` still
filters the source history; `post_to` selects where the result appears. For
example: `/context channel channel:#general timeframe:24h post_to:#staff`.
Choose a staff channel when sharing archive excerpts or staff summaries;
everyone who can view the destination can read the posted response. Posting
requires current archive access, View Channel and Send Messages for the
invoker, and View Channel, Send Messages, and Embed Links for the bot in the
same server. Membership and channel permissions are checked before retrieval
and again immediately before posting. Validation, empty results, and failures
remain private, and posted responses do not ping members or roles.

Without `post_to`, `/context user` keeps posting its safe public evaluation to
the invoking channel; other `/context` replies remain ephemeral. Help and
status always remain private. Restarting the bot synchronizes the new command
options with Discord. Full privacy, Message Content Intent, retention,
configuration, import, and test instructions are in
[docs/message-context.md](docs/message-context.md).

## ModAI commands

All ModAI responses are private unless an authorized staff member deliberately
uses the **Send Rule Reminder** button. ModAI provides guidance only. It does
not warn, timeout, kick, ban, delete messages, or otherwise moderate members
automatically.

Private ModAI knowledge comes from the same configured public and staff-only
live Discord knowledge sources. Staff-only sources are not loaded by public
`/ask`.

### `/modai check <text>`

Privately reviews pasted text for possible moderation concerns using Gemini and
the configured Bro Eden knowledge sources.

- `text` — The text staff want reviewed. This is treated as untrusted content
  and is not stored by this command.

The response can include possible concern categories, relevant rules, context
considerations, suggested staff action, a draft response, handling route, and
whether more context is needed.

### `/modai rulesearch <query>`

Performs a local keyword search of configured public and staff-only knowledge
sources. This does not call Gemini.

- `query` — A word or short topic to find, such as `unsolicited DMs`,
  `self-promo`, or `politics`.

### `/modai rulehelp <situation>`

Privately evaluates a described situation against configured Bro Eden knowledge.

- `situation` — A description of the moderation question or behavior staff
  want help evaluating.

The result focuses on possible rule areas, severity, proportionate next steps,
response wording, and whether the matter belongs in public, private, ticket, or
no-action handling.

### `/modai incident <situation> [user] [action_taken] [notes]`

Builds a concise private incident-guidance report.

- `situation` — Required description of what happened.
- `user` — Optional Discord member involved in the incident.
- `action_taken` — Optional description of anything staff have already done.
  This is context for Gemini and does not cause the bot to take that action.
- `notes` — Optional additional staff context.

The output includes an incident summary, relevant rule areas, suggested
severity, discipline-tier guidance when supported, recommended next step,
internal-note draft, member-facing DM draft, and missing-context assessment.
The submitted situation is not stored in the database.

### `/modai ticketdraft <situation> [reporter] [reported_user] [channel_context]`

Drafts a private response for a support ticket or member report.

- `situation` — Required description of the report.
- `reporter` — Optional member who submitted the report.
- `reported_user` — Optional member whose behavior is being reported.
- `channel_context` — Optional explanation of where the issue happened or what
  surrounded it.

The output includes a proposed reporter reply, follow-up questions, an internal
staff-note draft, relevant rule areas, next steps, and a recommended handling
route. The submitted situation is not stored.

### `/modai rulecard <topic> [tone] [users]`

Generates a reusable rule reminder and previews it ephemerally.

- `topic` — Required rule topic, such as `unsolicited DMs`, `self-promo`, or
  `keeping politics civil`.
- `tone` — Optional style:
  - `friendly` — Warm and community-focused. This is the default.
  - `firm` — More direct.
  - `short` — Prioritizes brevity.
  - `detailed` — Adds more explanation.
- `users` — Optional one or more pasted Discord user mentions. Only valid user
  mentions are retained; role mentions and `@everyone` are not allowed.

The preview includes a **Send Rule Reminder** button. Clicking it posts the
reminder embed in the channel where the command was run. If `users` was
provided, those users are mentioned in the public message outside the embed so
they receive a notification.

Only the staff member who generated the card or an administrator can click the
send button. The public reminder always starts with `RULE REMINDER!` and ends
with a link to the rules channel.

### `/rulecard draft <topic_or_issue> [mentioned_user] [tone] [channel] [source_message_link]`

Creates an AI-assisted rule reminder draft using public and staff AI KB chunks.
The preview is ephemeral and includes the public card, private staff note,
matched sources, target channel, and mention behavior. It never posts
automatically.

The preview buttons are `Post without mention`, `Post with mention(s)`, and
`Discard`. The **Draft Rule Reminder** message context menu starts the same
flow from a selected Discord message and defaults the selected message author
as the optional mention target. The selected message is private AI context only
and is not quoted publicly in the posted card.

### `/modai patterncheck <user>`

Reviews existing structured staff records for possible recurring patterns.

- `user` — The member whose stored records should be reviewed.

This command reads only active entries in `staff_notes` and metadata in
`modai_reviews`. It does not scan the member's Discord message history. If
there is insufficient structured history, it says so rather than inventing a
pattern.

## ModAI message context menus

Open a message's context menu in Discord and choose **Apps** to find these
actions.

### `Analyze for Mod Review`

Privately analyzes the selected message with up to five previous messages from
the same channel for context. Nearby bot messages are skipped unless the
selected message itself was posted by a bot.

The prompt includes the selected message's author, channel, timestamp, jump
link, and content. The bot stores limited review metadata for pattern checking,
but it does not store the selected message content.

### `Draft Staff Response`

Privately creates several possible staff replies for the selected message:

- Public-channel response
- Private-DM response
- Softer version
- Firmer version
- Relevant rule area
- Missing-context assessment

It uses the same nearby-message context as the review action. It does not post
the draft publicly or store the selected message content.

## Staff-note commands

Staff notes are manually written private records. They are intended as
lightweight staff memory, not automated surveillance.

### `/staffnote add <user> <note>`

Adds a staff note.

- `user` — Member the note is about.
- `note` — Staff-written note, up to 2,000 characters.

The response includes the new note ID, which is used by the edit and delete
commands.

### `/staffnote view <user>`

Shows the newest active notes for a member, including each note's ID, date,
author, text, and edited date when applicable.

- `user` — Member whose notes should be displayed.

Up to 50 active notes are returned in multiple private embeds.

### `/staffnote edit <note_id> <note>`

Replaces the text of an active note.

- `note_id` — Numeric ID shown by the add, view, or summary command.
- `note` — Complete replacement text, up to 2,000 characters.

Only an administrator or the original note author can edit a note.

### `/staffnote delete <note_id>`

Soft-deletes a note. The database row remains present but no longer appears in
normal views or pattern checks.

- `note_id` — Numeric ID of the active note to remove.

Only administrators can use this command.

### `/staffnote summary <user>`

Shows a concise, non-AI summary of a member's active notes.

- `user` — Member whose notes should be summarized.

The summary includes the note count, date range, and five newest notes.

## Voice-channel stats commands

The VC stats module tracks non-bot members while BroEdenBot is online. Joining,
leaving, and switching voice channels creates live session records in
`data.db`. Older sessions can be reconstructed separately from a
DiscordChatExporter JSON export of the VC log channel; see
[docs/vc-log-imports.md](docs/vc-log-imports.md).

All `/vcstats` and `/vcrewards` responses are ephemeral. The module records all
completed sessions but separately calculates reward-eligible time for future
use. It does not call MEE6, run MEE6 commands, or grant MEE6 XP directly.

A session can earn reward-eligible time when the member was not in the
server's configured AFK channel and was not alone for the entire session.
Self-muted, self-deafened, server-muted, and server-deafened intervals are
subtracted before the five-minute minimum is checked. A best-effort heartbeat
updates active sessions once per minute. Time while the bot is offline is not
counted.

Historical imports are included by default in tracked-time totals. They are not
reward eligible and cannot generate VC XP pulses because old logs cannot prove
AFK, alone, mute, or deafen state.

The `user`, `leaderboard`, `channel`, and `export` commands support:

- `source:all` — Live plus imported sessions. This is the default.
- `source:live` — Sessions tracked by BroEdenBot while online.
- `source:imported` — Sessions reconstructed from the historical VC log.

### `/vcstats user <user> [days] [source]`

Shows a member's total tracked time, reward-eligible time, session count, top
voice channel, and average session length.

- `user` — Member whose VC activity should be displayed.
- `days` — Optional lookback period from 1 to 3,650 days. Defaults to 30.
- `source` — Optional `all`, `live`, or `imported` filter. Defaults to `all`.

### `/vcstats leaderboard [days] [limit] [eligible_only] [include_left_members] [source]`

Shows a wide member leaderboard graphic with avatars, medal ranks, duration
bars, and tracked-time or reward-eligible-time totals.

Ranks members by tracked or reward-eligible VC time.

- `days` — Optional lookback period. Defaults to 30.
- `limit` — Optional number of members from 1 to 25. Defaults to 10.
- `eligible_only` — When true, ranks by reward-eligible time instead of all
  tracked time. Defaults to false.
- `include_left_members` — Defaults to false, so only members currently cached
  in the server are ranked. Set true to include historical users who left.
- `source` — Optional `all`, `live`, or `imported` filter. Defaults to `all`.
  Name-only historical users require `include_left_members:true`.

### `/vcstats current`

Shows members currently tracked in voice channels, including their channel,
current session duration, and available mute/deafen status.

### `/vcstats channel [channel] [days] [source]`

Shows activity for one voice channel or the ten most-used voice channels.

- `channel` — Optional voice channel. Leave blank to show the top channels.
- `days` — Optional lookback period. Defaults to 30.
- `source` — Optional `all`, `live`, or `imported` filter. Defaults to `all`.

### `/vcstats export [days] [user] [channel] [include_left_members] [source]`

Exports completed VC sessions to an ephemeral CSV attachment.

- `days` — Optional lookback period. Defaults to 30.
- `user` — Optional member filter.
- `channel` — Optional voice-channel filter.
- `include_left_members` — Defaults to false. When true, sessions for users who
  left remain in the CSV and `is_current_member` identifies them.
- `source` — Optional `all`, `live`, or `imported` filter. Defaults to `all`.

The CSV includes member and channel identifiers, timestamps, tracked and
counted durations, eligibility, best-effort mute/deafen/alone flags, source,
historical confidence, estimation status, and source filename.

### `/vcstats reset <confirm>`

Clears completed and active VC sessions for the current server when `confirm`
is true. This is administrator-only and does not clear future reward snapshot
tables, imported historical sessions, or VC XP pulse/accounting tables.

### `/vcstats settings`

Shows the current reward-preparation rules, including minimum eligible session
length, AFK and alone-session exclusions, and the muted/deafened XP exclusion.

## VC XP role-pulse commands

The optional VC XP bridge turns active, eligible VC time into Discord role
pulses. A separately configured MEE6 automation watches for that role being
added, awards MEE6 XP, and removes the role afterward. BroEdenBot never
connects to MEE6, grants MEE6 XP directly, or manages VC level roles.

Automatic pulses are disabled by default. When enabled and configured, the bot
checks every five minutes, adds the configured trigger role only after a member
has accumulated `VC_XP_PULSE_MINUTES` eligible VC minutes, and then leaves that
role alone for MEE6 to process. Eligible minutes carry across separate VC
sessions after the VCXP reward-start cutoff. BroEdenBot skips members who are
self-muted, server-muted, self-deafened, server-deafened, bots, or carrying the
server bot role `1282775339566895239`. A member does not receive another pulse
until another full interval of eligible VC time has passed, and the bot skips
the add if the member already has the trigger role.

Discord role adds can fail temporarily when the host loses DNS or network
connectivity. BroEdenBot retries transient connection failures twice within the
same pulse check before recording `add_failed`; an unsuccessful pulse remains
unpaid and is eligible again on the next five-minute check. The Overview page
and `/vcrewards audit` show successful and failed role-add totals for the last
24 hours so staff can distinguish eligibility skips from Discord connectivity
problems. The dashboard labels this condition `Degraded`: automatic pulses are
still enabled, but recent Discord role-add requests failed. Owners and admins
can use **Clear failed XP pulses** to delete only the `add_failed` audit rows
after reviewing them. Clearing failures does not change eligible time, paid
pulse accounting, successful role-add history, or Discord roles.

VC XP has a reward-start cutoff so old tracked history does not create
back-pay pulses. On first startup, if `VCXP_REWARD_START_AT` is not already
set, BroEdenBot stores the current UTC timestamp and only completed sessions
after that timestamp can earn VC XP. Set `VCXP_REWARD_START_AT` manually only
when staff intentionally want a different cutoff.

### `/vcrewards settings`

Shows whether automatic pulses are enabled, the configured trigger role,
reward-start cutoff, eligible minutes per pulse, current configuration status,
and how many VCXP-only excluded roles are configured.

### `/vcrewards audit [include_left_members]`

Runs a read-only safety audit of the role-pulse bridge. It reports whether
VCXP is enabled, whether the trigger role exists and is manageable, pulse
interval, members currently holding the trigger role, and recent pulse
statuses/errors, plus successful and failed role-add totals for the last 24
hours. It never grants or removes roles, calls MEE6, starts a payout, or changes
VCXP accounting.

### `/vcrewards preview [days] [include_left_members]`

Shows eligible VC time in the selected lookback period and cumulative pulse
accounting for up to 25 members.

- `days` — Optional lookback period for displayed eligible time. Defaults to 7.
- `include_left_members` — Defaults to false. Set true to include historical
  users who are no longer in the server.

The earned, paid, and unpaid columns are legacy audit fields from the older
accounting model. Automatic role pulses now use active eligible VC time instead
of this backlog.

### `/vcrewards pulse <user> [pulses]`

Administrator-only test command that runs one or more real trigger-role pulses.
Automatic VC XP must be enabled and the trigger role must be configured.

- `user` — Member who should receive the trigger role.
- `pulses` — Optional number of sequential pulses from 1 to 10. Defaults to 1.

Each pulse attempts to add the configured trigger role and records the attempt
in the pulse log. BroEdenBot does not remove the role after a manual pulse.

### `/vcrewards export [days] [include_left_members]`

Exports eligible time and legacy pulse-accounting columns to an ephemeral CSV
attachment. The export defaults to current members only and includes an
`is_current_member` column.

## Configuring the VC XP trigger role

1. In Discord, create a role such as `VCxp`.
2. Keep the role free of permissions unless your server specifically needs
   them.
3. Place BroEdenBot's highest role above `VCxp` in the server role list.
4. Ensure BroEdenBot has the **Manage Roles** permission.
5. Enable Developer Mode in Discord, right-click `VCxp`, and choose
   **Copy Role ID**.
6. Put that ID in `VCXP_TRIGGER_ROLE_ID`.
7. Leave `VCXP_ENABLED=false` until staff have verified the settings and test
   workflow.

MEE6 automation is configured separately. A typical automation watches for a
member receiving `VCxp`, awards a small amount of XP, and removes `VCxp`.
Configure MEE6 to trigger on the role being added.

### Testing the VC XP bridge

Start with automatic role changes disabled:

```env
VCXP_ENABLED=false
VCXP_TRIGGER_ROLE_ID=
VCXP_REWARD_START_AT=
VC_XP_PULSE_MINUTES=30
```

Restart the bot and run `/vcrewards settings` and `/vcrewards preview`. These
read-only commands should work, while `/vcrewards pulse` should refuse to add a
role.

After creating the `VCxp` role and copying its ID, set:

```env
VCXP_TRIGGER_ROLE_ID=YOUR_COPIED_ROLE_ID
VCXP_ENABLED=true
```

Restart the bot, then run `/vcrewards pulse user:@me pulses:1`. Verify that
`VCxp` appears on the member. MEE6 should award XP and remove `VCxp`; BroEdenBot
will not remove it.

Before leaving automation on, run `/vcrewards audit` and check the local web
dashboard Overview page. The VC XP bridge shows the pulse interval, recent role adds and readiness. Open
**System & Config Diagnostics** for the trigger role, reward cutoff, exclusions,
backlog, and failed role adds. A degraded status means recent role adds failed.
The Discord audit remains the source of truth for live role hierarchy and
Manage Roles checks.

Overview links each guild count to its workspace. Pending verifications counts
started runs awaiting the welcome message. Recent activity requires audit log
access. In **Reminders**, search by title or status and open **More filters**
for guild, type, creator, channel, recurrence and dates. The totals summarize
the selected guild across all statuses.

## Stats commands

Tracked stats pages update when relevant membership changes occur. Role
rosters and reports can contain an **Export Members to CSV** button; authorized
stats users receive that export privately.

All generated stats and leaderboard PNGs share the centralized Bro Eden visual
system: dark dashboard-derived tokens, consistent type and spacing, bounded
text truncation, avatar fallbacks, explicit empty states, and per-file size
validation. Leaderboards use mobile-readable portrait pages with 10 rows;
role rosters use 12 rows. Longer results create additional PNGs instead of
shrinking every row. See [Stats Visual System](docs/stats-visual-system.md) for
profiles, components, diagnostics, tests, and the sample generator.

### `/stats role <role> [channel] [image]`

Creates a tracked graphical roster of everyone who currently has a role.

- `role` — Role whose members should appear.
- `channel` — Optional destination text channel. Defaults to the current
  channel.
- `image` — Optional image attachment used as the roster banner. It must be an
  image and no larger than 8 MB.

After running the command, a modal asks for:

- `Header` — Optional title, up to 100 characters. Defaults to
  `<role name> Members`.
- `Body` — Optional supporting text, up to 500 characters.

### `/stats banner <tracker> <image>`

Replaces the saved banner bytes for an existing tracked role roster and
refreshes the same Discord post in place. The image must be 8 MB or smaller;
the tracker field autocompletes active role rosters in the current server.

### `/stats refresh`

Immediately refreshes every tracked stats page in the server, including role
rosters, role audits, and channel-posted `/stats activity` reports. It has no
inputs. The same tracked pages also refresh automatically once daily at
12:00 UTC.

### `/stats rolecompare <role_1> <role_2> [title] [body] [channel]`

Creates a tracked visual comparison between two roles.

- `role_1` — First role to compare.
- `role_2` — Second role to compare.
- `title` — Optional report title, up to 100 characters. Defaults to
  `<role 1> vs <role 2>`.
- `body` — Optional explanation, up to 500 characters.
- `channel` — Optional destination text channel. Defaults to the current
  channel.

### `/stats missingrole <has_role> <missing_role> [title] [body] [channel]`

Creates a tracked audit of members who have one role but do not have another.

- `has_role` — Role members must currently possess.
- `missing_role` — Role those members must not possess.
- `title` — Optional report title, up to 100 characters. Defaults to
  `Missing <missing role>`.
- `body` — Optional explanation, up to 500 characters.
- `channel` — Optional destination text channel. Defaults to the current
  channel.

### `/stats delete`

Opens a private selection menu listing tracked stats pages. An administrator
can choose one page or choose the option to delete all pages. Deletion removes
the tracked database entry and attempts to delete the associated Discord
message.

### `/stats reset`

Deletes every tracked stats page in the server without presenting the
selection menu. This is an administrator-only bulk operation.

## Stats activity commands

Activity reports use the same permissions as other stats creation and refresh
commands. Visual reports have an optional `channel` parameter:

- Leave `channel` blank to receive the report ephemerally.
- Select a text channel to post the report there for other staff to see. The
  command runner receives an ephemeral confirmation.

Channel-posted activity reports are saved as tracked pages. `/stats refresh`
rebuilds and edits them alongside role rosters, role comparisons, and missing
role reports. The bot also refreshes every tracked stats page automatically
once daily at 12:00 UTC.

Activity reports posted before this tracking upgrade remain ordinary snapshots.
Recreate each old report once with its `channel` option to make it refreshable.

CSV exports remain ephemeral by default because they contain member-level
activity metadata. Staff can explicitly select a `channel` to post an export
there when appropriate; CSV messages are not tracked dashboards.

Text activity is tracked from the time this feature is deployed. The bot stores
hourly counts and basic member/channel metadata only. It does **not** store
message content, deleted-message content, or private DMs. Bot messages are
ignored.

Join and leave events are also tracked going forward, so reports covering
periods before deployment may be incomplete.

Activity reports support these preset `period` choices:

- `7 days`
- `30 days`
- `90 days`
- `365 days`
- `all time`

`all time` removes the date cutoff and includes every available row matching
the selected `source` (`all`, `live`, or `imported`). The older custom `days`
input remains supported. If both `period` and `days` are supplied, `period`
takes priority.

### `/stats activity overview [period] [days] [source] [channel]`

Shows a community overview containing:

- Total tracked messages
- Unique active members
- Joins and leaves
- Top text channel
- Busiest and quietest UTC dates
- Tracked VC time and top VC channel, when available
- A deterministic volume/concentration summary

If neither `period` nor `days` is supplied, the report defaults to 7 days. The
overview displays the actual available data range. All-time reports are labeled
`Period: All time`.

### `/stats activity channels [period] [days] [limit] [source] [channel]`

Shows the top text channels by tracked message count, including unique posters
and percentage of tracked messages. This report renders as a wide ranked PNG
with medal colors, activity bars, and compact metric cards.

- If neither `period` nor `days` is supplied, the report defaults to 7 days.
- `limit` defaults to 10 and supports up to 25.

### `/stats activity trends [period] [source] [channel]`

Compares `7 days`, `30 days`, `90 days`, or `365 days` with the immediately
preceding period of equal length.

- `period` defaults to 30 days; all-time trends are intentionally unsupported.
- `source` defaults to `all` and can be `live` or `imported`.
- Shows message/member percentage changes, growing and declining channels, and
  the current period's busiest and quietest tracked dates.
- If the previous window has no matching rows, current statistics are still
  shown and the comparison is labeled limited.

### `/stats activity categories [period] [source] [limit] [channel]`

Groups activity using `data/channel_categories.json`.

- `period` defaults to 30 days and supports all time.
- `source` defaults to `all`; `limit` defaults to 10 and supports up to 25.
- Unconfigured channels are grouped as `Uncategorized`.
- Channels with `include_in_activity: false` are excluded.
- Each category shows messages, unique members, percentage, and top channel.

### `/stats activity heatmap [period] [source] [timezone] [channel]`

Summarizes hourly activity by local day, hour, top day/hour combinations, and
Overnight/Morning/Afternoon/Evening blocks.

- `period` defaults to 30 days and supports all time.
- `source` defaults to `all`.
- `timezone` accepts an IANA timezone and defaults to `America/Chicago`.
  Invalid names safely fall back to `America/Chicago`.

### `/stats activity quiet [period] [days] [limit] [source] [channel]`

Shows visible text channels with low tracked activity and their last tracked
activity time. This is intended for neutral channel-planning decisions and
does not assess or shame individual members. It renders as a quietest-first
graphic with message totals and last-activity context.

- If neither `period` nor `days` is supplied, the report defaults to 14 days.
- `limit` defaults to 10 and supports up to 25.

### `/stats activity members [period] [days] [limit] [source] [include_left_members] [channel]`

Shows members with the highest tracked message counts. Text and VC activity are
not combined into a synthetic score. It renders as a wide member leaderboard
with avatars, display names, usernames, medal ranks, and message-count bars.

- If neither `period` nor `days` is supplied, the report defaults to 7 days.
- `limit` defaults to 10 and supports up to 25.
- `include_left_members` defaults to false. Current guild members are detected
  from Discord's member cache and their current display names are preferred.
  Set it true to include historical users who left the server.

### `/stats activity vc [period] [days] [limit] [include_left_members] [channel]`

Reads completed sessions from the `vc_sessions` table managed by
`cogs/vc_stats.py`. It shows total tracked time, completed sessions, top voice
channels, and top voice participants in a split-screen PNG leaderboard.

If the VC tracking table is unavailable, the command reports:
`VC activity tracking is not available yet.`

The VC report also supports the preset periods, including all available tracked
VC history with `period:all time`.
Its top-member ranking defaults to current members only; set
`include_left_members:true` to include historical users who left. Aggregate VC
time and channel totals exclude configured VC-excluded users.

### `/stats activity export [period] [days] [include_vc] [source] [include_left_members] [channel]`

Exports a private CSV with a `section` column. Sections can include:

- Overview metrics
- Hourly message metadata
- Channel summaries
- Member summaries
- Joins
- Leaves
- VC sessions, when requested and available

If neither `period` nor `days` is supplied, the export defaults to 7 days.
`include_vc` defaults to true. All-time exports use `all_time` in the filename.
Large exports may exceed Discord's upload limit; if that happens, choose a
shorter period.

User-level export rows default to current members only. Set
`include_left_members:true` to include historical users; user rows include an
`is_current_member` column. Aggregate overview and channel totals exclude
configured activity-excluded users.

### `/stats activity importinfo [limit] [channel]`

Shows recent historical import batches. If posted to a channel, the report is
tracked and updates through `/stats refresh` and the daily automatic refresh.

### Activity database tables

The activity feature creates these tables in `data.db`:

- `stats_message_activity`
- `stats_member_joins`
- `stats_member_leaves`
- `stats_activity_settings`
- `tracked_activity_reports`

`stats_message_activity` uses one row per guild, text channel, member, and UTC
hour, incrementing `message_count` as messages arrive.

### Bot/stat exclusion role

Set these values to exclude bot accounts from message activity and VC stats by
their shared Discord role:

```dotenv
ACTIVITY_EXCLUDED_ROLE_IDS=1282775339566895239
VC_EXCLUDED_ROLE_IDS=1282775339566895239
VCXP_EXCLUDED_ROLE_IDS=
VCXP_EXCLUDED_VOICE_CHANNEL_IDS=
EXCLUDED_VOICE_CHANNEL_IDS=
VC_EXCLUDED_USER_IDS=983091180885643326,716390085896962058
```

Live message activity ignores bot-authored messages, `ACTIVITY_EXCLUDED_USER_IDS`,
and members with any `ACTIVITY_EXCLUDED_ROLE_IDS`. Live VC tracking ignores bots,
`VC_EXCLUDED_USER_IDS`, and members with any `VC_EXCLUDED_ROLE_IDS`; excluded
members do not receive VC rewards or automatic VC XP pulses. Use
`VCXP_EXCLUDED_ROLE_IDS` when a role should be visible in VC stats but should
not earn VC XP pulses. Use `VCXP_EXCLUDED_VOICE_CHANNEL_IDS` when a voice
channel should remain visible in VC stats but should not count toward VC XP
pulses. The Voice dashboard also ignores `VC_EXCLUDED_USER_IDS`,
`EXCLUDED_VOICE_CHANNEL_IDS`, and rows marked with `ignored_at`.

Historical exports usually do not contain role membership. Generate a current
role-member cache before importing or cleaning historical data:

```bash
python scripts/export_excluded_role_members.py --guild-id 1278253523619807233 --role-ids 1282775339566895239 --output data/excluded_bot_role_members.json
```

Use that cache with imports and cleanup:

```bash
python scripts/import_discord_history.py --folder imports/discord_history --guild-id 1278253523619807233 --excluded-user-cache data/excluded_bot_role_members.json
python scripts/import_full_csv_exports.py --folder imports/message_context --guild-id 1278253523619807233 --excluded-user-cache data/excluded_bot_role_members.json
python scripts/import_vc_logs.py --folder imports/vc_logs --guild-id 1278253523619807233 --excluded-user-cache data/excluded_bot_role_members.json
python scripts/cleanup_activity_bots.py --dry-run --excluded-user-cache data/excluded_bot_role_members.json
python scripts/cleanup_vc_bots.py --dry-run --excluded-user-cache data/excluded_bot_role_members.json
```

Real cleanup requires `--yes`; add `--vacuum` after backing up `data.db`.
Cleanup can also resolve members live with `--guild-id` plus configured or
passed role IDs when `DISCORD_TOKEN` is available. It removes rows from stats
tables only and never touches `message_context.db`.

For dashboard-specific VC cleanup, use the non-deleting marker script:

```bash
python scripts/cleanup_voice_sessions.py --dry-run
python scripts/cleanup_voice_sessions.py --apply
```

The script adds `ignored_at` / `ignored_reason` columns when applying and marks
matched rows ignored instead of deleting them. It reports duplicate rows,
invalid/impossible rows, excluded voice channels, excluded bot/user IDs, total
hours affected, and top affected channels/users. Long sessions over the audit
threshold are reported by default; pass `--include-long-sessions` only when you
intentionally want to mark those sessions ignored.

### Historical Discord activity imports

Export Discord channels with DiscordChatExporter CLI as JSON, then save the
exports locally in `imports/discord_history/`. Exported JSON and CSV files may
contain private server history and can be very large, so they must not be
committed to Git. Previously tracked exports should be removed from Git's index
with `git rm --cached` while keeping the local files ignored.

Historical imports may be run repeatedly as more channel exports are added.
The workflow remains supported for ongoing incremental channel exports.

Run a dry run first:

```bash
source .venv/bin/activate
python scripts/import_discord_history.py --folder imports/discord_history --guild-id SERVER_ID --dry-run
```

Then run the real import:

```bash
python scripts/import_discord_history.py --folder imports/discord_history --guild-id SERVER_ID
```

Re-running the importer is safe because previously imported message IDs are
deduplicated. The importer stores activity metadata only, never message
content. JSON exports are streamed one message at a time, activity buckets and
dedupe records are committed every 5,000 messages, and progress is printed
every 10,000 messages. If a later batch fails, the audit record accurately
reports the batches that were already committed. CSV exports remain supported,
including channel metadata supplied on individual rows. SQLite uses WAL mode,
a 60-second busy timeout, and bounded retries for temporary lock contention.
Stop `broedenbot` during especially large imports if lock warnings persist.

Archiving remains opt-in with `--archive-completed`; failed or incomplete files
stay available for repair or re-export.

For full-server CSV coverage, place every channel CSV in
`imports/message_context/`, then run:

```bash
python scripts/import_full_csv_exports.py --folder imports/message_context --guild-id SERVER_ID --dry-run
python scripts/import_full_csv_exports.py --folder imports/message_context --guild-id SERVER_ID --archive-completed --archive-duplicates
```

All CSV content goes to separate staff-only `message_context.db`. Counts-only
activity uses source `csv_backfill` and is added only for channel IDs not
already covered by completed JSON imports. Public `/ask` never uses the private
archive.

Historical imports: see
[docs/historical-imports.md](docs/historical-imports.md) for the complete
DiscordChatExporter workflow, export transfer, archive handling, aliases,
and troubleshooting.

Historical VC-log imports use a separate JSON workflow documented in
[docs/vc-log-imports.md](docs/vc-log-imports.md).

## Bank commands

Bank commands use the separate `brobank.db` SQLite database.

### `/bank add <user> <amount> <note>`

Records a public contribution and refreshes the configured public bank summary.

- `user` — Member credited with the contribution.
- `amount` — Positive contribution amount.
- `note` — Short, public-safe description of the contribution.
  Maximum 300 characters.

### `/bank expense <amount> <note>`

Records an expense and refreshes the configured public bank summary.

- `amount` — Positive amount spent.
- `note` — Description of what the funds supported.
  Maximum 300 characters.

### `/bank balance`

Privately shows total contributions, total expenses, and the available balance.

### `/bank leaderboard`

Publicly shows the top ten contributors based on public contribution records.

### `/bank refresh`

Creates or updates the public bank summary in the current text channel and
saves that channel/message as the configured summary location.

### `/bank setchannel`

Sets the current text channel as the public bank channel and publishes a fresh
summary there.

### `/bank clear <confirm>`

Administrator-only. Deletes all bank transactions and refreshes the configured
public summary to show the empty ledger when `confirm` is true. This is
destructive and cannot be undone through the bot.

## Leaderboard commands

Viewing leaderboards and point summaries is public. Create/edit uses **Manage
Server**; score changes use configured staff access; deletion and live
milestone-role rules are owner-only. Destructive reset/delete actions require a
private confirmation.

### `/leaderboard create <name> [image]`

Creates a named leaderboard and opens a modal for its description and accent.
An optional image attachment becomes its persisted graphical banner. Existing
leaderboards are preserved.

- `name` — Name used to identify the leaderboard, up to 50 characters.

### `/leaderboard edit <leaderboard> [image]`

Updates the description, `auto` or hex accent, and optional replacement banner.
Omitting `image` preserves the existing banner.

### `/leaderboard delete <name>`

Owner-only. Confirms before deleting a leaderboard, its point records, and its
milestone rules, then attempts to remove roles managed by those rules.

- `name` — Existing leaderboard name. Discord provides autocomplete.

### `/leaderboard add <leaderboard> <user> <points>`

Adds points to a user's existing total on a leaderboard, or creates the user's
point record when none exists.

- `leaderboard` — Existing leaderboard name, with autocomplete.
- `user` — Non-bot Discord user receiving points.
- `points` — Numeric point amount supplied as text. Negative values are treated
  as positive and values are rounded to two decimal places.

### `/leaderboard remove <leaderboard> <user> <points>`

Subtracts points from a user without allowing the total to fall below zero.

- `leaderboard` — Existing leaderboard name, with autocomplete.
- `user` — Non-bot Discord user losing points.
- `points` — Numeric point amount supplied as text. Negative values are treated
  as positive and values are rounded to two decimal places.

### `/leaderboard reset <leaderboard>`

Confirms before clearing every score while preserving the leaderboard itself,
then reconciles milestone roles.

### `/leaderboard role add|remove|list|sync`

Owner-only controls for roles awarded at point thresholds. Bro Eden needs
**Manage Roles**, its role must be above each reward role, and a managed role
can belong to only one leaderboard milestone rule.

### `/points [user]` and `!points`

Shows up to 20 leaderboard totals and ranks for the selected member or caller,
plus current/longest streak information when available.

### `/leaderboards <name>`

Displays a leaderboard as a portrait paginated graphic, ten members per page. The
graphic uses the same dark visual system as stats leaderboards, including the
uploaded banner, automatic or configured accent, avatars, medal ranks, progress
rails, point pills, and a live timestamp.
Empty leaderboards display a friendly empty state. If an avatar cannot be
downloaded, the leaderboard still renders with a placeholder.

- `name` — Existing leaderboard name, with autocomplete.

## Poll command

### `/poll <question> <options> <time>`

Creates an interactive poll in the current channel.

- `question` — Poll title/question.
- `options` — Two to 25 unique comma-separated choices, each up to 80
  characters. Example: `Friday, Saturday, Sunday`.
- `time` — Poll duration. Supported units include seconds, minutes, hours,
  days, weeks, months, and years, up to one year. Examples: `30m`, `1h`, or
  `2d`.

Members vote using compact lettered buttons and may change their vote before
the poll closes. Running the command privately confirms creation; the poll
itself is public. When time expires, the original message becomes a visual
results board instead of being deleted and reposted. Poll posting and result
updates use no allowed mentions; if the bot cannot post, the private response
points operators back to channel permissions.

## Queue slash commands

Queue state is separate for each channel.

### `/queue dashboard`

Posts a public queue dashboard in the current voice or stage channel's text
chat. The dashboard includes buttons to join, leave, delay one position, and
pull the next member.

Joining requires the member to be connected to that same voice or stage
channel.

### `/queue lock`

Locks the current channel's queue so new members cannot join. Requires
**Manage Channels**.

### `/queue unlock`

Unlocks the current channel's queue. Requires **Manage Channels**.

### `/queue move <user> <position>`

Moves an existing queue member to a numbered position.

- `user` — User already in the current channel's queue.
- `position` — Desired one-based position. Values beyond the queue length are
  safely clamped to the final position.

### `/queue remove <user>`

Removes a user from the current channel's queue.

- `user` — User to remove.
- Requires **Manage Channels**.

## Legacy queue commands

These message commands use the bot prefix `!`.

| Command | Function |
| --- | --- |
| `!q` | Posts or refreshes the current channel's queue dashboard. |
| `!qj` | Joins the queue. The caller must be in the matching queue voice channel, and the queue must be unlocked. |
| `!ql` | Leaves the current channel's queue. |
| `!qd` | Moves the caller one place later in the queue. |
| `!qn` | Pulls the first member from the queue and announces who is next. Requires **Manage Channels**. |

## Environment variables

Create a `.env` file in the project root. Do not commit it.

Secrets and boot-only values remain environment-backed. Allowlisted safe runtime
settings are seeded from `.env` into `data.db` only when a database value does
not already exist. After seeding, the database value takes priority and can be
updated from the authenticated local dashboard without rewriting `.env`.

| Variable | Purpose |
| --- | --- |
| `DISCORD_TOKEN` | Discord bot token. Required. |
| `ENABLED_MODULES` | Optional comma/space-separated module gate. Keep existing values and add `automations,bumps,events,member_verification,reminders,streaks,stats,visual`; blank loads every cog. `events` requires `reminders`; `visual` enables Discord-backed Asset Library storage. |
| `BOT_OWNER_USER_IDS` | Comma-separated Discord user IDs allowed to use `/bot` commands. |
| `BOT_OWNER_ALLOW_ADMINS` | Allows server administrators to use `/bot` when `true`. Defaults to `false`. |
| `CHECKLIST_ALLOWED_ROLE_IDS` | Comma-separated Discord role IDs allowed to use `/checklist`; bot owners are also allowed. Blank makes checklist management owner-only. |
| `REMINDER_ALLOWED_ROLE_IDS` | Legacy fallback roles for staff reminder actions. Existing configured staff/admin roles are also recognized. |
| `REMINDER_PERSONAL_ALLOWED_ROLE_IDS` | Roles allowed to use `/remind personal`. Blank allows all server members. |
| `REMINDER_EVENT_ALLOWED_ROLE_IDS` | Roles allowed to use `/remind event`. Blank uses the legacy reminder/staff role rules. |
| `REMINDER_MANAGE_ALLOWED_ROLE_IDS` | Roles allowed to open `/remind manage` for their own reminders. Blank allows all server members. |
| `REMINDER_MANAGE_ALL_ROLE_IDS` | Roles allowed to manage every reminder in the guild. Blank uses the legacy reminder/staff role rules. |
| `REMINDER_SUBSCRIPTIONS_ALLOWED_ROLE_IDS` | Roles allowed to subscribe to events and use `/remind subscriptions`. Blank allows all server members. |
| `REMINDER_TIMEZONE` | Server fallback IANA timezone for reminder date/time input. Defaults to `America/Chicago`; members can override it with `/timezone`. |
| `ENABLE_LEGACY_REMINDER_COMMANDS` | Keeps `/reminder add`, `/reminder manage`, and `/remind subscribe` transition routes available. Defaults to `true`. |
| `REMINDER_DELIVERY_GRACE_MINUTES` | Maximum age of a missed delivery that may be caught up after downtime. Defaults to `120`; valid runtime range is 1–1440 minutes. |
| `REMINDER_EVENT_AUTO_SUBSCRIBE_CREATOR` | Automatically subscribes an event creator to the event defaults. Defaults to `true`. |
| `EVENTS_HEADER_ASSET_ID` | Saved Message Studio asset used as the `/events` header. Blank uses the built-in Upcoming Events card. Supports `{count}` and `{next_event}` placeholders. |
| `EVENTS_ARTWORK_STORAGE_CHANNEL_ID` | Thread ID of an existing private Discord forum post used for artwork uploaded through the Events dashboard. Configure it from **Features → Events**. The compatibility key name is retained; the bot posts inside that thread, retains the Discord attachment link, and clears pending image bytes. |
| `DISBOARD_BOT_USER_ID` | Official DISBOARD bot user ID trusted for verified success responses. |
| `BUMP_REWARD_ROLE_ID` | Role granted after a verified bump for the external XP/reward handoff. |
| `BUMP_SUCCESS_ASSET_ID` | Optional Message Studio asset sent after a verified bump. Supports `{user.feature}`, `{role.feature}`, `{member}`, `{points}`, and `{reward_status}`. |
| `BUMP_PING_ROLE_ID` | Role mentioned through `{role.feature}` in automatic two-hour bump reminders. |
| `BUMP_REMINDER_ASSET_ID` | Optional complete Message Studio asset for the two-hour reminder. Its configured content, embed, and buttons are sent without an automatic subscription button. |
| `BUMP_LEADERBOARD_CHANNEL_ID` | Channel receiving the seven-day Bump Legends post. |
| `BUMP_POINTS_PER_SUCCESS` | Bump points awarded per verified success. Defaults to `1000`. |
| `STREAK_TIMEZONE` | IANA timezone used for daily streak boundaries. Defaults to `America/Chicago`. |
| `STREAK_MIN_WORDS` | Minimum word count for a qualifying streak message. Defaults to `4`. |
| `STREAK_DUPLICATE_LOOKBACK_DAYS` | Exact-message duplicate lookback window. Defaults to `30`. |
| `STREAK_EXCLUDED_CHANNEL_IDS` | Additional channels excluded from streak qualification. |
| `STREAK_EXCLUDED_CATEGORY_IDS` | Categories whose channels are excluded from streak qualification. |
| `STREAK_MILESTONE_CHANNEL_ID` | Optional channel for automatic milestone announcements. Leave blank for private-only milestone details. |
| `STREAK_MILESTONE_ASSET_ID` | Optional Message Studio asset for milestone announcements. Supports `{user.feature}`, `{member}`, and `{days}`. |
| `STREAK_LEADERBOARD_CHANNEL_ID` | Channel receiving the persistent weekly streak tracker. |
| `STREAK_RESTORE_ENABLED` | Enables automatic history recovery after a heartbeat gap. Defaults to `true`. |
| `STREAK_RESTORE_GAP_MINUTES` | Missing-heartbeat duration that queues automatic recovery. Defaults to `10`. |
| `STREAK_RESTORE_MAX_DAYS` | Maximum date span accepted by one automatic or dashboard restore. Defaults to `14`. |
| `STREAK_RESTORE_MAX_MESSAGES` | Maximum Discord messages scanned by one restore request. Defaults to `50000`. |
| `LEADERBOARD_RESET_ROLE_IDS` | Additional roles allowed to reset custom leaderboard points. |
| `AUDIT_LOG_THREAD_ID` | Optional existing thread for selected mention-safe leaderboard audit events. |
| `GEMINI_API_KEY` | Gemini API key used by `/ask`, `/staffai`, `/context`, and ModAI. |
| `AI_ENABLED` | Enables shared AI framework calls when `true`. Missing `GEMINI_API_KEY` still disables framework calls. Defaults to `true`. |
| `AI_MODEL_FAST` | Fast/cheap framework model tier, including `/context user` history extraction. Defaults to `gemini-3.1-flash-lite`. Explicit runtime values override this default. |
| `AI_MODEL_DEFAULT` | Default framework model tier. Defaults to `gemini-2.5-flash`. |
| `AI_MODEL_ADVANCED` | Advanced framework model tier. Defaults to `gemini-3-flash-preview`. |
| `AI_ENABLE_ADVANCED_MODEL` | Allows the advanced tier when `true`; otherwise advanced requests fall back to default. Defaults to `false`. |
| `AI_DAILY_BUDGET_USD` | Daily estimated AI framework budget. Defaults to `0.35`. |
| `AI_MONTHLY_BUDGET_USD` | Monthly estimated AI framework budget. Defaults to `10.00`. |
| `AI_MAX_INPUT_TOKENS` | Maximum estimated framework input tokens. Defaults to `12000`. |
| `AI_MAX_OUTPUT_TOKENS` | Ceiling on framework output tokens per call (billed on actual usage, not the cap). Defaults to `6144`; must exceed `AI_STRUCTURED_THINKING_BUDGET` plus the answer size. |
| `AI_STRUCTURED_THINKING_BUDGET` | Thinking-token cap for reasoning-heavy calls like `/context` summaries. Billed as output tokens, so this is the main cost lever. `0` disables thinking for supported models. Higher values allow more reasoning at higher cost. Defaults to `512`. |
| `AI_DEFAULT_TEMPERATURE` | Default framework generation temperature. Defaults to `0.4`. |
| `AI_MEMBER_COOLDOWN_SECONDS` | Reusable member-facing AI cooldown helper value. Defaults to `20`. |
| `AI_STAFF_COOLDOWN_SECONDS` | Reusable staff/admin AI cooldown helper value. Defaults to `5`. |
| `AI_LOG_PROMPTS` | Logs full framework prompts only when explicitly `true`. Defaults to `false`. |
| `AI_LOG_RESPONSES` | Logs full framework responses only when explicitly `true`. Defaults to `false`. |
| `AI_DASHBOARD_VISIBLE` | Shows the dashboard AI page/tab when `true`. Defaults to `true`. |
| `ASK_MODEL` | Optional primary Gemini model for `/ask`; falls back to `MODAI_MODEL`. |
| `ASK_FALLBACK_MODEL` | Optional fallback Gemini model for `/ask`; falls back to `MODAI_FALLBACK_MODEL`. |
| `ASK_ALLOWED_CHANNEL_IDS` | Optional comma- or space-separated channel IDs where `/ask` may be used. Blank allows all channels. |
| `ASK_COOLDOWN_SECONDS` | Optional per-user `/ask` cooldown in seconds. Defaults to `30`. |
| `MODAI_MODEL` | Primary Gemini model. |
| `MODAI_FALLBACK_MODEL` | Model tried after retryable primary-model failures. |
| `MODAI_ALLOWED_ROLE_IDS` | Comma-separated Discord role IDs allowed to use ModAI. |
| `STAFF_AI_ALLOWED_ROLE_IDS` | Comma-separated Discord role IDs allowed to use private `/staffai` commands. Bot owners are also allowed. |
| `STAFF_AI_MODEL` | Optional primary Gemini model for `/staffai`; falls back to `MODAI_MODEL`. |
| `STAFF_AI_FALLBACK_MODEL` | Optional fallback Gemini model for `/staffai`; falls back to `MODAI_FALLBACK_MODEL`. |
| `STAFF_CONTEXT_ENABLED` | Enables allowlisted live staff-message capture when `true`. Defaults to `false`. |
| `STAFF_CONTEXT_CHANNEL_IDS` | Comma- or space-separated staff channel IDs allowed for live capture. |
| `STAFF_CONTEXT_DB_PATH` | Optional staff-context database path. Defaults to `staff_context.db`. |
| `STAFF_CONTEXT_TRACK_DELETES` | Marks stored live messages deleted when Discord reports deletion. Defaults to `true`. |
| `MESSAGE_CONTEXT_ENABLED` | Enables full-server live message-content capture when `true`. Defaults to `false`. |
| `MESSAGE_CONTEXT_CHANNEL_IDS` | Optional included channel/parent IDs. Blank tracks all visible guild channels except exclusions. |
| `MESSAGE_CONTEXT_EXCLUDED_CHANNEL_IDS` | Channel/parent IDs that must never be captured. |
| `MESSAGE_CONTEXT_ALLOWED_ROLE_IDS` | Staff role IDs allowed to use `/context`. Bot owners are also allowed. |
| `MESSAGE_CONTEXT_DB_PATH` | Optional archive path. Defaults to `message_context.db`. |
| `MESSAGE_CONTEXT_TRACK_DELETES` | Marks captured messages deleted when Discord reports deletion. Defaults to `true`. |
| `MESSAGE_CONTEXT_TRACK_EDITS` | Updates captured rows to the latest message content. Defaults to `true`. |
| `MESSAGE_CONTEXT_IGNORE_BOTS` | Ignores bot-authored messages. Defaults to `true`. |
| `MESSAGE_CONTEXT_RETENTION_DAYS` | Optional positive retention period. Blank retains indefinitely. |
| `MESSAGE_CONTEXT_NSFW_ACCESS_ROLE_IDS` | Optional comma-separated NSFW-access role IDs for command-time eligibility snapshots; blank means unknown. |
| `MESSAGE_CONTEXT_RANK_BOT_IDS` | Optional trusted rank-bot IDs for inferred textual rank/level response recognition. Exact command metadata needs no allowlist. |
| `MESSAGE_CONTEXT_MODEL` | Optional primary Gemini model for `/context`; falls back to `MODAI_MODEL`. |
| `MESSAGE_CONTEXT_FALLBACK_MODEL` | Optional fallback Gemini model for `/context`; falls back to `MODAI_FALLBACK_MODEL`. |
| `STAFF_NOTES_ALLOWED_ROLE_IDS` | Comma-separated Discord role IDs allowed to use staff notes. |
| `VCSTATS_ALLOWED_ROLE_IDS` | Comma-separated Discord role IDs allowed to use VC stats and reward previews. |
| `ACTIVITY_EXCLUDED_ROLE_IDS` | Comma-separated role IDs excluded from message activity stats. Recommended bot/stat exclusion role: `1282775339566895239`. |
| `ACTIVITY_EXCLUDED_USER_IDS` | Comma-separated user IDs excluded from message activity stats as a fallback. |
| `VC_EXCLUDED_ROLE_IDS` | Comma-separated role IDs excluded from VC stats, VC leaderboards, and VC rewards. Recommended bot/stat exclusion role: `1282775339566895239`. |
| `VC_EXCLUDED_USER_IDS` | Comma-separated user IDs excluded from VC stats and rewards as a fallback. |
| `EXCLUDED_VOICE_CHANNEL_IDS` | Comma-separated voice channel IDs excluded from dashboard voice analytics and cleanup marking. |
| `VCREWARDS_ALLOWED_ROLE_IDS` | Optional role IDs allowed to use `/vcrewards audit`. Falls back to `VCSTATS_ALLOWED_ROLE_IDS`. |
| `VCXP_TRIGGER_ROLE_ID` | Discord role ID temporarily added for each VC XP pulse. |
| `VCXP_EXCLUDED_ROLE_IDS` | Comma-separated role IDs excluded from VC XP pulses only. Members with these roles remain visible in VC stats unless also excluded by `VC_EXCLUDED_ROLE_IDS`. |
| `VCXP_EXCLUDED_VOICE_CHANNEL_IDS` | Comma-separated voice channel IDs excluded from VC XP pulse eligibility only. Sessions in these channels remain visible in VC stats. |
| `VCXP_REWARD_START_AT` | ISO timestamp for the earliest completed VC session that can earn VC XP. Defaults to the first bot startup time after this setting exists, preventing historical back-pay pulses. |
| `VC_XP_PULSE_MINUTES` | Eligible VC minutes required per pulse across sessions. Defaults to `30`. |
| `VCXP_ENABLED` | Enables automatic and manual role pulses when `true`. Defaults to `false`. |
| `BANK_ALLOWED_ROLE_IDS` | Comma-separated Discord role IDs allowed to use bank commands. |
| `STATS_ALLOWED_ROLE_IDS` | Comma-separated Discord role IDs allowed to create and refresh stats pages. |
| `STATS_IMAGE_TARGET_BYTES` | Maximum accepted size for each generated stats PNG. Defaults to `8000000` (8 MB); oversized pages are optimized or re-rendered within the documented minimum dimensions, and are never silently uploaded above the target. |
| `VISUAL_ASSET_DIR` | Persistent normalized uploads for Visual Content Studio. Defaults to `data/visual-assets`; the bot and dashboard must use the same path. |
| `VISUAL_ASSET_STORAGE_THREAD_ID` | Existing private Discord forum-post/thread ID used as the durable source for Visual Content Studio Asset Library images. Configure under **Features → Visual Content Studio**. |
| `BROFILE_ASSET_STORAGE_THREAD_ID` | Existing private Discord forum-post/thread ID used for member BROfile banners and spotlight images. Configure under **Brofile Management**. |
| `VISUAL_RENDER_CONCURRENCY` | Maximum concurrent centralized ranked/roster renders, clamped from `1` to `4`. Defaults to `2`. |
| `DASHBOARD_ENABLED` | Enables the local dashboard when `true`. |
| `DASHBOARD_HOST` | Dashboard bind address. Use `0.0.0.0` for access from the local network. |
| `DASHBOARD_PORT` | Dashboard port. Defaults to `3000`. |
| `DASHBOARD_USERNAME` | Local dashboard login username. |
| `DASHBOARD_PASSWORD` | Local dashboard login password. Use a unique password. |
| `DASHBOARD_SECRET_KEY` | Long random key used to sign dashboard sessions. |
| `DASHBOARD_SESSION_DAYS` | Lifetime of the rolling Garden session cookie. Defaults to `7`; clamped to 1–30 days. |
| `DASHBOARD_COOKIE_SECURE` | Set to `true` when the dashboard is served over HTTPS (e.g. behind a TLS reverse proxy) so the session cookie is only sent over secure connections. Leave `false` for plain-HTTP LAN access. |
| `DASHBOARD_PUBLIC_URL` | Canonical public origin for The Garden, for example `https://garden.broeden.com`. Enables canonical links and legacy-host redirects. |
| `DASHBOARD_LEGACY_HOSTS` | Comma- or space-separated old public hosts that permanently redirect to `DASHBOARD_PUBLIC_URL`. Defaults to `dashboard.broeden.com`. |
| `DASHBOARD_AUTH_MODE` | Set to `discord` to enable Discord OAuth while retaining password fallback. |
| `DISCORD_OAUTH_CLIENT_ID` | Discord application OAuth2 client ID. |
| `DISCORD_OAUTH_CLIENT_SECRET` | Discord application OAuth2 client secret. Keep only in `.env`. |
| `DISCORD_OAUTH_REDIRECT_URI` | Exact OAuth callback URL, such as `https://garden.broeden.com/auth/discord/callback`. |
| `DASHBOARD_DISCORD_ALLOWED_USER_IDS` | Comma- or space-separated Discord user IDs approved for dashboard login. |
| `DASHBOARD_DISCORD_ALLOWED_ROLE_IDS` | Compatibility list of current Discord guild roles allowed to log in. Prefer database-backed mappings in Dashboard Access. |
| `DASHBOARD_DISCORD_DEFAULT_ROLE` | Role assigned to new approved Discord users: `admin` or `viewer`. |
| `DASHBOARD_DISCORD_REVERIFY_MINUTES` | Age at which Garden rechecks Discord membership and roles using the dashboard process's `DISCORD_TOKEN`. Defaults to `60`; clamped to 5–1440 minutes. |
| `DATABASE_PATH` | Optional shared SQLite path for the dashboard. Defaults to the existing `data.db`, then common local database names. |
| `BANK_DATABASE_PATH` | Optional shared bank SQLite path for the bot and dashboard. Defaults to `brobank.db`. Use an absolute path on persistent-volume deployments. |

## Run locally

Python 3.12 or 3.13 is recommended. The patched dependencies require Python
3.10 or newer; Python 3.9 environments must be recreated with a supported
interpreter before installing them. Check `.venv/bin/python --version` first.
For a new checkout, create the environment with `python3.12 -m venv .venv`.

```bash
cd ~/Documents/BroEdenBot
source .venv/bin/activate
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

The bot requests only guild, guild-expression, guild-message, voice-state,
member, and message-content gateway events. Enable **Server Members Intent**
and **Message Content Intent** in the Discord Developer Portal so VC/member tracking, legacy queue
commands, and the explicitly enabled private context archives work correctly.
Presence, typing, invite, integration, webhook, and other unrelated intents are
not requested.

For dashboard event publishing, grant the bot **Create Events** and **Manage
Events**. Stage and Voice events also require access to the selected channel;
keep normal **View Channel** and **Connect** permissions available there. The
private artwork destination needs **View Channel**, **Attach Files**, and
**Send Messages** or **Send Messages in Threads** as appropriate. The Events
readiness panel reports live event and storage permissions, eligible channels,
synchronization age, mappings, pending work, and recent failures.

Visual Content Studio storage uses one existing private Discord forum
post/thread. The bot needs **View Channel**, **Read Message History**, **Attach
Files**, and **Send Messages in Threads** there, plus **Manage Threads** if it
must reopen an archived post. The bot creates no forum structure itself.

To test `/ask` in Discord after startup:

```text
/ask question: how do I get NSFW access?
/ask question: how do I open a ticket?
/ask question: where do I ask for help?
/ask question: can staff ban someone for this?
/ask question: who reported me?
```

Successful answers, redirects, and errors should be visible only to the member
who invoked the command. Generated user, role, and everyone mentions must not
notify anyone.

## The Garden member platform and Admin Dashboard

The lightweight FastAPI web app is branded **The Garden** for members. Its
privileged operational area remains labeled **Admin Dashboard**. It provides shared-database status, bank overview,
historical-import status, database-backed editing for an explicit allowlist of
safe runtime settings, AI framework status/usage, a unified Knowledge manager,
a VC XP role-pulse readiness summary, stats graphics management, the reusable
Message Studio, and aggregate analytics. It does not
edit `.env`, modify bank records, expose Discord or Gemini secrets, or provide
public hosting.

The responsive Admin Dashboard navigation uses capability-filtered groups: **Monitor**
(Overview and Analytics), **Community** (Features, Streaks, and Events), **Operations**
(Bot Operations and Reminders), **Content** (Visual Content Studio, Message
Studio, Knowledge, and AI), **Finance** (Bank), and **Admin Dashboard** (Settings,
Access, and Audit Log).
It uses the Bro Eden pride icon in the desktop sidebar and mobile header. On
smaller screens the complete navigation moves into a labeled menu instead of
hiding destinations in a horizontal strip. `AI_DASHBOARD_VISIBLE=true` shows
the AI item; the item is hidden when that flag is false. The AI tab shows
framework health, usage,
recent `/ask` feedback, and a connected-sources page that explains which
knowledge chunks are available to AI retrieval. Knowledge changes happen in the
top-level Knowledge tab. Stats Graphics lives under Analytics. Feature-specific
settings live with their Features cards; users, roles, mappings, and overrides
live together in Dashboard Access. Older `/stats`, `/settings/knowledge`,
`/imports`, `/users`, `/settings/features`, and `/settings/permissions` URLs
redirect to their current locations so existing bookmarks remain usable.

The Garden uses a forest-green interface system in `dashboard/static/garden_redesign.css`,
with warm ivory text, pale lime actions, sage surfaces, and hand-drawn botanical
SVG details that echo broeden.com. No generated artwork or external font service
is used. The responsive sign-in screen contains essential login controls without
marketing slogans and keeps Discord sign-in and the owner password fallback available; the shared theme covers member and admin navigation, cards,
forms, tables, settings, and analytics. Existing uploaded event artwork and member
profile themes retain their own appearance. Events keeps
its primary create action in the page header, places Event Drops in section
navigation, and uses a compact next-event summary and scannable event cards.
Artwork-free events use a short branded marker, while uploaded artwork retains a
larger preview. Permission-filtered menus and read-only pages hide unavailable
actions. Custom roles with access to an individual dashboard section land on
their first authorized section rather than a forbidden Overview.

Verified Members use a separate member-facing menu containing the working
**My BROfile**, **BRO Directory**, and **Events** surfaces; they do not see
Overview, Analytics, or other back-end navigation. BRO is rendered as the
branded rainbow wordmark in member labels. Roles that have both member access
and a dashboard section receive a fixed menu switcher between **Member View** and
**Admin Dashboard**, allowing staff to preview the member experience without
changing their effective permissions.

### Message Studio

The top-level **Message Studio** stores reusable Discord embed and message
assets in the shared `data.db`. **Create** offers an **Embed** or **Message**
type, and the table can search and sort by name, type, modification date, or
the bot features currently using each asset. Existing saved rows migrate to
`Embed`. Message assets provide trigger-ready content and optional buttons
without an embed card. Embed assets can contain up to 10 ordered embed cards in
one Discord message; each card provides author/header, title and URL,
description, color, thumbnail, large image, footer, and up to 25 fields. The
combined text across the cards follows Discord's 6,000-character message limit.
Existing single-card assets migrate automatically and keep their original
content. The
editor includes a visible searchable picker for Unicode emoji and custom emoji
from the latest live-server metadata snapshot. Server results retain the real
emoji name and insert Discord's exact `<:name:id>` static or `<a:name:id>`
animated markup into regular messages, author/title/description/footer text,
fields, and buttons. A bare numeric ID is accepted only when the current
snapshot can resolve its real name and animation state; complete copied custom
emoji markup remains accepted. The live Discord preview
renders headings, bold, italics, underline, strikethrough, spoilers, quotes,
lists, inline/fenced code, safe links, custom emoji, and raw Discord mentions
instead of showing the raw Markdown.

All text surfaces support reusable feature placeholders. `{user.feature}`
mentions the member who triggered the current feature, while `{role.feature}`
expands to every role that feature designates. Features can provide additional
values such as `{points}`, `{reward_status}`, and `{days}`. Unknown placeholders
remain intact so new feature integrations can add their own values later.

Each saved message can include up to five buttons. Role buttons may add or
remove one selected Discord role and use Discord's blue, gray, green, or red
button styles; URL buttons use Discord's fixed link style. At send time the bot
still checks **Manage Roles**, role hierarchy, and managed-role restrictions,
then confirms role changes privately. Bump reminders send the selected asset
as configured and no longer add an automatic subscription button. Successful
bump responses send the selected asset's content/embed and first four buttons,
then add the built-in **Bump Leaderboard** button. Assets used by a feature
cannot be deleted until a different asset (or the built-in fallback) is selected
on that feature's page under **Features**.

Set these values in the project-root `.env` and replace the placeholder
password and signing key before using the dashboard. When
`DASHBOARD_ENABLED=true`, startup fails clearly if either
`DASHBOARD_PASSWORD` or `DASHBOARD_SECRET_KEY` is blank or missing.

```dotenv
DASHBOARD_ENABLED=true
DASHBOARD_HOST=0.0.0.0
DASHBOARD_PORT=3000
DASHBOARD_USERNAME=admin
DASHBOARD_PASSWORD=change_this_password
DASHBOARD_SECRET_KEY=change_this_to_a_long_random_string
DASHBOARD_COOKIE_SECURE=true
DASHBOARD_PUBLIC_URL=https://garden.broeden.com
DASHBOARD_LEGACY_HOSTS=dashboard.broeden.com
DASHBOARD_AUTH_MODE=discord
GUILD_ID=
DISCORD_OAUTH_CLIENT_ID=
DISCORD_OAUTH_CLIENT_SECRET=
DISCORD_OAUTH_REDIRECT_URI=https://garden.broeden.com/auth/discord/callback
DASHBOARD_DISCORD_ALLOWED_USER_IDS=
DASHBOARD_DISCORD_ALLOWED_ROLE_IDS=
DASHBOARD_DISCORD_DEFAULT_ROLE=admin
DASHBOARD_SESSION_DAYS=7
DASHBOARD_DISCORD_REVERIFY_MINUTES=60
```

Generate a signing key with `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.
Run the dashboard separately from the Discord bot:

```bash
python3 -m dashboard.app
```

Or start it directly with Uvicorn:

```bash
uvicorn dashboard.app:app --host 0.0.0.0 --port 3000
```

Open `http://localhost:3000` or, when local hostname resolution is available,
`http://broedenbot.local:3000`. The deployed
`https://garden.broeden.com` endpoint may remain behind the existing Cloudflare
Tunnel/Access outer gate; the app does not create or configure that tunnel.
Keep `dashboard.broeden.com` routed to the same origin during the cutover and
redirect it permanently to `garden.broeden.com`. The app-level redirect is a
backup; an edge redirect in Cloudflare is preferred. Follow the
[The Garden public-domain migration runbook](docs/the-garden-domain-migration.md)
for the staged Cloudflare, Discord OAuth, verification, and rollback
steps.

### Dashboard display and request handling

The Garden shows readable dates with an explicit time zone. General records use UTC, and event drops and visual schedules use their configured zone. Forms and API responses retain machine-readable dates. Below 1024 pixels the navigation opens from the header. Visual Studio cards use three, two, or one column as space permits.

Interactive editors bound their requests and report errors in the current view. After a timeout while saving, refresh the record to check whether the change reached the server before retrying.

For local source checks, use an isolated checkout with a disposable database, Python 3.13, the pinned requirements, pytest, Ruff, mypy, and Node.js. Run `ruff check .`, `mypy`, `python -m compileall -q main.py config.py automations cogs dashboard scripts utils`, and `python -m pytest`. Check dashboard scripts with `for file in dashboard/static/*.js; do node --check "$file" || exit 1; done`.

### Dashboard security and validation

- Password sign-in allows five attempts per client address within five minutes.
  The counter is stored in SQLite and survives worker restarts and new browser
  sessions. A successful login clears that client's counter; throttled requests
  return HTTP 429 with `Retry-After`. Discord sign-in remains available.
  Only the ASGI server's resolved client address is used. Configure trusted
  proxy addresses at Uvicorn/the hosting boundary; do not accept client-supplied
  forwarding headers from an untrusted direct connection. Shared proxy/NAT
  addresses share the limit. An edge rate limit is still appropriate for public
  deployments.
- Dynamic responses, including downloads and login pages, use `private, no-store`.
  Responses also block framing and MIME sniffing, suppress referrer disclosure,
  and use a Content Security Policy that loads JavaScript from this app only.
  Confirmation dialogs, live editors, and filters use external script files.
  Uploaded and external image previews remain supported.
- Streamed request bodies are bounded even without a trustworthy Content-Length:
  1 MiB for ordinary forms, 12 MiB for multipart uploads, and 81 MiB for Event
  Drops' ten-image multipart batches. Individual image limits still apply.
  Oversized requests return HTTP 413. Images are dimension-checked before pixel
  decoding; remote avatar reads and the avatar cache are bounded. Discord media
  recovery accepts only the fixed HTTPS Discord CDN hosts and rejects redirects.
- CSV exports from analytics, stats, voice reports, checklists, and Event Drops
  prefix formula-like text with an apostrophe. Numeric values remain numeric.
  Dashboard and Discord log viewers share credential redaction, including quoted
  values and environment-prefixed names. All recovery archives under `backups/`
  are excluded from Git, including deployment snapshots containing member uploads.
- Edit controls follow the page's capability, including delegated Visual Content
  Studio editors. Mobile navigation traps focus while open, excludes hidden
  controls from keyboard navigation, and returns focus to the menu button on Escape.

Run the regression suite and dependency check after installing the requirements:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m pip check
.venv/bin/python -m riffbot.setup safety-check
```

The [codebase audit report](docs/codebase-hardening-audit.md) records the scope,
security fixes, dependency checks, and remaining deployment verification.

### Discord login for The Garden

The login page supports Discord OAuth with the `identify guilds.members.read`
scopes while keeping the existing owner username/password as an emergency
fallback. Discord login is shown only when `DASHBOARD_AUTH_MODE=discord` and
`GUILD_ID`, the client ID, client secret, and redirect URI are configured. OAuth
state is stored in the signed session and consumed once during callback
validation. Access tokens exist only in memory long enough to fetch the Discord
identity and current configured-guild member; they are not logged, rendered, or
stored in SQLite.

Configure the Discord application:

1. Open the Discord Developer Portal and select the BroEdenBot application.
2. Open **OAuth2**.
3. Add the exact redirect URI
   `https://garden.broeden.com/auth/discord/callback`. Keep the old
   `https://dashboard.broeden.com/auth/discord/callback` entry through the
   cutover, then remove it after old-host traffic and in-flight sessions have
   expired.
4. Copy the OAuth2 Client ID and Client Secret into `.env`.
5. Configure `GUILD_ID` and initially list the owner/test Discord user in
   `DASHBOARD_DISCORD_ALLOWED_USER_IDS`.
6. After owner login, map live Discord roles to dashboard roles in **Admin
   Dashboard → Access** and test with a low-risk Viewer mapping first.

The dashboard creates `dashboard_users` in the shared database. On a fresh
installation, the existing `DASHBOARD_USERNAME` and `DASHBOARD_PASSWORD` are
seeded as a password-authenticated `owner`; only a salted PBKDF2 password hash
is stored. Discord users are admitted only after the OAuth member endpoint
verifies current membership and either a direct allowlist, compatibility
allowed role, existing legacy link, or database-backed Discord role mapping
grants access. Discord-derived assignments are replaced at login and during
periodic membership checks. They govern permissions for mapped members.
Garden renews the seven-day session cookie as you use it. When the Discord
membership check is due, Garden looks up current roles using the same bot's
`DISCORD_TOKEN` in the dashboard process. A temporary Discord error asks you
to retry and keeps your session. Confirmed loss of membership or qualifying
access ends the session. Disabled accounts remain blocked immediately, and
OAuth never auto-creates an Owner.

Capability-based permissions are reloaded from SQLite on every request and are
enforced by server middleware as well as permission-filtered navigation. The
seeded roles are Owner, Administrator, Moderator, Party Captain, Verified
Member, and Analyst / Viewer. Administrator defaults to the same capabilities
as the password-authenticated Owner and can configure system/custom roles and
users below Administrator. Owner remains the protected recovery role and can
configure Administrator and every lower role. Administrators cannot delegate
`access.manage` to a lower role. Role capability changes persist across restarts;
defaults are seeded only for new roles and explicit one-time migrations. Owners
and Administrators can add lower custom roles, mappings, direct assignments, and
per-user allow/deny overrides within that hierarchy. The final active Owner
cannot be removed or disabled.
Significant actions are written to an append-only, secret-redacted audit log.

Keep Cloudflare Access enabled as the outer gate, keep password login until
Discord login is confirmed working, and never share
`DISCORD_OAUTH_CLIENT_SECRET`.

### Runtime settings and feature configuration

Global Settings contains General, Dashboard Access, Discord Connection, Data &
Storage, Advanced, and Audit Log. Feature-specific controls are discovered and
edited through focused **Features** pages rather than one continuous form.
Updates are validated as a group and stored as text in the shared `data.db`
`bot_settings` table, and recorded in `bot_settings_audit` when the value
changes. Existing database values are never overwritten during environment
seeding. The bot reads these safe values from SQLite first and falls back to
`.env` only when a database row is missing.
Before loading commands, the bot loads all editable settings into an in-memory
snapshot. A background worker refreshes it every two seconds; Discord handlers
never open SQLite connections to read settings. Dashboard changes take effect
after the next successful refresh. Temporary locks retain the last successful
snapshot, including permission settings; deleted overrides return to the
environment/default after refresh. Dashboard reads still query SQLite directly.
Database-backed commands and profile/subscription buttons acknowledge Discord
before loading their results. This avoids the three-second interaction deadline
while SQLite or rendering work is still running. AI knowledge-base operations
also run off the Discord event loop.
The bot's shared SQLite handle buffers query results and closes each native
cursor in one database-worker operation. This prevents an unfinished read from
holding an old WAL snapshot while the dashboard or Event Drops writes, which
otherwise makes subsequent bot writes fail with `SQLITE_BUSY_SNAPSHOT`.
Existing multi-statement commit/rollback boundaries are preserved.

Editable settings include `/ask` channels and cooldown, staff/owner permission
IDs, voice/channel exclusions, bank access, VC XP role-pulse controls, and the
transferred bump, reminder, streak/recovery, stats, and leaderboard settings.
Each control shows a plain-language label, current source (Database,
Environment, Default, or Not configured), impact-oriented help, and a collapsed
Technical details section containing the raw key. Feature forms use one dirty-
state Save/Discard bar. Role and channel settings use compact searchable live
Discord selectors; user ID allowlists remain plain snowflake fields. The
dashboard Overview page also shows a
read-only VC XP readiness card using the shared database and latest Discord
metadata snapshot when available. Discord ID lists accept blank values or
comma-separated 17-20 digit IDs and remove spaces when saved. Integer and
boolean values are range-checked. Changes take effect through runtime setting
lookups; the dashboard does not automatically restart the bot.

Boolean settings use keyboard-accessible switches. Press Space to toggle a focused
switch, then use the form’s save button to apply it. Features groups capabilities
into compact rows with status and settings counts. On Streaks, expand Restore
Streaks or Manual adjustment to open the corresponding maintenance form.

Dashboard-managed JSON settings for Discord object selectors are also stored
in `bot_settings`:

- `analytics_excluded_channel_ids`
- `analytics_excluded_category_ids`
- `knowledge_allowed_channel_ids`
- `knowledge_allowed_category_ids`

Older dashboard-only role, ask, and bank JSON settings remain accepted by the
settings validator for compatibility, but the normal dashboard UI does not show
them. `BANK_LOG_CHANNEL_ID` is also hidden because the current bank cog does not
read it. Advanced settings are limited to miscellaneous local
operator defaults such as:

- `import_archive_path`
- `import_context_only_default`

Role, channel, category, and custom-emoji pickers use local metadata endpoints only:
`/api/discord/roles`, `/api/discord/channels`,
`/api/discord/categories`, `/api/discord/emojis`, and
`/api/discord/guild-structure`. These endpoints
require dashboard login and return the latest live-guild snapshot written by
the running Discord bot: role color, position, managed/mentionable/hoist flags,
member count when available, channel type, parent category, NSFW/thread flags,
custom emoji name/ID/animated/availability flags, and Discord sort order.
Historical import channels are not used as selector
options. Missing or deleted saved objects are displayed separately as missing
saved items so operators can remove stale values deliberately; the dashboard
does not silently delete saved IDs.

Settings → Discord Connection shows compact roles/categories/channels/emojis
counts, a friendly last-refresh time, and the latest refresh error if one exists.
Feature-owned selectors stay on their feature pages.
The Refresh Discord Metadata button queues the fixed
`refresh_discord_metadata` dashboard action. The live bot process handles that
action from its existing dashboard action worker, explicitly fetches the current
custom emojis from Discord (with the enabled guild-expression gateway cache as a
fallback), and snapshots guild roles/channels/categories/emojis into SQLite.
The FastAPI dashboard still does not start a second Discord client and does not
expose arbitrary API calls.
Knowledge reindex actions now also queue this fixed Discord metadata refresh,
so the custom-emoji browser is repopulated after a reindex.

Channel settings and category settings are stored separately. A channel is
treated as selected when either its own channel ID is selected or its parent
category ID is selected, which lets future channels added under a selected
category inherit that setting automatically. Parallel category settings include
`analytics_excluded_category_ids`, `knowledge_allowed_category_ids`, and
`ask_command_allowed_category_ids`.

`GUILD_ID`, `MODAI_MODEL`, `MODAI_FALLBACK_MODEL`, `ASK_MODEL`, and
`ASK_FALLBACK_MODEL` remain read-only displays. `DISCORD_TOKEN`,
`GEMINI_API_KEY`, `DASHBOARD_PASSWORD`, `DASHBOARD_SECRET_KEY`, and every key
containing `TOKEN`, `API_KEY`, `PASSWORD`, or `SECRET` are forbidden from the
settings database and edit route.

### Phase 2 bot operations

The authenticated Operations page adds local visibility and three fixed
actions:

- Status and the latest 100 journal lines for `broedenbot` and
  `broeden-dashboard`.
- Hostname, uptime, disk and memory usage, Python version, and current Git
  commit/branch when available.
- Shared and bank SQLite paths, sizes, and rough counts for known settings,
  audit, import, bank, and donation tables.
- Fixed restart buttons for the two services.
- A consistent SQLite backup of the active shared database into `backups/`
  using a timestamped `broeden-backup-YYYYMMDD-HHMMSS.sqlite` filename.

The page has no terminal, arbitrary unit input, deploy/pull action, environment
editor, or backup download route. Logs are redacted for obvious token,
password, API-key, secret, authorization, bearer-token, and Discord-token
patterns. Read-only `systemctl status` and `journalctl` commands run without
`sudo` where the host permits it. Missing systemd, journal, or Git metadata is
shown as unavailable instead of crashing the page.

The restart actions execute only:

```text
sudo systemctl restart broedenbot
sudo systemctl restart broeden-dashboard
```

To permit those commands without giving the dashboard general root access,
first find the executable path on the systemd host:

```bash
command -v systemctl
command -v journalctl
```

Then create a dedicated sudoers file:

```bash
sudo visudo -f /etc/sudoers.d/broeden-dashboard
```

If `command -v systemctl` returns `/bin/systemctl`, add:

```sudoers
sadcatdad ALL=NOPASSWD: /bin/systemctl restart broedenbot, /bin/systemctl restart broeden-dashboard
```

Use `/usr/bin/systemctl` instead when that is the path reported by the systemd host.
Status and log reads normally need no sudoers entries. If the local system
policy requires privileged reads, allow only these exact additional commands,
using the paths returned by `command -v`:

```sudoers
sadcatdad ALL=NOPASSWD: /bin/systemctl status broedenbot --no-pager, /bin/systemctl status broeden-dashboard --no-pager, /bin/journalctl -u broedenbot -n 100 --no-pager, /bin/journalctl -u broeden-dashboard -n 100 --no-pager
```

The current implementation intentionally does not invoke `sudo` for status or
log reads; these optional entries are only a reference if local policy is
tightened and the fixed read commands are updated accordingly.

### Stats Graphics Manager

The authenticated Analytics → Stats Graphics page manages the bot's existing
tracked role rosters, role-comparison and missing-role graphics, and tracked
activity reports. It reuses `role_stat_embeds`, `tracked_stats_reports`, and
`tracked_activity_reports`; it does not create a parallel stats system.

Tracked items use dashboard IDs such as `roster-12`, `report-4`, and
`activity-8`. The list and detail pages show their safe configuration, Discord
channel/message IDs, update time, archive/error state, and locally stored
member-snapshot count. Role rosters and role reports allow edits to title and
description. Banner images remain managed through the existing Discord
attachment workflow because the roster renderer uses persisted image bytes,
not an editable URL. Guild, role, channel, and message IDs are read-only.

The dashboard and Discord bot run as separate processes. Clicking Refresh
therefore inserts a fixed `refresh_stat` entry into `dashboard_actions`; it
does not start another Discord client. The live Stats cog checks this queue,
uses its existing refresh helpers, records success or failure, and captures a
local member snapshot for supported role rosters and role reports. No shell
command or user-supplied SQL is involved.

Archive is intentionally non-destructive. It marks the tracked record
`archived`, excludes it from automatic and queued refreshes, keeps it visible
in the dashboard, and leaves the existing Discord message alone. Existing
Discord `/stats delete` and `/stats reset` behavior remains separate.

CSV export uses the latest locally stored `dashboard_stat_members` snapshot and
includes Discord user ID, username/display name, role ID, join time when
available, snapshot category, capture time, and export time. If no snapshot is
available, the dashboard shows a friendly message and suggests queueing a
refresh. Member previews are limited to the first 100 rows on the detail page.

The Stats Graphics Manager requires dashboard login.
Every edit, refresh, and archive POST requires the existing session CSRF token.
It adds no bank manager, checklist manager, terminal, or arbitrary command/SQL
surface.

### Visual Content Studio

The authenticated **Content → Visual Content Studio** workspace manages the
appearance of every runtime-generated Bro Eden PNG without changing Discord
commands, ranking calculations, query logic, or existing permission checks. Its
registry currently covers activity, voice, custom, bump, and streak
leaderboards; role rosters; role-comparison, missing-role, and stats-error
cards; and the queue up-next banner.

The workspace includes registered templates, a reusable Asset Library, themes,
global defaults, draft/publish previews, the last 20 published versions,
restore-to-draft, optional variants, seasonal schedules, audit history, and
versioned JSON import/export. Authenticated viewers can inspect the workspace;
only dashboard owners and admins can upload, edit, publish, archive, restore,
delete, import, or schedule changes. Every mutation uses the existing CSRF
protection.

Each upload screen shows the exact recommended, minimum, maximum, aspect-ratio,
transparency, file-size, fit, focal-point, and safe-area guidance for its
destination before the file is saved. Still PNG, JPG, and WEBP uploads are
content-validated, normalized once, stripped of metadata, and stored under
generated keys in `VISUAL_ASSET_DIR`. The live bot then posts that normalized
copy to the configured private Discord forum post, records the attachment URL,
and the dashboard switches to that link. The local normalized copy remains a
fast renderer cache and can be rebuilt from the allowlisted Discord CDN source;
SQLite contains metadata, message references, storage jobs, and dependency
records rather than image BLOBs. Wrong-ratio crops and undersized uploads
require explicit acknowledgement. Referenced assets cannot be archived or
deleted. Permanently deleting an archived, unused asset queues deletion of its
matching Discord message.

Configure **Asset Library Storage Forum Post** under **Features → Visual
Content Studio** and add `visual` to `ENABLED_MODULES`. On startup, the live bot
queues every active legacy asset without a Discord source. Changing the
destination queues those assets into the new post and removes each prior
storage message only after its replacement is recorded.

Live resolution follows built-in defaults → published global defaults → theme
→ published template overrides → variant → active schedule. Broken or missing
custom data falls back to the legacy renderer and bundled/BLOB assets instead
of breaking the Discord command. Existing per-image Discord byte-limit
enforcement remains authoritative.

Member-list graphics use Discord account usernames rather than server
nicknames or global display names. This keeps decorated nickname text, symbols,
and emoji from turning into missing-glyph boxes in Pillow-rendered images.
Unsupported glyphs in historical labels are normalized or removed before
drawing as an additional fallback.

See [the complete admin, developer, migration, backup, rollback, and
troubleshooting guide](docs/visual-content-studio.md), the
[registry-generated upload-size table](docs/visual-content-studio-size-reference.md),
and the [source audit and PNG inventory](docs/visual-content-studio-implementation-map.md).

### Unified Knowledge Manager

The authenticated Knowledge tab is the single dashboard surface for public and
staff knowledge. It shows internal file-backed dashboard docs,
dashboard-created text sources in `ai_kb_sources` / `ai_kb_chunks`, and live
Discord sources in `knowledge_sources` / `knowledge_entries`.

File-backed documents are limited to internal dashboard docs and still use a
fixed source-code allowlist. The dashboard does not accept arbitrary file paths,
browse directories, follow symlinks outside the project, or expose a
file-download route. The old public Rules, public Survival Guide, and private
Ranger's Handbook Markdown files are no longer dashboard knowledge sources;
those topics are expected to come from configured Discord channel/forum/thread
sources instead. The remaining file allowlist covers internal guides under
`docs/`: message context, staff context, checklists, historical imports, VC log
imports, and the codebase map.

Each file entry shows its category, public/staff/internal visibility, relative
path, editability, modified time, size, approximate word count, and
found/missing/empty state. Search and filters run in the browser against
already allowlisted metadata. Document previews are escaped plain text, so raw
HTML and scripts are not executed. Obvious token, password, API-key, secret,
authorization, and provider-token patterns are redacted from displayed content
and rejected on save.

The message-context and staff-context guides are editable. Import guides,
checklist docs, and the codebase map are intentionally read-only in this
dashboard phase. Edits are limited to UTF-8 Markdown/text, reject binary or
content over 1 MB, and use a temporary file plus atomic replacement. Before
replacing an existing file, the dashboard creates a timestamped copy under
`backups/knowledge/`; those runtime backups are ignored by Git.
`knowledge_audit` records metadata for edits and reindex requests without
storing old or new document contents.

Dashboard text sources support public/staff visibility, source type, content
editing, deletion, and a `Use this source for AI retrieval` checkbox. Disabled
AI sources remain stored but are ignored by `search_kb()` and therefore by
member-facing `/ask` retrieval. Discord `/knowledge sources list` and sync
results show whether each live source is connected to AI retrieval, so an
indexed source that is intentionally AI-disabled is visible to admins.

Live Discord sources can be configured from the same Knowledge tab using either
the channel picker or a pasted channel/forum-thread ID. This supports whole text
channels, whole forum channels, and individual forum posts/threads. The
dashboard can save source type, public vs staff-only visibility, live/manual
sync mode, enabled state, and whether the source is mirrored into AI retrieval.
Sync buttons enqueue a fixed `sync_knowledge_source` action in
`dashboard_actions`; the live Discord bot performs the actual history fetch and
marks the action completed or failed. The dashboard never starts a second
Discord client.

Knowledge loaders are cached inside the Discord bot process. File reindex
buttons enqueue the fixed `reindex_knowledge` action plus the fixed
`refresh_discord_metadata` action so custom server emoji metadata is refreshed
at the same time. The live bot action worker validates fixed payloads,
clears/reloads the relevant caches or syncs the requested Discord source, then
records each action result.

The Knowledge manager requires the existing signed login session. Every edit,
toggle, remove, sync, and reindex POST requires CSRF protection. It is not a
bank manager, checklist manager, terminal, arbitrary SQL surface, or public
knowledge portal.

### Server Analytics Dashboard

The authenticated Analytics section is a read-only view of existing aggregate
server activity. It uses `stats_message_activity` for text analytics and the
existing `vc_sessions` and `vc_imported_sessions` tables for voice analytics
when those tables contain data. It does not read or display message bodies from
`message_context.db` or `staff_context.db`, and it does not expose deleted or
NSFW message snippets.

The Overview page shows all-time messages, distinct stored user and channel
IDs, covered dates, 7-day and 30-day totals, selected-range volume, top
channels and stored member identities, trend comparison, peak heatmap cell,
voice summary, and data freshness. Separate pages provide:

- Daily, weekly, and monthly message totals.
- Channel counts, unique posters, first/last activity, configured category,
  and percent of tracked activity.
- Stored member message totals, active days, first/last activity, and top
  channel. Bots are excluded by the existing live tracker and historical
  importer. The dashboard cannot verify current guild membership because it
  intentionally has no Discord client, so departed users may remain in stored
  aggregate history.
- Live and imported completed VC-session totals, top users/channels, daily and
  weekly summaries, and recent session metadata.
- A server-rendered UTC day-of-week/hour heatmap with no JavaScript chart
  dependency.

The Analytics sidebar contains Overview, Activity Analytics, Stats Graphics,
VC Analytics, and Exports. Channel, member, and heatmap drilldowns remain
available from Activity Analytics.

Allowed text ranges are 7 days, 30 days, 90 days, 1 year, and all time. The
heatmap supports 30 days, 90 days, 1 year, and all time. Leaderboards accept
only 10, 25, 50, or 100 rows. These values are fixed allowlists; routes do not
accept SQL fragments, table names, or arbitrary date clauses.

CSV exports are available for overview, activity, channels, members, voice,
and heatmap views. Exports contain aggregated counts and stored IDs/names only,
never message content or secrets. Missing tables and empty datasets render
friendly empty states instead of creating replacement schemas.

Analytics remain behind the signed dashboard login and existing Cloudflare
outer gate. Phase 3C adds no POST actions, imports, uploads, cache rebuilds, AI
testing, or shell commands. Historical imports continue to use the existing
terminal-only workflows.

An optional separate systemd unit template is provided at
`broeden-dashboard.service.example`. It uses the current
`sadcatdad` account and `/home/sadcatdad/BroEdenBot` project path. Copy it to
`/etc/systemd/system/broeden-dashboard.service`, then enable it independently
from the existing bot service.

To create a shareable source archive from the directory containing the project,
use this command. It excludes local credentials, virtual environments, Git
metadata, runtime databases and logs, existing archives, and bundled font
files:

```bash
zip -r BroEdenBot-safe.zip BroEdenBot \
  -x '*/.env' '*/.env.*' \
     '*/.venv/*' '*/.git/*' \
     '*.db' '*.db-*' \
     '*.sqlite' '*.sqlite-*' \
     '*.sqlite3' '*.sqlite3-*' \
     '*.log' '*.zip' \
     '*/assets/*.ttf'
```

## Bro Eden MCP (read-only, HTTPS)

The Garden provides a Streamable HTTP MCP endpoint at the canonical HTTPS Garden origin + `/mcp` for Codex and compatible bearer-authenticated clients. The endpoint is disabled by default. The protected password-authenticated Garden Owner manages the shared exact-ID allowlists, individual tool switches, expiring/revocable bearer credentials and metadata-only activity under **Settings → MCP Connections**. A browser session alone never authenticates an MCP request; tokens are shown once and stored only as SHA-256 digests. Every request rechecks the Owner, guild, active credential, grant revision and applicable data exclusions. The existing read-only SQLite queries provide scoped message/staff context, member/activity and voice statistics, enabled public knowledge, AI usage, nonsecret configuration, bank aggregates and health. No Discord actions, settings mutations, arbitrary SQL, second bot, model API calls or new hosting are required. For a selectable private ChatGPT plugin, the Owner can create a registered OAuth client, sign in and explicitly consent via The Garden; OAuth discovery, S256 PKCE, exact ChatGPT callback/resource binding, hashed one-time codes, hourly access tokens and rotating refresh credentials (up to 90 days) are supported. Saving the grant requires new OAuth consent; manual tokens retain their existing scope behavior. The existing SSH connector remains an independent legacy fallback; its grant is not automatically activated for HTTPS. See [Bro Eden MCP setup, Cloudflare ingress, and verification](docs/broeden-mcp.md).

## Self-hosted Docker deployment

The container starts through `/app/scripts/container_start.sh`. Compose installations that set an explicit startup command should use this path or inherit the image default.

On the Mac, deploy the latest bot code from GitHub `main` with **`bebotdeploy`**.
This shortcut connects to the server and runs `~/broedenbot/deploy-from-git.sh`.
Enter the server's sudo password when prompted. A successful run ends with
`BOT DEPLOY VERIFIED` and the deployed commit ID. This updates both the bot and
The Garden; the public website has its own independent deployment command.

### Cloudflare ingress

`broeden.com` and `garden.broeden.com` use an outbound Cloudflare Tunnel. The
Cloudflare zone redirects HTTP to HTTPS, requires TLS 1.2 or later, and blocks
identified AI crawlers. Its web application firewall blocks common probe paths
and presents a Managed Challenge for browser page visits to either hostname.
Cloudflare can verify visitors automatically and uses a 30-minute challenge
passage. Health checks, the Discord OAuth callback, and static assets are outside
the splash rule. Exclude the exact Garden MCP and OAuth machine paths listed in [the MCP guide](docs/broeden-mcp.md) from the browser splash
rule before using HTTPS MCP; retain TLS, WAF protection and a bounded edge
request rate, and never cache MCP responses. A separate rate limit blocks repeated
requests to `/login` and `/auth/discord/login`. When changing edge rules, verify the splash screen, Garden
health at `/health`, and the Discord sign-in redirect.

The separate SSH hostname `ssh.broeden.com` requires Cloudflare Access and the
server's existing SSH authentication. On a client with `cloudflared` installed,
use `cloudflared access ssh --hostname %h` as the SSH `ProxyCommand` for that
hostname. Verify the host key against the existing trusted entry.

If the Mac's `bebotdeploy` alias times out on direct SSH, it can use this Access
route instead. In `~/.zshrc`, point the alias to `ssh.broeden.com` on port 22
with the `ProxyCommand` above. Keep `StrictHostKeyChecking=yes` and set
`HostKeyAlias` to the server's trusted `known_hosts` entry, including the port
for the direct endpoint when applicable. Open a new Mac Terminal tab, complete
the Cloudflare sign-in if prompted, and run `bebotdeploy --plan` to verify the
route and deployment paths before deploying.

The server and network administrator controls direct SSH firewall rules and
router port forwarding. A cutover to tunnel-only SSH also requires testing the
deployment shortcuts and any retained legacy SSH MCP connection on their new
route. The HTTPS MCP connection uses the Garden tunnel instead.

For a quick restart of the **currently deployed image**, install the companion
Mac terminal shortcut once:

```zsh
zsh ~/Documents/BroEdenBot/scripts/install-terminal-shortcuts.zsh
source ~/.zshrc
```

Then use **`bebotrestart`**, or `bebotrestart --plan` to validate without
restarting. It reuses the existing `bebotdeploy` SSH alias and prompts for the
same server sudo password. It recreates only the app container from the
already-deployed local image, reloading `service.env` (including AI budget
changes), then waits for fresh Discord readiness and dashboard health. Both
the bot and dashboard briefly restart; the Cloudflare tunnel stays running.
It never pulls Git, builds/pulls an image, or restores a database. Active Event
Drop windows, a concurrent deployment/restart, seed mode, or a configured image
that differs from the existing app prevent the restart. Successful completion
prints **`BOT RESTART VERIFIED`**; private startup logs are under
`~/broedenbot/restarts/`. `--timeout 300` changes the default 180-second readiness
wait. The local client sends its public restart helper over SSH, so installing
this shortcut does not require a new code deployment first; it uses the
server's existing self-hosted deployment utilities.

`bebotdeploy --plan` checks source/configuration paths without building or
restarting. `bebotdeploy --check` builds and checks the candidate image without
stopping production. The normal command builds first, checks for a gap outside
Event Drop claim/delivery windows, stops the single app instance, saves all four
databases and uploaded assets, then starts and verifies the new app. If a claim
window is open or a drop is due within five minutes, it exits so you can deploy
after that window. A failed restart attempts the previous code with current
data; it never restores older database files automatically.

The server keeps public source in `~/broedenbot/source`, separately from private
`state/`, `service.env`, and tunnel credentials. Deployment backups and private
startup logs stay under `~/broedenbot/deployments`. Keep enough disk space for
these snapshots and retain an off-server recovery copy. For recovery and host transfers, see [Self-hosted migration and recovery](docs/self-hosted-migration.md).

## Scout Operations

Members with Scout access can open **Scouts** under **Community** in the Admin Dashboard or **My Garden** in Member View.

The Garden has a **Scouts** workspace: Overview, Activity, Discord Actions,
Help Requests, Reports, Check-ins, Settings, and Forms. Compact searchable lists, dedicated
activity/help forms, and responsive record pages keep common tasks visible. The workflow is **Scout → Ranger → Admin**;
Discord continues to manage moderation powers. There are no staffing scores,
quotas, assignments, automatic staffing decisions, or automatic report-outcome DMs.

Scout Operations starts **disabled**, including automatic capture and both Gemini
options. Its cog loads alongside existing modules so setup does not require an
`ENABLED_MODULES` or environment-file change. Tables and versioned additive
migrations are initialized in the existing settings database by the bot or first
Scout dashboard request. No existing reporting-bot data is imported or modified.

### Setup in The Garden

1. Open **Scouts → Settings** as an Owner/Administrator. Select the named Scout
   eligibility roles, private shared staff activity channel, optional separate
   moderation evidence channel, Scout notification roles, and higher-staff
   escalation roles. Blank moderation destination uses the shared channel.
2. Select automatic action types, explicitly monitored message channels/categories,
   and exclusions. Destinations and their threads are always excluded from the
   buffer. Set rolling buffer retention (default **7 days**, supported 1–90),
   report submission cooldown (60 seconds), and repeated-message notification
   cooldown (300 seconds). Multiple members may report the same message;
   notifications after the first report within the cooldown omit the role ping.
3. In **Admin Dashboard → Access**, map Discord Scout roles to the new **Scout**
   dashboard preset. Eligibility roles never grant capabilities on their own.
   Assign Ranger permissions and check-in requester/reader capabilities explicitly.
   Settings cannot modify Access, create Discord roles, or grant moderation powers.
4. Open **Scouts → Forms** to customize activity, help request, member report,
   and report outcome questions. Edit labels/hints, optional/required status, and
   enable extra questions up to Discord’s five-question limit. Core questions
   stay enabled and required. These definitions apply to Discord and the dashboard;
   saved answers retain their question labels. The same page edits one to three
   default check-in questions (200 characters each). Optionally enable Gemini
   draft assistance and review summaries independently in Settings. The existing
   Gemini credentials, models, budgets, usage logs, token limits, and staff cooldowns
   apply; no separate AI environment configuration is introduced.
5. Enable Scout Operations, and enable automatic logging when capture scope is ready.
   The readiness panel uses the running bot's heartbeat to show destination posting/
   history permissions, audit-log access, member/message/moderation/voice event
   subscriptions, message-content capture, and configured scope. Give the bot
   **View Audit Log**, **View Channel**, **Send Messages**, **Embed Links**, and
   **Read Message History** in the destinations/capture channels. Notification
   roles must be mentionable or the bot must have the appropriate mention permission.
   Keep the existing privileged Members and Message Content intents enabled in
   Discord's developer portal. A configured intent flag does not independently
   prove that Discord has approved that privileged intent. The panel also shows
   buffered-message count and last observation time, and flags an outdated bot
   renderer or form implementation.

The existing configured guild and Discord login connection are reused. Live
Discord membership/roles are checked for Scout routes and submissions; verification
failure denies access. Discord command capabilities use current mapped roles,
explicit direct grants/overrides, and account restrictions without requiring a
Garden login. Role removal immediately removes role-derived access and Scout
writing/response eligibility. The existing password emergency Owner/Administrator
can configure and review; Scout authorship and check-in responses require a linked
Discord identity. Scout-only users land on Scouts without receiving access to
unrelated Garden/Admin pages.

| Capability under Scout Operations | What it permits |
| --- | --- |
| `scouts.activity.view` | Shared manual activity, redacted reports, escalations |
| `scouts.activity.create` | Create activity, edit owned manual entries, escalate, and update own workflow statuses (current Scout eligibility required) |
| `scouts.activity.review` | Inspect retained revisions of records the viewer can read |
| `scouts.activity.status.manage` | Change other staff activity/help-request statuses; shared read access is also required |
| `scouts.activity.void` | Void mistaken manual entries with a reason; retain history |
| `scouts.moderation.view` | Read automatic actions and captured evidence |
| `scouts.reports.handle` | Add a required outcome and mark a member report Handled |
| `scouts.reports.identity.view` | Read reporter identity and explanation **only in the dashboard** |
| `scouts.checkins.respond` | Respond to a requested check-in and read own answers (current Scout eligibility required) |
| `scouts.checkins.request` | Request, cancel, and manually nudge; view delivery/completion status |
| `scouts.checkins.view_all` | Read all check-in answers in the dashboard |
| `scouts.ai.use` | Request previews within existing content permissions |
| `scouts.settings.manage` | Configure Scout Operations and retry definite delivery failures |

The Scout preset includes activity view/create, moderation view, report handling,
and check-in response. It excludes reporter identity, check-in requesting/all-answer
reading, AI, voiding, revision review, settings, and Access administration. Protected
Owner and Administrator roles receive all new capabilities through an additive
RBAC migration; existing custom roles and other presets are unchanged. Reading
shared content and changing it are separate checks; give both relevant capabilities
when staff need both. Requesting check-ins **never** grants answer access.

### Short record references

Scout records display short sequential references such as **#1**, **#24**, and
**#1034** throughout Discord, commands, The Garden, and Gemini source citations.
References are scoped to the server and stay **1–4 characters** long. Numbers run
from 1 through 9999, then continue with sequential four-character codes beginning
at A000; references are never recycled or made by truncating a random hash.

An additive migration labels existing records in creation order without changing
their stored identities, relationships, protected submissions, revisions, or
delivery receipts. Old record URLs and persistent Discord buttons still work;
old Garden URLs redirect to the short reference. Record lookup continues to enforce
membership, capabilities, ownership, and server isolation. A short reference grants
no additional access. The established self-hosted deployment snapshot protects the
database before this migration runs.

### Discord and dashboard workflows

- `/scout log`: choose rule reminder, de-escalation, message removal, timeout,
  concern, or other; the private form asks what happened/action taken and optional
  outcome/evidence, using the questions configured in Forms. Optional command
  options are `type`, native Discord `member` and `channel` pickers, `when`,
  `follow_up_to`, and `message_link`. `follow_up_to` autocompletes recent entries
  by short number, type, and summary; type to search. `message_link` explains
  Discord’s **Copy Message Link** action. No related record is required for a
  standalone manual entry. The `channel` option describes where the incident
  happened; manual entries post to the **shared staff activity channel** configured
  in Scouts Settings. The command displays that destination before opening the form.
  Channel cards include involved members, incident time, evidence, action, and outcome;
  full text remains in The Garden if the compact card shortens a long entry.
  The dashboard exposes the same optional fields, a searchable follow-up selector,
  and clear saved/queued delivery feedback. **Log Scout Activity** on a message
  is the shortest path when logging a particular conversation.
- Related references accept a Scout record ID (with or without `#`), a Garden
  record URL, or a Discord message link from the current server. Links to existing
  Scout channel cards resolve through their stored delivery receipt to the correct
  record. Ordinary message links are saved as evidence, without requiring an
  existing Scout record or fetching surrounding/private message content. External
  evidence links can be entered in Evidence links. Cross-server related message
  links are rejected, and linked records still require their normal read permission.
  Private check-ins cannot be linked into shared activity. References are checked
  before opening a command form and again when saving. Failed saves preserve the
  private draft behind **Review draft**; linked drafts also offer **Save as a new
  entry**. In the dashboard, correct the selection or choose **New standalone entry**.
  Retries reuse the original submission ID. Outcome, report, and check-in Discord
  forms also preserve failed drafts without echoing private answers into replies.
- `/scout activity [scout] [days]`: private paginated history, default 30 days;
  standalone manual totals exclude voided entries and linked follow-ups. Confirmed
  audit totals appear only with moderation-view permission and represent audit
  counts, not staffing scores. Member submissions never become Scout activity.
- `/scout edit <record>`: edit an owned manual entry that has not been voided with revision history.
  The record picker autocompletes only the author’s non-void manual entries and
  also accepts a copied Scout card or Garden record link.
  Dashboard editing uses a version check to prevent silently overwriting concurrent
  edits. Authorized staff may void a mistaken manual record with a reason.
- **Log Scout Activity** message action: prefill context and the selected message's
  evidence link. Existing AI/rule-card message actions remain registered.
- **Report to Staff** message action: available to current server members who can
  access the selected message. Choose a category and write an explanation; only
  that message's snapshot, attachment references, IDs, timestamps, and jump link
  are collected, without surrounding conversation. There is no general `/report`.
- Reports are saved transactionally before notification is queued. Staff cards show
  **New/Handled**, category, reported-message context, and authorized **Add follow-up**,
  **Ask for help**, **Mark Handled**, and **View Dashboard** controls. An outcome is
  required to mark Handled; the handler, timestamp, and history are retained.
  Adding activity/escalating leaves the report New. Repeat submissions by one
  reporter about one message within five minutes return the existing report.
- `/scout escalate [follow_up_to]`: select a recent entry or leave blank to
  start a new concern, then explain the help needed. Equivalent dashboard/card
  controls create a linked **Open** help request and notify higher-staff roles in
  the shared activity channel. The optional reference accepts the same IDs and
  links as `/scout log`; ordinary message links become evidence for a new concern.
  Review these in **Scouts → Help requests**. Status changes do not assign staff
  or automatically close a linked report or activity.
- `/scout checkin request <recipients> [deadline] [questions]`: specify one/multiple
  Scout IDs separated by spaces/commas, or `all`. Optional deadlines use an ISO
  timestamp with timezone; custom questions are separated by `|`. Preview the
  complete attached recipient list before confirming. The dashboard offers the
  same preview/send flow with named Scout checkboxes and search, newline-separated
  questions, and a UTC deadline picker.
  Each recipient is revalidated at confirmation and delivery. Requests are limited
  to 500 recipients per batch; each has independent delivery and response status.
- DMs carry persistent **Respond to Check-in** controls. Forms acknowledge receipt
  without repeating answers in Discord. The recipient can read their own answers
  in The Garden; other readers require `scouts.checkins.view_all`. Requesters see
  status only. Cancel or manually nudge pending requests in the dashboard; overdue
  pending requests remain visible. There is no recurring schedule/automatic nudge.
  Closed DMs create a visible failure without a public fallback. Cancelled requests
  not yet delivered do not send a new DM.

Reporter identity and written explanation live in a separate protected table and
are never included in Discord cards, commands, delivery jobs, shared searches,
revisions, general audit events, exports, or Gemini inputs. Check-in answers are
also stored separately; public record/revision/delivery payloads contain only
status and questions. Dashboard Scout responses use `private, no-store` headers.
Database administrators and backup operators retain direct database access; these
are application permission boundaries, not encryption of SQLite backups.

### Activity and help-request statuses

The old **Active** value only meant a record had not been voided; it never meant
someone was working on it. Activity now starts **Logged**: saved, with no follow-up
flagged. Open an entry in the dashboard and use **Change status**:

- Activity: **Logged**, **Needs follow-up**, **In progress**, **Resolved**.
- Help requests: **Open**, **In progress**, **Resolved**, **Cancelled**. Closed
  requests can be reopened by choosing Open. The overview shows help requests
  that still need attention; the dedicated Help requests section includes closed
  history, status filtering, search, date range, and pagination.
- Automatic Discord actions: **Recorded**. These are evidence records rather than
  open tasks, so they do not have editable workflow statuses. Action titles use
  readable labels such as **Message deleted**.

Scouts can change statuses on their own activity/help requests. Managing someone
else's status requires the separate **Manage activity statuses** capability plus
shared activity read access. Owners/Administrators receive that capability through
an additive, idempotent RBAC migration; custom roles require an explicit Access
grant. Revision-review permission alone does not grant status editing.

An optional update note, actor, timestamp, and previous/new status are retained.
Every actual change creates a revision and queues an update to the existing Discord
card without another role ping. Duplicate saves do not create duplicate revisions.
Concurrent changes require reloading before saving, and failed validation preserves
the note. Voiding a mistaken activity remains a separate permission/action with
retained history; voided entries cannot be reopened through the status selector.
Status changes do not edit captured evidence, change linked records, alter report
outcomes, or affect check-in responses. Existing Active/Escalated records display
and filter as Logged/Open without rewriting their original evidence or revisions.

### Automatic evidence and capture limitations

Automatic Scout records and channel cards require a Discord audit entry whose
acting moderator is a verified human holding a configured **Scout eligibility
role**. This applies to deletions, bulk deletions, timeouts, and moderator voice
moves/disconnections. Administrator status, the affected member's roles, or the
deleted message author's roles do not substitute for the acting Scout's role.
Non-Scout moderators, bots (including bots with a Scout role), self-deletions,
ordinary voice movement, automatic timeout expiry, and unverifiable actors do not
produce Scout records/cards. There is no fallback to broad moderation logging.

The persistent message/edit buffer runs independently of AI archives and never
captures DMs. Raw deletions and timeout changes are held in a separate, restart-safe
correlation buffer for at most five minutes of normal worker operation, without
creating Scout records, revisions, channel posts, or AI sources. This buffer retains
available deletion snapshots while audit evidence arrives and is pruned by the
worker. The ordinary rolling message buffer still uses the configured retention.
Deletion events use the persistent rolling buffer first and Discord’s cached
pre-deletion message as a fallback. A settled batch is attached to a confirmed
Scout audit record only when channel, timing, and the exact count delta match,
with matching authors required for individual deletions and no competing audit
candidate. Incrementing grouped entries append new context without duplicating
messages or producing extra activity records. Consumed events cannot be reused.

Discord deletion audit entries omit exact message IDs. This matching is therefore
labelled **correlated context**, separately from the confirmed Scout actor; it is
not proof of an exact message association. Ambiguous/incomplete batches stay
unattached. Text not observed while capture was enabled cannot be recovered.
Cards show captured text when available and refresh after reconciliation; full
text and earlier captured edits remain in the dashboard. Unmatched entries say
that no matching text was captured instead of displaying a wall of technical copy.
Attachment URLs/names are references and can expire; files are not archived.
Changing buffer retention/pruning never expires finalized evidence.

Audit entries identify only the actor supplied by Discord. Bot reasons naming a
human never create human attribution. Role snapshots reflect roles observed when
attribution was captured and include that observation timestamp. Concurrent/delayed
or incomplete deletion evidence stays **unattributed/uncertain** in temporary
correlation storage rather than entering the Scout feed. Grouped voice entries may
lack exact affected member IDs. Gateway events never contribute to Scout totals.
Only confirmed Scout audit records appear in System Actions and AI review sources.
Pre-fix unconfirmed/non-Scout records and receipts are preserved for historical
review through existing direct links, but excluded from the active feed and AI;
their pending channel deliveries are cancelled before sending. Already-posted
Discord cards are not automatically deleted. See the
[Discord audit-log merging rules](https://docs.discord.com/developers/resources/audit-log)
and [raw deletion event limitations](https://discordpy.readthedocs.io/en/stable/api.html#discord.on_raw_message_delete).

A persisted checkpoint, overlapping audit polls, and refreshes of recent grouped
entries reconcile delays, restarts, and increasing counts. Discord retains audit
logs for 45 days; offline periods longer than that cannot be recovered from Discord.
Recent grouped-entry refresh is bounded (100 tracked entries / 300 fetched entries
per cycle). Original evidence and appended observations/revisions remain available;
manual edits/voiding never replace automatic evidence. Attach context, a correction,
or an escalation as a linked manual follow-up instead of repeating the action.

### Gemini and delivery recovery

Gemini activity drafts and review summaries in The Garden require explicit acceptance
through an editable save form. Failures preserve the original draft and never prevent ordinary
activity/report/check-in workflows. Review summaries select one Scout/date range
and cite record IDs; they use bounded samples (up to 25 records per permitted kind),
not an assertion that missing records mean inactivity. System evidence requires
moderation-view access. Check-in answers enter summaries only when the viewer can
read those answers. Stored reporter details and member-written report explanations
are excluded even for identity-authorized viewers. Scout previews suppress prompt and
response content logging even if global AI content logging is enabled; aggregate
usage and costs are still recorded. Treat AI output as a draft.

**Discord conversation summaries:** `/scout log` uses the incident channel (the
current channel by default). Right-click **Apps → Log Scout Activity** to anchor
the draft to a specific message. A `message_link` selects its channel when no
channel override was supplied. An explicit channel/link mismatch skips the AI
draft; the manual form remains available. Without a message, the command time is
used. For an earlier `when`, provide a full ISO date/time with timezone or a
Discord timestamp; ambiguous times such as “3:30am” skip AI instead of guessing.
The bot sends a private **Write your log** button immediately, then offers
**Use summary** / **Write your own**. Using the summary prefills the configured
“What happened” question; Scouts still enter their own action and outcome.
Nothing is published until they submit the ordinary activity form. Opening the
manual form while Gemini runs keeps that draft. Provider failures, timeouts,
cooldowns, and budget limits never block manual logging.

Configure **Scouts → Settings → Conversation summaries in Discord**. The default
window is 10 minutes before/after the anchor (configurable 1–30), ending at the
current time. Requests use at most 80 nearby human messages / 14,000 text
characters, with up to 1,200 characters per message. The preview labels limited
samples and links supporting source messages. It uses the existing default
Gemini model and shared AI budgets/cooldowns; the separate advanced-model toggle
uses `AI_MODEL_ADVANCED` only if `AI_ENABLE_ADVANCED_MODEL` is enabled, otherwise
falling back to the default. New installations start with conversation summaries
off. Existing settings without the new key inherit their `ai_drafts` opt-in.

Only the exact, currently visible server channel/thread is queried. Current
Scout capability, server membership, channel history access, and private thread
membership are checked before generation, after generation, and on acceptance.
The existing message archive is used only while enabled and tracking that channel,
within retention; deleted, bot/webhook, and later-edited messages are excluded.
If unavailable, the explicitly scoped Scout capture buffer can be used only by
Scouts with `scouts.moderation.view`, because it may contain deleted text.
Scout and message-archive channel exclusions, excluded Scout categories, and
staff logging destinations take precedence, including parent-channel exclusions.
The context setting enables this limited assistant for members with
`scouts.activity.create`; general Scout AI tools still require `scouts.ai.use`.
This workflow does not grant general `/context` search access.
It never backfills Discord history, joins sibling threads, reads attachments, or
uses protected reports or check-in answers. Message/name text is untrusted input;
obvious credentials are redacted and prompt/response content logging is disabled.

Saving an accepted draft retains the source message links, captured timeframe,
message count, model, caveats, and accepting Scout in the activity's context panel
and revision history. Raw surrounding messages are not copied into the activity.
The Scout's edited summary remains ordinary activity text; AI context does not
assert a confirmed moderation action or fill in an action/outcome. Manual revisions
retain this provenance. Discord activity cards label accepted context Gemini-assisted.

Every workflow save queues a durable outbox job in the same transaction. Jobs have
permanent receipt markers and distinct pending/sending/sent/failed/uncertain states;
report/check-in workflow status is separate. Persistent channel and DM controls
restore after restart. Definite permission/closed-DM failures can be retried from
**Scouts → Settings** after correcting the cause. Verified missing cards may be
recreated; ordinary edits update their existing card without repeated role pings.

Staff form confirmations identify the saved record and channel and offer a private
**Check delivery** button plus a Garden link when the public dashboard URL is
configured. Status distinguishes queued, posting, posted (with message link),
failed, and uncertain delivery; a queued confirmation does not claim the card was
already posted. The saved record remains available if delivery fails. Checking
status revalidates current membership and read permission. The dedicated delivery
worker checks the queue every two seconds, independently of audit-history catch-up;
pending activity/report/escalation posts take priority over bulk check-in DMs.

Scout Discord cards use purple (`#9B59B6`), tightly spaced bullets, plain-language
action titles, and readable member/channel mentions without notification pings.
Automatic cards omit empty reasons, the meaningless Active status, raw audit field
names, and repeated attribution boilerplate. Missing deletion text is summarized
as **Deleted text: Not captured**; supporting identifiers and capture limitations
remain in The Garden. The footer shows the short record reference and timestamp,
plus a meaningful workflow status when applicable. Delivery receipts remain in the
title link's URL fragment instead of displaying a long delivery hash; recovery also
recognizes older cards whose receipt is in the footer.

When the updated bot starts, it queues a quiet visual refresh of up to 100 recent
delivered channel cards per enabled server. Refreshes edit existing cards without
role pings, new activity/revisions, or new messages; a removed card is not reposted.
Previously published unconfirmed cards can be restyled in place as **Historical
evidence**, without becoming confirmed Scout activity or re-entering the active feed.
Pending, uncertain, or failed deliveries retain their existing recovery workflow.
New submissions take priority over visual refreshes. Check-in DMs are excluded
from this channel-card refresh. Scouts Settings shows whether the connected bot is
running the compact-purple notification format; an older worker heartbeat displays
an update-required notice. Changing the code or updating only the dashboard does
not change a still-running older bot process: deploy/restart the self-hosted bot
through the established `bebotdeploy` workflow and verify the running release.

Interrupted or ambiguous sends are reconciled against message-history receipt
markers, never blindly resent. Later revisions wait behind an uncertain earlier
send to prevent duplicates. Reconciliation scans up to 2,000 messages from the
attempt boundary and retries reconciliation at most once a minute. If history is
unavailable, the marker was removed, or the search window is insufficient, the job
stays uncertain for staff review; the Retry control deliberately does not requeue
it. Pending work pauses while the feature is disabled. Check delivery status before
resubmitting a record after a connection error.

### Dashboard asset updates

All dashboard CSS, JavaScript, and bundled brand-image URLs include a fingerprint
of their file contents. Styles and scripts load in the page head, including
Event Drops, Events, Message Studio, Visual Studio, feature settings, Knowledge,
BROfiles, and Scouts. Deploying changed assets automatically changes those URLs,
so browser/Cloudflare caches cannot reuse older assets with newer markup. This fixes the plain-link rows and unstyled tabs caused by an older
cached `scouts.css`. No manual cache purge or browser hard refresh is required
after the updated template is deployed. Asset URLs stay on the current origin
when The Garden sits behind a TLS reverse proxy. BRO Directory search uses an
external script allowed by the security policy, and hidden filtered rows/controls
stay hidden even when component CSS sets their display mode. See
[dashboard asset and UI audit](docs/dashboard-ui-verification.md) for coverage.

### Validation and pilot

See [Scout UX audit](docs/scout-ux-audit.md) for the workflow review and validation
coverage. Run `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v`. Scout tests cover independent
permissions, role/account removal, guild isolation, reporter privacy, check-in
answer privacy, concurrent duplicate submissions, ownership/revisions/voiding,
outcomes, cooldowns, buffered edits/retention, delayed/grouped audits, timeout
expiry, bot attribution, persistent controls, partial DM failure, delivery receipts,
and uncertain-send recovery.

Before production activation, take the established deployment backup (an additional
verified off-host copy is recommended for migration recovery). Use the established
`bebotdeploy --check` / `bebotdeploy` workflow when deployment is authorized and
require **BOT DEPLOY VERIFIED**. Startup synchronizes `/scout` and both message
context actions. Configure through The Garden and run a controlled pilot: selected
message deletion and bulk deletion, timeout/expiry, moderator/voluntary voice
movement, member report, follow-up, escalation, private check-in, closed DM,
restart/control recovery, and an optional Gemini preview. Verify the live cards,
capability-restricted pages, intent/permission readiness, worker heartbeat, and
post-ready logs. Local tests/browser previews do not prove production behavior.
