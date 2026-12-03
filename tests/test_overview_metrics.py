import sqlite3

from dashboard.overview import overview_metrics


def test_guild_metrics_and_heartbeat(tmp_path, monkeypatch):
    path = tmp_path / "metrics.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    monkeypatch.setenv("GUILD_ID", "123")
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE streak_runtime_state(guild_id, last_heartbeat_at);
            INSERT INTO streak_runtime_state VALUES ('123',datetime('now'));
            CREATE TABLE verification_runs(guild_id, welcome_message);
            INSERT INTO verification_runs VALUES ('123',NULL),('123','sent'),('999',NULL);
            CREATE TABLE automation_rules(id, guild_id);
            INSERT INTO automation_rules VALUES (1,'123'),(2,'999');
            CREATE TABLE automation_runs(rule_id, started_at);
            INSERT INTO automation_runs VALUES (1,unixepoch()),(1,0),(2,unixepoch());
            CREATE TABLE member_streaks(guild_id,current_streak,last_qualified_date);
            INSERT INTO member_streaks VALUES ('123',4,date('now')),('123',3,'2000-01-01');
        """)
        counts, heartbeat = overview_metrics({"verification.manage", "automations.view", "streaks.view", "reminders.view"})
        assert heartbeat is True
        assert counts == {"verification.manage": 1, "automations.view": 1, "streaks.view": 1, "reminders.view": None}
        db.execute("UPDATE streak_runtime_state SET last_heartbeat_at=datetime('now','-1 day')")
        db.execute("DELETE FROM verification_runs")
        db.commit()
    assert overview_metrics({"verification.manage"}) == ({"verification.manage": 0}, False)
