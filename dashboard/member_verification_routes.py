"""Owner and delegated administrator settings for Member Verification."""

from __future__ import annotations

import asyncio
import re
from contextlib import closing

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from dashboard.auth import csrf_is_valid, current_user
from dashboard.db import readonly_connection
from dashboard.features import enabled_modules
from dashboard.rbac import permissions_for_discord_member
from utils import member_verification as verification
from utils.discord_metadata import initialize_discord_metadata_schema
from utils.scout_access import fetch_member
from utils.settings import settings_database_path

MULTI_FIELDS = ("staff_roles", "ticket_channels", "ticket_categories", "add_roles", "remove_roles")


def discord_choices(guild):
    initialize_discord_metadata_schema()
    with closing(readonly_connection(settings_database_path())) as db:
        roles = [dict(row) for row in db.execute(
            """SELECT id, name, managed FROM dashboard_discord_roles
               WHERE guild_id=? AND id<>? ORDER BY lower(name)""", (guild, guild),
        )]
        channels = [dict(row) for row in db.execute(
            """SELECT id, name, type, parent_id, parent_name FROM dashboard_discord_channels
               WHERE guild_id=? AND is_thread=0 ORDER BY lower(parent_name), position, lower(name)""", (guild,),
        )]
        categories = [dict(row) for row in db.execute(
            """SELECT id, name FROM dashboard_discord_categories
               WHERE guild_id=? ORDER BY position, lower(name)""", (guild,),
        )]
        emojis = [dict(row) for row in db.execute(
            """SELECT id, name, animated FROM dashboard_discord_emojis
               WHERE guild_id=? AND available=1 ORDER BY lower(name)""", (guild,),
        )]
    return {
        "roles": roles,
        "editable_roles": [role for role in roles if not role["managed"]],
        "text_channels": [channel for channel in channels if channel["type"] in verification.TICKET_TYPES],
        "guide_channels": [channel for channel in channels if channel["type"] in verification.GUIDE_TYPES],
        "categories": categories,
        "emojis": emojis,
    }


def validate_choices(config, choices):
    if not config.enabled:
        return
    selections = (
        ("Staff roles", config.staff_roles, "roles"),
        ("Roles to grant or remove", config.add_roles + config.remove_roles, "editable_roles"),
        ("Welcome role", [config.welcome_role], "roles"),
        ("Ticket channels and welcome channel", config.ticket_channels + [config.welcome_channel], "text_channels"),
        ("Ticket categories", config.ticket_categories, "categories"),
        ("Getting Started channels", [row.channel for row in config.guide], "guide_channels"),
    )
    for label, ids, collection in selections:
        if set(ids) - {item["id"] for item in choices[collection]}:
            raise ValueError(f"{label} includes an unavailable choice. Refresh Discord metadata and review your selections.")
    welcome = next(channel for channel in choices["text_channels"] if channel["id"] == config.welcome_channel)
    if welcome["parent_id"] in config.ticket_categories:
        raise ValueError("Choose a welcome channel outside the verification ticket categories.")


async def require_live_access(request, guild):
    user = current_user(request)
    if user["auth_provider"] != "discord":
        return user
    if not guild or not user["discord_user_id"]:
        raise HTTPException(403, "A current Discord server membership is required.")
    try:
        member = await fetch_member(guild, user["discord_user_id"])
    except PermissionError as error:
        raise HTTPException(403, str(error)) from None
    permissions = await asyncio.to_thread(permissions_for_discord_member, user["id"], member["roles"])
    if member.get("pending") or member.get("user", {}).get("bot") or "verification.manage" not in permissions:
        raise HTTPException(403, "Your current Discord roles do not grant access to Member Verification.")
    return user


def form_config(form):
    channels = form.getlist("guide_channel")
    descriptions = form.getlist("guide_description")
    if len(channels) != len(descriptions) or len(channels) > verification.MAX_GUIDE_ROWS:
        raise HTTPException(422, "Submit a channel and description for each Getting Started row.")
    return {
        **{field: form.getlist(field) for field in MULTI_FIELDS},
        "enabled": form.get("enabled") == "on",
        "ticket_message": form.get("ticket_message", ""),
        "welcome_channel": form.get("welcome_channel") or None,
        "welcome_role": form.get("welcome_role") or None,
        "welcome_message": form.get("welcome_message", ""),
        "guide_heading": form.get("guide_heading", ""),
        "guide_color": form.get("guide_color", verification.DEFAULT_GUIDE_COLOR),
        "guide": [
            {"channel": channel, "description": description}
            for channel, description in zip(channels, descriptions)
            if channel or description
        ],
    }


def install_member_verification_routes(app, templates, context):
    path = "/operations/verification"

    async def render(request, guild, *, config=None, revision=0, choices=None, errors=(), status_code=200,
                     remove_image=False, reselect_image=False):
        history = await asyncio.to_thread(verification.settings_history, guild) if guild else []
        modules = enabled_modules()
        return templates.TemplateResponse(
            request=request, name="member_verification.html", status_code=status_code,
            context=context(
                request, page_title="Member Verification", guild_configured=bool(guild),
                module_loaded=modules is None or "member_verification" in modules,
                config=config, revision=revision, choices=choices, history=history, errors=errors,
                max_guide_rows=verification.MAX_GUIDE_ROWS,
                default_guide_color=verification.DEFAULT_GUIDE_COLOR,
                max_image_mib=verification.MAX_GUIDE_IMAGE_MIB,
                max_image_bytes=verification.MAX_GUIDE_IMAGE_BYTES,
                remove_image=remove_image, reselect_image=reselect_image,
                saved=request.session.pop("member_verification_saved", False),
            ),
        )

    @app.get(path, name="member_verification_page")
    async def page(request: Request):
        guild = verification.configured_guild()
        await require_live_access(request, guild)
        if not guild:
            return await render(request, guild)
        await asyncio.to_thread(verification.initialize)
        (revision, config), choices = await asyncio.gather(
            asyncio.to_thread(verification.load_settings, guild), asyncio.to_thread(discord_choices, guild)
        )
        return await render(request, guild, config=config.model_dump(), revision=revision, choices=choices)

    @app.post(path, name="member_verification_save")
    async def save(request: Request):
        async with request.form(max_files=1, max_fields=200) as form:
            if not csrf_is_valid(request, str(form.get("csrf") or "")):
                raise HTTPException(400, "Invalid CSRF token.")
            revision = form.get("revision", "")
            if not isinstance(revision, str) or not revision.isdecimal() or len(revision) > 16:
                raise HTTPException(422, "Reload the page to get the current settings revision.")
            draft = form_config(form)
            guild = verification.configured_guild()
            if not guild:
                raise HTTPException(409, "Set GUILD_ID before saving Member Verification.")
            user = await require_live_access(request, guild)
            remove_image = form.get("remove_guide_image") == "on"
            upload = form.get("guide_image")
            if upload and not isinstance(upload, UploadFile):
                raise HTTPException(422, "Choose a PNG, GIF, or JPEG image file.")
            image_data = await upload.read(verification.MAX_GUIDE_IMAGE_BYTES + 1) if upload and upload.filename else None
        await asyncio.to_thread(verification.initialize)
        choices = await asyncio.to_thread(discord_choices, guild)
        status_code = 422
        try:
            config = verification.VerificationConfig.model_validate(draft)
            validate_choices(config, choices)
            image = await asyncio.to_thread(verification.validate_guide_image, image_data) if image_data is not None else None
            await asyncio.to_thread(
                verification.save_settings, guild, int(revision), config, user["username"],
                image=image, remove_image=remove_image,
            )
        except ValidationError as error:
            errors = [
                (" → ".join(str(part).replace("_", " ").capitalize() for part in item["loc"]) + " — " if item["loc"] else "")
                + item["msg"].removeprefix("Value error, ")
                for item in error.errors(include_url=False, include_context=False, include_input=False)[:8]
            ]
        except verification.RevisionConflict as error:
            errors = [str(error)]
            status_code = 409
        except ValueError as error:
            errors = [str(error)]
        else:
            request.session["member_verification_saved"] = True
            return RedirectResponse(url=request.url_for("member_verification_page"), status_code=303)
        _, saved = await asyncio.to_thread(verification.load_settings, guild)
        draft["guide_image_id"] = saved.guide_image_id
        return await render(request, guild, config=draft, revision=revision, choices=choices,
                            errors=errors, status_code=status_code, remove_image=remove_image,
                            reselect_image=image_data is not None)

    @app.get(path + "/image/{image_id}", name="member_verification_image")
    async def guide_image(request: Request, image_id: str):
        guild = verification.configured_guild()
        await require_live_access(request, guild)
        if not guild or not re.fullmatch(verification.IMAGE_ID_PATTERN, image_id):
            raise HTTPException(404, "Embed image was not found.")
        await asyncio.to_thread(verification.initialize)
        image = await asyncio.to_thread(verification.load_guide_image, guild, image_id)
        if image is None:
            raise HTTPException(404, "Embed image was not found.")
        return Response(image.data, media_type=image.content_type)
