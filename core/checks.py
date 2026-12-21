import os

import discord
from discord import app_commands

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


def format_roles(role_ids) -> str:
    return ", ".join(f"<@&{role_id}>" for role_id in role_ids)


async def _has_role_or_owner(interaction: discord.Interaction, role_ids) -> bool:
    user_roles = getattr(interaction.user, "_roles", [])
    if any(role_id in user_roles for role_id in role_ids):
        return True
    return await interaction.client.is_owner(interaction.user)


async def has_override_role_predicate(interaction: discord.Interaction):
    if await _has_role_or_owner(interaction, DiscordConfig.overrideRole):
        return True
    raise app_commands.MissingAnyRole(DiscordConfig.overrideRole)

has_override_role = app_commands.check(has_override_role_predicate)


async def has_command_role_predicate(interaction: discord.Interaction):
    if await _has_role_or_owner(interaction, DiscordConfig.commandRole):
        return True
    raise app_commands.MissingAnyRole(DiscordConfig.commandRole)

has_command_role = app_commands.check(has_command_role_predicate)


class NotOwner(app_commands.CheckFailure):
    """Raised when a command that only the bot owner may use is run by someone else."""


async def is_owner_predicate(interaction: discord.Interaction):
    if await interaction.client.is_owner(interaction.user):
        return True
    raise NotOwner()

is_owner = app_commands.check(is_owner_predicate)
