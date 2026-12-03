"""Configuration and delivery checkpoints for the staff verification workflow."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from io import BytesIO
from typing import Annotated, Optional

from PIL import Image, ImageSequence
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from utils.image_safety import check_image_dimensions
from utils.settings import get_setting, settings_database_path
from utils.sqlite import AutoClosingSQLiteConnection, configure_sync_connection

Snowflake = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{16,19}$")]
MAX_GUIDE_ROWS = 20
DEFAULT_GUIDE_COLOR = "#55c7e6"
MAX_GUIDE_IMAGE_MIB = 8
MAX_GUIDE_IMAGE_BYTES = MAX_GUIDE_IMAGE_MIB * 1024 * 1024
GUIDE_IMAGE_FORMATS = {"PNG": ("png", "image/png"), "GIF": ("gif", "image/gif"), "JPEG": ("jpg", "image/jpeg")}
IMAGE_ID_PATTERN = r"^[0-9a-f]{64}$"
TICKET_TYPES = {"text", "news"}
GUIDE_TYPES = {"text", "news", "forum", "media", "voice", "stage_voice"}
TICKET_TOKENS = {"user", "staff", "role", "roles"}
WELCOME_TOKENS = {"user", "role", "roles", "welcome_role"}
PLACEHOLDER = re.compile(r"\{([a-zA-Z_][a-zA-Z_0-9]*)\}")
INLINE_OR_FENCED_CODE = re.compile(r"(`+).*?\1", re.DOTALL)


def configured_guild() -> str:
    value = str(get_setting("GUILD_ID", "") or "").strip()
    return value if re.fullmatch(r"[1-9][0-9]{16,19}", value) else ""


def render_message(template: str, values: dict[str, str]) -> str:
    return PLACEHOLDER.sub(lambda match: values[match[1]], template)


def guide_description(guide: list[GuideRow]) -> str:
    return "\n".join(f"• <#{row.channel}> — {row.description}" for row in guide)


def discord_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


class GuideRow(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    channel: Snowflake
    description: str = Field(min_length=1, max_length=200)


class VerificationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    enabled: bool = False
    staff_roles: list[Snowflake] = Field(default_factory=list, max_length=25)
    ticket_channels: list[Snowflake] = Field(default_factory=list, max_length=25)
    ticket_categories: list[Snowflake] = Field(default_factory=list, max_length=25)
    add_roles: list[Snowflake] = Field(default_factory=list, max_length=10)
    remove_roles: list[Snowflake] = Field(default_factory=list, max_length=10)
    ticket_message: str = Field(
        default="✅ Your verification is approved, {user}! I’m updating your server access.",
        min_length=1, max_length=2000,
    )
    welcome_channel: Optional[Snowflake] = None
    welcome_role: Optional[Snowflake] = None
    welcome_message: str = Field(
        default="Let's give a warm {welcome_role} to our new friend, {user}! Check out the channels below to get started! 💛",
        min_length=1, max_length=2000,
    )
    guide_heading: str = Field(default="Getting Started", min_length=1, max_length=256)
    guide_color: str = DEFAULT_GUIDE_COLOR
    guide_image_id: Optional[Annotated[str, StringConstraints(pattern=IMAGE_ID_PATTERN)]] = None
    guide: list[GuideRow] = Field(default_factory=list, max_length=MAX_GUIDE_ROWS)

    @field_validator("guide_color")
    @classmethod
    def validate_guide_color(cls, value: str) -> str:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("Enter a six-digit hex color, such as #55c7e6.")
        return value.lower()

    @model_validator(mode="after")
    def validate_workflow(self):
        for ids in (self.staff_roles, self.ticket_channels, self.ticket_categories, self.add_roles, self.remove_roles):
            if len(set(ids)) != len(ids):
                raise ValueError("Select each role, channel, or category only once per list.")
        swaps = set(self.add_roles) | set(self.remove_roles)
        if set(self.add_roles) & set(self.remove_roles):
            raise ValueError("A role cannot be both granted and removed.")
        if swaps & set(self.staff_roles):
            raise ValueError("Verification cannot grant or remove a role allowed to run /verify.")
        if self.welcome_channel in self.ticket_channels:
            raise ValueError("Choose a welcome channel outside the verification tickets.")
        if len({row.channel for row in self.guide}) != len(self.guide):
            raise ValueError("Each Getting Started channel can appear once.")
        if discord_length(self.guide_heading) > 256 or discord_length(guide_description(self.guide)) > 4096:
            raise ValueError("Shorten the Getting Started heading or channel descriptions to fit the embed.")

        sample_role = "<@&" + "9" * 20 + ">"
        values = {"user": "<@" + "9" * 20 + ">", "staff": "<@" + "9" * 20 + ">",
                  "role": sample_role, "roles": ", ".join([sample_role] * len(self.add_roles)),
                  "welcome_role": sample_role}
        for label, template, tokens in (
            ("Ticket message", self.ticket_message, TICKET_TOKENS),
            ("Welcome message", self.welcome_message, WELCOME_TOKENS),
        ):
            unknown = sorted(set(PLACEHOLDER.findall(template)) - tokens)
            if unknown:
                raise ValueError(f"{label} has an unsupported placeholder {{{unknown[0]}}}.")
            if discord_length(render_message(template, values)) > 2000:
                raise ValueError(f"{label} is too long after inserting mentions.")
        mention_text = INLINE_OR_FENCED_CODE.sub("", self.welcome_message)
        for token in ("user", "welcome_role"):
            if not re.search(r"(?<!\\)\{" + token + r"\}", mention_text):
                raise ValueError(f"Place {{{token}}} in the welcome message outside code formatting.")
        if self.enabled:
            if not self.staff_roles or not (self.ticket_channels or self.ticket_categories):
                raise ValueError("Choose staff roles and at least one ticket channel or category before enabling.")
            if not self.add_roles or not self.welcome_channel or not self.welcome_role or not self.guide:
                raise ValueError("Choose roles to grant, a welcome channel and role, and Getting Started channels before enabling.")
        return self


class RevisionConflict(ValueError):
    pass


@dataclass(frozen=True)
class GuideImage:
    format: str
    data: bytes

    @property
    def filename(self) -> str:
        return f"getting-started.{GUIDE_IMAGE_FORMATS[self.format][0]}"

    @property
    def content_type(self) -> str:
        return GUIDE_IMAGE_FORMATS[self.format][1]


def validate_guide_image(data: bytes) -> GuideImage:
    if not data:
        raise ValueError("The selected image is empty.")
    if len(data) > MAX_GUIDE_IMAGE_BYTES:
        raise ValueError(f"The embed image must be {MAX_GUIDE_IMAGE_MIB} MiB or smaller.")
    try:
        with Image.open(BytesIO(data)) as image:
            format_name = image.format
            if format_name not in GUIDE_IMAGE_FORMATS:
                raise ValueError("Choose a PNG, GIF, or JPEG image.")
            check_image_dimensions(image)
            image.verify()
        with Image.open(BytesIO(data)) as image:
            total_pixels = 0
            for count, frame in enumerate(ImageSequence.Iterator(image), start=1):
                check_image_dimensions(frame)
                total_pixels += frame.width * frame.height
                if count > 600 or total_pixels > 120_000_000:
                    raise ValueError("Choose an animation with fewer or smaller frames.")
                frame.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError("Choose a readable PNG, GIF, or JPEG image.") from error
    return GuideImage(format_name, data)


def _connect() -> sqlite3.Connection:
    return configure_sync_connection(sqlite3.connect(settings_database_path(), factory=AutoClosingSQLiteConnection))


_RUN_SCHEMA = """CREATE TABLE IF NOT EXISTS verification_runs (
    id INTEGER PRIMARY KEY,
    guild_id TEXT NOT NULL,
    member_id TEXT NOT NULL,
    joined_at TEXT NOT NULL,
    started_by TEXT NOT NULL,
    ticket_channel TEXT NOT NULL,
    ticket_message TEXT,
    roles_updated INTEGER NOT NULL DEFAULT 0,
    welcome_channel TEXT,
    welcome_message TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""


def initialize() -> None:
    with _connect() as db:
        db.executescript(f"""
            CREATE TABLE IF NOT EXISTS verification_settings_revisions (
                guild_id TEXT NOT NULL,
                revision INTEGER NOT NULL,
                config_json TEXT NOT NULL,
                changed_by TEXT NOT NULL,
                changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, revision)
            );
            {_RUN_SCHEMA};
            CREATE TABLE IF NOT EXISTS verification_guide_images (
                guild_id TEXT NOT NULL,
                image_id TEXT NOT NULL,
                format TEXT NOT NULL,
                data BLOB NOT NULL,
                PRIMARY KEY (guild_id, image_id)
            );
        """)
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='verification_runs_pending' AND type='index'").fetchone():
            return
        db.execute("BEGIN IMMEDIATE")
        # The previous table-level UNIQUE constraint also covered completed runs.
        if any(index["origin"] == "u" for index in db.execute("PRAGMA index_list('verification_runs')")):
            columns = ("id, guild_id, member_id, joined_at, started_by, ticket_channel, ticket_message, "
                       "roles_updated, welcome_channel, welcome_message, updated_at")
            db.execute("ALTER TABLE verification_runs RENAME TO verification_runs_previous")
            db.execute(_RUN_SCHEMA)
            db.execute(f"INSERT INTO verification_runs ({columns}) SELECT {columns} FROM verification_runs_previous")
            db.execute("DROP TABLE verification_runs_previous")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS verification_runs_pending
                      ON verification_runs (guild_id, member_id, joined_at) WHERE welcome_message IS NULL""")


def _settings(db, guild: str) -> tuple[int, VerificationConfig]:
    row = db.execute(
        "SELECT revision, config_json FROM verification_settings_revisions WHERE guild_id=? ORDER BY revision DESC LIMIT 1",
        (guild,),
    ).fetchone()
    return (row["revision"], VerificationConfig.model_validate_json(row["config_json"])) if row else (0, VerificationConfig())


def load_settings(guild: str) -> tuple[int, VerificationConfig]:
    with _connect() as db:
        return _settings(db, guild)


def load_guide_image(guild: str, image_id: str) -> GuideImage | None:
    with _connect() as db:
        row = db.execute(
            "SELECT format, data FROM verification_guide_images WHERE guild_id=? AND image_id=?",
            (guild, image_id),
        ).fetchone()
    return GuideImage(row["format"], row["data"]) if row else None


def save_settings(
    guild: str, revision: int, config: VerificationConfig, actor: str,
    *, image: GuideImage | None = None, remove_image: bool = False,
) -> int:
    if image and remove_image:
        raise ValueError("Choose a replacement image or remove the saved image.")
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        current, previous = _settings(db, guild)
        if current != revision:
            raise RevisionConflict("These settings changed while you were editing. Reload before saving.")
        image_id = previous.guide_image_id
        if image:
            image_id = hashlib.sha256(image.data).hexdigest()
            db.execute(
                "INSERT OR IGNORE INTO verification_guide_images (guild_id, image_id, format, data) VALUES (?, ?, ?, ?)",
                (guild, image_id, image.format, image.data),
            )
        elif remove_image:
            image_id = None
        config = config.model_copy(update={"guide_image_id": image_id})
        if config == previous:
            return current
        db.execute(
            "INSERT INTO verification_settings_revisions (guild_id, revision, config_json, changed_by) VALUES (?, ?, ?, ?)",
            (guild, current + 1, config.model_dump_json(), actor),
        )
        return current + 1


def settings_history(guild: str) -> list[dict]:
    with _connect() as db:
        return [dict(row) for row in db.execute(
            """SELECT revision, changed_by, changed_at, json_extract(config_json, '$.enabled') AS enabled
               FROM verification_settings_revisions WHERE guild_id=? ORDER BY revision DESC LIMIT 8""",
            (guild,),
        )]


def find_pending_run(guild: str, member: str, joined_at: str) -> dict | None:
    with _connect() as db:
        row = db.execute(
            """SELECT * FROM verification_runs
               WHERE guild_id=? AND member_id=? AND joined_at=? AND welcome_message IS NULL""",
            (guild, member, joined_at),
        ).fetchone()
        return dict(row) if row else None


def start_run(guild: str, member: str, joined_at: str, actor: str, ticket: str) -> dict | None:
    with _connect() as db:
        row = db.execute(
            """INSERT INTO verification_runs (guild_id, member_id, joined_at, started_by, ticket_channel)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (guild_id, member_id, joined_at) WHERE welcome_message IS NULL DO NOTHING
               RETURNING *""",
            (guild, member, joined_at, actor, ticket),
        ).fetchone()
        return dict(row) if row else None


def record_ticket(run_id: int, message_id: int) -> None:
    with _connect() as db:
        db.execute(
            "UPDATE verification_runs SET ticket_message=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (str(message_id), run_id),
        )


def record_roles(run_id: int) -> None:
    with _connect() as db:
        db.execute("UPDATE verification_runs SET roles_updated=1, updated_at=CURRENT_TIMESTAMP WHERE id=?", (run_id,))


def record_welcome(run_id: int, channel_id: int, message_id: int) -> None:
    with _connect() as db:
        db.execute(
            "UPDATE verification_runs SET welcome_channel=?, welcome_message=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (str(channel_id), str(message_id), run_id),
        )
