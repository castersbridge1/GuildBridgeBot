import os

import discord
from discord.ext import commands

from core.colors import Color
from core.config import DiscordConfig


def _read_developer_role_id():
    value = os.getenv("BRIDGE_DEVELOPER_ROLE_ID", "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        print(
            f"{Color.CYAN}Discord{Color.RESET} > {Color.YELLOW}[WARNING]{Color.RESET} "
            f"BRIDGE_DEVELOPER_ROLE_ID must be a role ID, got {value!r}. Ignoring it."
        )
        return None


# Members with this role have every permission, the same as the bot owner.
developer_role_id = _read_developer_role_id()


def has_developer_role(user) -> bool:
    if developer_role_id is None or not isinstance(user, discord.Member):
        return False
    return developer_role_id in user._roles


async def has_override_role_predicate(ctx):
    if DiscordConfig.overrideRole in ctx.author._roles or await ctx.bot.is_owner(ctx.author):
        return True
    raise commands.MissingRole(DiscordConfig.overrideRole)

has_override_role = commands.check(has_override_role_predicate)


async def has_command_role_predicate(ctx):
    if DiscordConfig.commandRole in ctx.author._roles or await ctx.bot.is_owner(ctx.author):
        return True
    raise commands.MissingRole(DiscordConfig.commandRole)

has_command_role = commands.check(has_command_role_predicate)
