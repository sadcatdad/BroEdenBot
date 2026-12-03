"""Staff-only member verification and public welcome delivery."""

from __future__ import annotations

import asyncio
import logging
from io import BytesIO

import discord
from discord import app_commands
from discord.ext import commands

from utils import member_verification as store

logger = logging.getLogger(__name__)


class VerificationError(Exception):
    """A safe, actionable explanation for the staff member."""


def ticket_in_scope(config, channel):
    parent = channel.parent if isinstance(channel, discord.Thread) else channel
    return parent is not None and (
        str(channel.id) in config.ticket_channels
        or str(parent.id) in config.ticket_channels
        or str(parent.category_id) in config.ticket_categories
    )


def check_welcome(channel, bot_member, welcome_role, *, include_image=False):
    permissions = channel.permissions_for(bot_member)
    if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
        raise VerificationError("I need View Channel, Send Messages, and Embed Links in the welcome channel.")
    if include_image and not permissions.attach_files:
        raise VerificationError("I need Attach Files in the welcome channel to send the Getting Started image.")
    if not welcome_role.mentionable and not permissions.mention_everyone:
        raise VerificationError(
            f"The welcome role ({welcome_role.name}) cannot be pinged in the welcome channel. "
            "Make the role mentionable or allow my bot role to mention roles in that channel."
        )


def check_staff(config, actor, ticket):
    if actor.pending or actor.bot or not set(config.staff_roles).intersection(str(role.id) for role in actor.roles):
        raise VerificationError("Your current Discord roles do not allow you to verify members.")
    if not ticket.permissions_for(actor).view_channel:
        raise VerificationError("You no longer have access to this ticket.")


def role_changes(config, roles, target, actor, bot_member, guild):
    if (
        not bot_member.guild_permissions.manage_roles
        or target.id == guild.owner_id
        or target.top_role >= bot_member.top_role
    ):
        raise VerificationError("I need Manage Roles and a role above the member’s top role.")
    if actor.id != guild.owner_id and target.top_role >= actor.top_role:
        raise VerificationError("Choose a member whose top role is below yours.")

    held = {str(role.id) for role in target.roles}
    grant, remove = [], []
    for ids, changes, adding in ((config.add_roles, grant, True), (config.remove_roles, remove, False)):
        for role_id in ids:
            role = roles.get(role_id)
            if not adding and role_id not in held:
                continue
            if (
                role is None or role.is_default() or role.managed
                or role >= bot_member.top_role
                or (actor.id != guild.owner_id and role >= actor.top_role)
            ):
                label = role.name if role else role_id
                raise VerificationError(f"The verification role ({label}) is missing or outside the role hierarchy.")
            if adding and (
                role.permissions.administrator or role.permissions.manage_roles or role.permissions.manage_guild
            ):
                raise VerificationError(f"The verification grant ({role.name}) has administrative permissions.")
            if not adding or role_id not in held:
                changes.append(role)
    return grant, remove


def message_values(config, target, actor, welcome_role):
    role_mentions = [f"<@&{role_id}>" for role_id in config.add_roles]
    return {
        "user": target.mention,
        "staff": actor.mention,
        "role": role_mentions[0],
        "roles": ", ".join(role_mentions),
        "welcome_role": welcome_role.mention,
    }


class MemberVerification(commands.Cog):
    def __init__(self):
        self.active: set[tuple[int, int]] = set()

    async def cog_load(self):
        await asyncio.to_thread(store.initialize)

    @app_commands.command(name="verify", description="Verify a member from their ticket and send their welcome.")
    @app_commands.describe(user="Member whose verification ticket you are handling")
    @app_commands.guild_only()
    async def verify(self, interaction: discord.Interaction, user: discord.Member):
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        if guild is None:
            await interaction.edit_original_response(content="Use /verify in the server.")
            return
        key = (guild.id, user.id)
        if key in self.active:
            await interaction.edit_original_response(content="A verification for this member is already running.")
            return
        self.active.add(key)
        try:
            message = await self.run(interaction, guild, user.id)
        except VerificationError as error:
            message = str(error)
        finally:
            self.active.remove(key)
        await interaction.edit_original_response(content=message, allowed_mentions=discord.AllowedMentions.none())

    async def run(self, interaction, guild, member_id):
        guild_id = str(guild.id)
        if guild_id != await asyncio.to_thread(store.configured_guild):
            raise VerificationError("Member Verification is unavailable in this server.")
        _, config = await asyncio.to_thread(store.load_settings, guild_id)
        if not config.enabled:
            raise VerificationError("Member Verification is off. Check the settings in The Garden.")
        ticket = interaction.channel
        if not isinstance(ticket, (discord.TextChannel, discord.Thread)) or not ticket_in_scope(config, ticket):
            raise VerificationError("Use /verify in an approved verification ticket channel or thread.")
        if member_id == interaction.user.id:
            raise VerificationError("Choose another member. Staff cannot verify themselves.")

        try:
            actor = await guild.fetch_member(interaction.user.id)
        except discord.HTTPException:
            raise VerificationError("I could not check your current server membership. Try again shortly.") from None
        check_staff(config, actor, ticket)
        try:
            target, bot_member, guild_roles = await asyncio.gather(
                guild.fetch_member(member_id), guild.fetch_member(interaction.client.user.id), guild.fetch_roles()
            )
        except discord.HTTPException:
            raise VerificationError("I could not check the member and server roles. Try again shortly.") from None
        if target.bot or target.pending or not target.joined_at:
            raise VerificationError("Choose a current human member who has completed Discord’s rules screening.")

        joined_at = target.joined_at.isoformat()
        run = await asyncio.to_thread(store.find_run, guild_id, str(member_id), joined_at)
        if run and run["welcome_message"]:
            return "This member was already verified and welcomed for their current server membership."
        if run and str(ticket.id) != run["ticket_channel"]:
            raise VerificationError("Resume verification in the original ticket.")
        if not run or not run["ticket_message"]:
            await self.check_ticket(ticket, target, bot_member)

        roles = {str(role.id): role for role in guild_roles}
        if not run or not run["roles_updated"]:
            grants, removals = role_changes(config, roles, target, actor, bot_member, guild)
            if not run and not (grants or removals):
                return "This member already has the configured access. No welcome was sent."

        try:
            welcome = await guild.fetch_channel(int(config.welcome_channel))
        except discord.HTTPException:
            raise VerificationError("I could not open the configured welcome channel. Check it in The Garden.") from None
        welcome_role = roles.get(config.welcome_role)
        if (
            not isinstance(welcome, discord.TextChannel)
            or ticket_in_scope(config, welcome)
            or welcome_role is None
            or welcome_role.is_default()
        ):
            raise VerificationError("Choose a valid welcome role and a text channel outside the ticket scope in The Garden.")
        check_welcome(welcome, bot_member, welcome_role, include_image=bool(config.guide_image_id))
        if any(guild.get_channel(int(row.channel)) is None for row in config.guide):
            raise VerificationError("A Getting Started channel is missing. Update the guide in The Garden.")
        image = None
        if config.guide_image_id:
            image = await asyncio.to_thread(store.load_guide_image, guild_id, config.guide_image_id)
            if image is None:
                raise VerificationError("The Getting Started image is missing. Replace or remove it in The Garden.")

        if not run:
            run = await asyncio.to_thread(store.start_run, guild_id, str(member_id), joined_at, str(actor.id), str(ticket.id))
        run_id = run["id"]
        values = message_values(config, target, actor, welcome_role)
        if not run["ticket_message"]:
            try:
                message = await ticket.send(
                    store.render_message(config.ticket_message, values),
                    allowed_mentions=discord.AllowedMentions(everyone=False, users=[target], roles=False, replied_user=False),
                    nonce=f"verify-t{run_id:x}",
                    suppress_embeds=True,
                )
            except discord.HTTPException:
                raise VerificationError("I could not post the ticket message. Check my ticket access and rerun /verify.") from None
            await asyncio.to_thread(store.record_ticket, run_id, message.id)

        if not run["roles_updated"]:
            try:
                actor, target = await asyncio.gather(guild.fetch_member(actor.id), guild.fetch_member(member_id))
            except discord.HTTPException:
                raise VerificationError("I could not recheck current membership after posting in the ticket. Rerun /verify.") from None
            check_staff(config, actor, ticket)
            if target.joined_at is None or target.joined_at.isoformat() != joined_at or target.pending:
                raise VerificationError("The selected member’s server membership changed. Check their current ticket.")
            grants, removals = role_changes(config, roles, target, actor, bot_member, guild)
            await self.apply_roles(target, actor, grants, removals, run_id)
            try:
                target = await guild.fetch_member(member_id)
            except discord.HTTPException:
                raise VerificationError("I could not confirm the role changes. Rerun /verify in this ticket.") from None
        if target.joined_at is None or target.joined_at.isoformat() != joined_at:
            raise VerificationError("The member rejoined during verification. Use /verify in their current ticket.")
        held = {str(role.id) for role in target.roles}
        if not set(config.add_roles).issubset(held) or held.intersection(config.remove_roles):
            if run["roles_updated"]:
                raise VerificationError("The member’s roles changed after verification. Review their access before retrying the welcome.")
            raise VerificationError("I could not confirm the role changes. Rerun /verify in this ticket.")
        if not run["roles_updated"]:
            await asyncio.to_thread(store.record_roles, run_id)
        if not welcome.permissions_for(target).view_channel:
            raise VerificationError("Roles were updated, but the member cannot see the welcome channel. Fix channel access and rerun /verify.")

        embed = discord.Embed(
            title=config.guide_heading, description=store.guide_description(config.guide),
            color=int(config.guide_color[1:], 16),
        )
        file = discord.utils.MISSING
        if image:
            file = discord.File(BytesIO(image.data), filename=image.filename)
            embed.set_thumbnail(url=f"attachment://{file.filename}")
        try:
            message = await welcome.send(
                store.render_message(config.welcome_message, values),
                embed=embed,
                file=file,
                allowed_mentions=discord.AllowedMentions(
                    everyone=False, users=[target], roles=[welcome_role], replied_user=False,
                ),
                nonce=f"verify-w{run_id:x}",
            )
        except discord.HTTPException:
            raise VerificationError("Roles were updated, but I could not post the welcome. Fix delivery and rerun /verify.") from None
        await asyncio.to_thread(store.record_welcome, run_id, message.channel.id, message.id)
        return f"Verified {target.mention} and [posted the welcome]({message.jump_url})."

    @staticmethod
    async def check_ticket(ticket, target, bot_member):
        permissions = ticket.permissions_for(bot_member)
        can_send = permissions.send_messages_in_threads if isinstance(ticket, discord.Thread) else permissions.send_messages
        if not permissions.view_channel or not can_send or getattr(ticket, "archived", False):
            raise VerificationError("I need access to post in this active ticket.")
        if not ticket.permissions_for(target).view_channel:
            raise VerificationError("The selected member cannot see this ticket. Check the ticket and member before verifying.")
        if isinstance(ticket, discord.Thread) and ticket.is_private():
            try:
                await ticket.fetch_member(target.id)
            except discord.HTTPException:
                raise VerificationError("I could not confirm the selected member belongs to this private ticket thread.") from None

    @staticmethod
    async def apply_roles(target, actor, grants, removals, run_id):
        reason = f"Member Verification /verify by {actor.id} (run {run_id})"
        try:
            for role in grants:
                await target.add_roles(role, reason=reason)
            for role in removals:
                await target.remove_roles(role, reason=reason)
        except discord.HTTPException as error:
            logger.warning("Verification run %s role update failed with Discord status %s", run_id, error.status)
            raise VerificationError(
                "The ticket message was posted. Role changes did not finish and some may have applied. "
                "Check role permissions and rerun /verify in this ticket."
            ) from None


async def setup(bot):
    await bot.add_cog(MemberVerification())
