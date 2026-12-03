import asyncio
import re
import sqlite3
from collections import deque
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from cogs import member_verification as command
from dashboard.app import app
from utils import member_verification as store
from utils.discord_metadata import save_discord_metadata_snapshot


GUILD = "990000000000000000"
STAFF = "990000000000000001"
VERIFIED = "990000000000000002"
PENDING = "990000000000000003"
WELCOME_ROLE = "990000000000000004"
CATEGORY = "990000000000000005"
TICKET = "990000000000000006"
ARRIVALS = "990000000000000007"
RULES = "990000000000000008"
FORUM = "990000000000000009"


def guide_file(format_name):
    output = BytesIO()
    with Image.new("RGB", (6, 5), "blue") as first, Image.new("RGB", (6, 5), "green") as second:
        options = {"save_all": True, "append_images": [second], "duration": 100} if format_name == "GIF" else {}
        first.save(output, format_name, **options)
    return output.getvalue()


@pytest.fixture
def verification(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "verification.db"))
    monkeypatch.setenv("GUILD_ID", GUILD)
    store.initialize()
    save_discord_metadata_snapshot(
        guild_id=GUILD, guild_name="Test Guild",
        roles=[{"id": role, "name": name} for role, name in (
            (STAFF, "Scouts - Staff"), (VERIFIED, "Verified"), (PENDING, "Pending Verify"), (WELCOME_ROLE, "Welcome Hug"),
        )],
        categories=[{"id": CATEGORY, "name": "Verification Tickets"}],
        channels=[
            {"id": TICKET, "name": "ticket", "type": "text", "parent_id": CATEGORY},
            {"id": ARRIVALS, "name": "arrivals", "type": "text"},
            {"id": RULES, "name": "rules", "type": "text"},
            {"id": FORUM, "name": "server-guides", "type": "forum"},
        ],
        emojis=[{"id": "990000000000000011", "name": "welcome_wave", "available": True, "animated": True}],
    )
    return store.VerificationConfig(
        enabled=True, staff_roles=[STAFF], ticket_categories=[CATEGORY], guide_color="#9a56d1",
        add_roles=[VERIFIED], remove_roles=[PENDING], welcome_channel=ARRIVALS, welcome_role=WELCOME_ROLE,
        guide=[{"channel": RULES, "description": "Read the rules"}, {"channel": FORUM, "description": "Browse the guides"}],
    )


def test_garden_save_validation_csrf_and_stale_revision(verification, monkeypatch):
    for name, value in {
        "DASHBOARD_ENABLED": "true", "DASHBOARD_USERNAME": "owner", "DASHBOARD_PASSWORD": "verification-password",
        "DASHBOARD_SECRET_KEY": "verification-test-session", "DASHBOARD_AUTH_MODE": "password",
        "DASHBOARD_PUBLIC_URL": "", "ENABLED_MODULES": "member_verification",
    }.items():
        monkeypatch.setenv(name, value)
    url = "/operations/verification"
    with TestClient(app) as client:
        assert client.get(url, follow_redirects=False).status_code == 303
        page = client.get("/login")
        csrf = re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
        assert client.post("/login", data={"username": "owner", "password": "verification-password", "csrf": csrf}).status_code == 200
        page = client.get(url)
        assert "member_verification.js?v=" in page.text
        assert "welcome_wave" in page.text
        assert page.headers["cache-control"] == "private, no-store"
        form = verification.model_dump(exclude={"guide", "enabled", "guide_image_id"})
        form.update(
            csrf=re.search(r'name="csrf" value="([^"]+)"', page.text)[1], revision="0", enabled="on",
            guide_channel=[FORUM, RULES], guide_description=["Browse the guides", "Read the rules"],
        )
        assert client.post(url, data={**form, "csrf": "invalid"}).status_code == 400
        response = client.post(url, data={**form, "welcome_message": "Hello {user}"})
        assert response.status_code == 422
        assert "Place {welcome_role}" in response.text
        response = client.post(url, data={**form, "welcome_channel": TICKET})
        assert response.status_code == 422
        assert "outside the verification ticket categories" in response.text
        response = client.post(url, data={**form, "guide_color": "invalid"})
        assert response.status_code == 422
        assert "six-digit hex color" in response.text
        response = client.post(url, data=form)
        assert response.status_code == 200
        assert "Verification settings saved" in response.text
        revision, saved = store.load_settings(GUILD)
        assert revision == 1 and saved.enabled
        assert saved.guide_color == "#9a56d1"
        assert [row.channel for row in saved.guide] == [FORUM, RULES]
        assert client.post(url, data=form).status_code == 409
        assert client.post(url, data={**form, "revision": "1", "enabled": "off"}).status_code == 200
        assert not store.load_settings(GUILD)[1].enabled
        assert [row["enabled"] for row in store.settings_history(GUILD)] == [0, 1]


def test_garden_embed_image_upload_replace_and_remove(verification, monkeypatch):
    for name, value in {
        "DASHBOARD_ENABLED": "true", "DASHBOARD_USERNAME": "owner", "DASHBOARD_PASSWORD": "verification-password",
        "DASHBOARD_SECRET_KEY": "verification-test-session", "DASHBOARD_AUTH_MODE": "password",
        "DASHBOARD_PUBLIC_URL": "", "ENABLED_MODULES": "member_verification",
    }.items():
        monkeypatch.setenv(name, value)
    url = "/operations/verification"
    with TestClient(app) as client:
        login_page = client.get("/login")
        csrf = re.search(r'name="csrf" value="([^\"]+)"', login_page.text)[1]
        assert client.post("/login", data={"username": "owner", "password": "verification-password", "csrf": csrf}).status_code == 200
        page = client.get(url)
        form = {
            "csrf": re.search(r'name="csrf" value="([^\"]+)"', page.text)[1],
            "revision": "0", "guide_heading": "Image test", "ticket_message": "Approved {user}",
            "welcome_message": "Welcome {user}, {welcome_role}!",
        }
        gif = guide_file("GIF")
        files = {"guide_image": ("hello.gif", gif, "image/gif")}
        assert client.post(url, data={**form, "csrf": "invalid"}, files=files).status_code == 400
        bad_upload = client.post(url, data=form, files={"guide_image": ("fake.png", b"<html>", "image/png")})
        assert bad_upload.status_code == 422 and "readable PNG, GIF, or JPEG" in bad_upload.text
        assert store.load_settings(GUILD)[0] == 0
        assert client.post(url, data=form, files=files).status_code == 200
        _, saved = store.load_settings(GUILD)
        image_path = f"{url}/image/{saved.guide_image_id}"
        image = client.get(image_path)
        assert image.content == gif
        assert image.headers["content-type"] == "image/gif"
        assert image.headers["cache-control"] == "private, no-store"
        assert image.headers["x-content-type-options"] == "nosniff"
        assert store.load_guide_image("another-guild", saved.guide_image_id) is None
        with TestClient(app) as guest:
            assert guest.get(image_path, follow_redirects=False).status_code == 303

        png = guide_file("PNG")
        stale = client.post(url, data=form, files={"guide_image": ("replace.png", png, "image/png")})
        assert stale.status_code == 409
        assert store.load_settings(GUILD)[1].guide_image_id == saved.guide_image_id
        assert client.post(url, data={**form, "revision": "1"}, files={"guide_image": ("replace.png", png, "image/png")}).status_code == 200
        assert store.load_settings(GUILD)[1].guide_image_id != saved.guide_image_id
        assert client.post(url, data={**form, "revision": "2", "remove_guide_image": "on"}).status_code == 200
        assert store.load_settings(GUILD)[1].guide_image_id is None
        assert client.get(image_path).content == gif


class Role:
    def __init__(self, id, position, name, *, mentionable=False):
        self.id = int(id)
        self.position = position
        self.name = name
        self.mention = f"<@&{self.id}>"
        self.mentionable = mentionable
        self.managed = False
        self.permissions = discord.Permissions.none()

    def __ge__(self, other):
        return self.position >= other.position

    def is_default(self):
        return False


class Channel:
    def __init__(self, id, category, permissions, send):
        self.id = int(id)
        self.category_id = int(category) if category else None
        self.permissions = permissions
        self.send = send

    def permissions_for(self, member):
        return self.permissions


def http_error():
    return discord.HTTPException(SimpleNamespace(status=500, reason="Test error"), "failed")


@pytest.fixture
def server(verification, monkeypatch):
    store.save_settings(GUILD, 0, verification, "owner")
    monkeypatch.setattr(command.discord, "TextChannel", Channel)
    staff, verified, pending, welcome_role, bot_role = (
        Role(STAFF, 10, "Scouts"), Role(VERIFIED, 2, "Verified"), Role(PENDING, 1, "Pending"),
        Role(WELCOME_ROLE, 3, "Welcome Hug"), Role("990000000000000020", 20, "BroEdenBot"),
    )
    actor = SimpleNamespace(id=1, bot=False, pending=False, roles=[staff], top_role=staff, mention="<@1>")
    target = SimpleNamespace(
        id=2, bot=False, pending=False, roles=[pending], top_role=pending, mention="<@2>",
        joined_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    bot = SimpleNamespace(id=3, top_role=bot_role, guild_permissions=discord.Permissions(manage_roles=True))
    events = []
    seen = {}
    fail = deque()

    async def add(role, *, reason):
        events.append("grant")
        target.roles.append(role)

    async def remove(role, *, reason):
        events.append("remove")
        if fail and fail[0] == "remove":
            fail.popleft()
            raise http_error()
        target.roles.remove(role)

    def send_message(kind):
        async def send(content, **kwargs):
            events.append(kind)
            seen[kind] = (content, kwargs)
            if fail and fail[0] == kind:
                fail.popleft()
                raise http_error()
            channel = SimpleNamespace(id=int(TICKET if kind == "ticket" else ARRIVALS))
            return SimpleNamespace(id=len(events), channel=channel, jump_url="https://discord.com/channels/1/2/3")
        return send

    permissions = discord.Permissions(
        view_channel=True, send_messages=True, embed_links=True, mention_everyone=True,
    )
    target.add_roles, target.remove_roles = add, remove
    ticket = Channel(TICKET, CATEGORY, permissions, send_message("ticket"))
    arrivals = Channel(ARRIVALS, None, permissions, send_message("welcome"))
    members = {actor.id: actor, target.id: target, bot.id: bot}
    guild = SimpleNamespace(
        id=int(GUILD), owner_id=99, get_channel=lambda id: id if str(id) in {RULES, FORUM} else None,
        fetch_channel=AsyncMock(return_value=arrivals), fetch_member=AsyncMock(side_effect=members.__getitem__),
        fetch_roles=AsyncMock(return_value=[staff, verified, pending, welcome_role, bot_role]),
    )
    interaction = SimpleNamespace(channel=ticket, user=actor, client=SimpleNamespace(user=bot))
    return SimpleNamespace(
        actor=actor, target=target, guild=guild, interaction=interaction, events=events, seen=seen, fail=fail,
        verified=verified, pending=pending, welcome_role=welcome_role, permissions=permissions,
    )


def run_verify(server, cog=None):
    return asyncio.run((cog or command.MemberVerification()).run(server.interaction, server.guild, server.target.id))


def test_verify_uses_ordered_steps_and_allows_only_intended_notifications(server):
    assert "posted the welcome" in run_verify(server)
    assert server.events == ["ticket", "grant", "remove", "welcome"]
    assert server.seen["ticket"][1]["allowed_mentions"].to_dict() == {"users": [2], "parse": []}
    content, kwargs = server.seen["welcome"]
    assert f"<@&{WELCOME_ROLE}>" in content and "<@2>" in content
    assert kwargs["allowed_mentions"].to_dict() == {"users": [2], "roles": [int(WELCOME_ROLE)], "parse": []}
    assert kwargs["embed"].description.splitlines() == [
        f"• <#{RULES}> — Read the rules", f"• <#{FORUM}> — Browse the guides",
    ]
    assert kwargs["embed"].colour.value == 0x9A56D1
    assert kwargs["file"] is discord.utils.MISSING
    first_nonces = [server.seen[step][1]["nonce"] for step in ("ticket", "welcome")]
    server.interaction.channel.id += 30
    assert "posted the welcome" in run_verify(server)
    assert server.events == ["ticket", "grant", "remove", "welcome", "ticket", "welcome"]
    assert all(server.seen[step][1]["nonce"] != nonce for step, nonce in zip(("ticket", "welcome"), first_nonces))


@pytest.mark.parametrize("format_name,extension", [("PNG", "png"), ("GIF", "gif"), ("JPEG", "jpg")])
def test_verify_sends_optional_image_as_embed_thumbnail(server, format_name, extension):
    data = guide_file(format_name)
    revision, settings = store.load_settings(GUILD)
    store.save_settings(GUILD, revision, settings, "owner", image=store.validate_guide_image(data))
    with pytest.raises(command.VerificationError, match="Attach Files"):
        run_verify(server)
    assert server.events == []
    server.permissions.attach_files = True
    assert "posted the welcome" in run_verify(server)
    kwargs = server.seen["welcome"][1]
    file = kwargs["file"]
    try:
        assert file.filename == f"getting-started.{extension}"
        assert file.fp.read() == data
        embed = kwargs["embed"].to_dict()
        assert embed["thumbnail"]["url"] == f"attachment://getting-started.{extension}"
        assert "image" not in embed
    finally:
        file.close()


def test_verify_retries_partial_role_and_welcome_without_repeating_completed_work(server):
    server.fail.extend(["remove", "welcome"])
    with pytest.raises(command.VerificationError, match="Role changes did not finish"):
        run_verify(server)
    ticket_id = server.interaction.channel.id
    server.interaction.channel.id += 30
    with pytest.raises(command.VerificationError, match="original ticket"):
        run_verify(server)
    server.interaction.channel.id = ticket_id
    with pytest.raises(command.VerificationError, match="could not post the welcome"):
        run_verify(server)
    failed_nonce = server.seen["welcome"][1]["nonce"]
    assert "posted the welcome" in run_verify(server)
    assert server.events == ["ticket", "grant", "remove", "remove", "welcome", "welcome"]
    assert server.seen["welcome"][1]["nonce"] == failed_nonce


def test_verify_preflights_pings_and_live_staff_permissions_before_mutation(server):
    server.permissions.mention_everyone = False
    with pytest.raises(command.VerificationError, match="cannot be pinged"):
        run_verify(server)
    server.actor.roles.clear()
    with pytest.raises(command.VerificationError, match="current Discord roles"):
        run_verify(server)
    assert server.events == []


def test_verify_posts_for_existing_verified_members_without_reapplying_roles(server):
    server.target.roles = [server.verified]
    assert "posted the welcome" in run_verify(server)
    assert server.events == ["ticket", "welcome"]


def test_repeat_verification_migrates_completed_and_pending_runs(tmp_path, monkeypatch):
    path = tmp_path / "legacy-verification.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE verification_runs (
                id INTEGER PRIMARY KEY, guild_id TEXT NOT NULL, member_id TEXT NOT NULL,
                joined_at TEXT NOT NULL, started_by TEXT NOT NULL, ticket_channel TEXT NOT NULL,
                ticket_message TEXT, roles_updated INTEGER NOT NULL DEFAULT 0, welcome_channel TEXT,
                welcome_message TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (guild_id, member_id, joined_at)
            );
            INSERT INTO verification_runs VALUES
                (7, 'guild', 'completed', 'joined', 'staff', 'ticket', '111', 1, 'arrivals', '222', 'yesterday'),
                (8, 'guild', 'pending', 'joined', 'staff', 'ticket', '333', 1, NULL, NULL, 'today');
        """)
    store.initialize()
    store.initialize()

    assert store.find_pending_run("guild", "completed", "joined") is None
    pending = store.find_pending_run("guild", "pending", "joined")
    assert (pending["id"], pending["ticket_message"], pending["roles_updated"]) == (8, "333", 1)
    repeat = store.start_run("guild", "completed", "joined", "staff", "new ticket")
    assert repeat["id"] > pending["id"]
    assert store.start_run("guild", "completed", "joined", "staff", "other ticket") is None
    store.record_welcome(repeat["id"], 444, 555)
    assert store.start_run("guild", "completed", "joined", "staff", "other ticket") is not None

    with sqlite3.connect(path) as db:
        history = db.execute(
            "SELECT id, ticket_message, welcome_message, updated_at FROM verification_runs WHERE id IN (7, 8) ORDER BY id"
        ).fetchall()
    assert history == [(7, "111", "222", "yesterday"), (8, "333", None, "today")]


def test_verify_rechecks_staff_roles_after_ticket_delivery(server):
    send = server.interaction.channel.send

    async def lose_staff_role(*args, **kwargs):
        message = await send(*args, **kwargs)
        server.actor.roles.clear()
        return message

    server.interaction.channel.send = lose_staff_role
    with pytest.raises(command.VerificationError, match="current Discord roles"):
        run_verify(server)
    assert server.events == ["ticket"]
