"""Read-only, guild-scoped counts for the Overview shortcuts."""

from datetime import datetime, timedelta
import logging
import sqlite3

from dashboard.db import find_database_path, readonly_connection, table_names
from dashboard.streaks_manager import configured_guild_id, streak_timezone


logger = logging.getLogger(__name__)


def overview_metrics(permissions: set[str]) -> tuple[dict[str, int | None], bool | None]:
    guild = configured_guild_id()
    yesterday = datetime.now(streak_timezone()).date() - timedelta(days=1)
    queries = {
        "streaks.view": (
            {"member_streaks"},
            """SELECT COUNT(*) FROM member_streaks
               WHERE guild_id=? AND current_streak>0 AND date(last_qualified_date)>=?""",
            (guild, yesterday.isoformat()),
        ),
        "automations.view": (
            {"automation_runs", "automation_rules"},
            """SELECT COUNT(*) FROM automation_runs r JOIN automation_rules a ON a.id=r.rule_id
               WHERE a.guild_id=? AND r.started_at>=unixepoch('now','-1 day')""",
            (guild,),
        ),
        "verification.manage": (
            {"verification_runs"},
            "SELECT COUNT(*) FROM verification_runs WHERE guild_id=? AND welcome_message IS NULL",
            (guild,),
        ),
        "reminders.view": (
            {"reminder_items"},
            "SELECT COUNT(*) FROM reminder_items WHERE guild_id=? AND status='upcoming'",
            (guild,),
        ),
    }
    counts: dict[str, int | None] = dict.fromkeys(permissions & queries.keys())
    heartbeat = None
    if not guild:
        return counts, heartbeat
    try:
        with readonly_connection(find_database_path()) as db:
            available = table_names(db)
            if "streak_runtime_state" in available:
                row = db.execute(
                    """SELECT unixepoch('now') - unixepoch(last_heartbeat_at) BETWEEN 0 AND 180
                       FROM streak_runtime_state WHERE guild_id=?""", (guild,),
                ).fetchone()
                heartbeat = bool(row[0]) if row and row[0] is not None else None
            for key in counts:
                tables, query, parameters = queries[key]
                if not tables <= available:
                    continue
                try:
                    counts[key] = db.execute(query, parameters).fetchone()[0]
                except sqlite3.Error:
                    logger.warning("Dashboard count unavailable for %s", key, exc_info=True)
    except (OSError, sqlite3.Error):
        logger.warning("Overview database unavailable", exc_info=True)
    return counts, heartbeat
