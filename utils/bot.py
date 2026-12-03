"""Services available to extensions after the bot has initialized."""
from __future__ import annotations

import discord
from discord.ext import commands

from utils.sqlite import BufferedSQLiteConnection


class DatabaseBot(commands.Bot):
    _database: BufferedSQLiteConnection | None = None

    @property
    def db(self) -> BufferedSQLiteConnection:
        if self._database is None:
            raise RuntimeError("The bot database is unavailable.")
        return self._database


def interaction_guild(interaction: discord.Interaction) -> discord.Guild:
    guild = interaction.guild
    if guild is None:
        raise discord.app_commands.NoPrivateMessage()
    return guild


def interaction_guild_id(interaction: discord.Interaction) -> int:
    guild_id = interaction.guild_id
    if guild_id is None:
        raise discord.app_commands.NoPrivateMessage()
    return guild_id
