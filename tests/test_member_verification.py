import asyncio
import re
from collections import deque
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from fastapi.testclient import TestClient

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
        form = verification.model_dump(exclude={"guide", "enabled"})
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
    assert "already verified" in run_verify(server)
    assert server.events.count("welcome") == 1


def test_verify_retries_partial_role_and_welcome_without_repeating_completed_work(server):
    server.fail.extend(["remove", "welcome"])
    with pytest.raises(command.VerificationError, match="Role changes did not finish"):
        run_verify(server)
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


def test_verify_does_not_announce_existing_verified_members(server):
    server.target.roles = [server.verified]
    assert "already has the configured access" in run_verify(server)
    assert server.events == []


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
