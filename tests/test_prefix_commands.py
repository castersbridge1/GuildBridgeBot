import discord
import pytest
from discord import app_commands

from core import prefix_commands


@app_commands.command(description="test")
async def kick(interaction: discord.Interaction, username: str, reason: str):
    pass


@app_commands.command(description="test")
async def top(interaction: discord.Interaction, days_ago: int = 0):
    pass


def test_last_text_option_takes_the_rest_of_the_line():
    values = prefix_commands.parse_arguments(kick, ["Bob", "being", "very", "toxic"])
    assert values == {"username": "Bob", "reason": "being very toxic"}


def test_missing_required_option_is_reported():
    with pytest.raises(app_commands.AppCommandError, match="reason"):
        prefix_commands.parse_arguments(kick, ["Bob"])


def test_numbers_are_converted_and_optional_options_can_be_left_out():
    assert prefix_commands.parse_arguments(top, ["3"]) == {"days_ago": 3}
    assert prefix_commands.parse_arguments(top, []) == {}
    with pytest.raises(app_commands.AppCommandError, match="abc"):
        prefix_commands.parse_arguments(top, ["abc"])


def test_find_command_handles_prefix_aliases_and_chat():
    tree = app_commands.CommandTree(discord.Client(intents=discord.Intents.none()))
    tree.add_command(kick)
    tree.add_command(top)

    assert prefix_commands.find_command(tree, "!KICK Bob reason", "!") == (kick, ["Bob", "reason"])
    assert prefix_commands.find_command(tree, "!top", "!") == (top, [])
    assert prefix_commands.find_command(tree, "!wow nice", "!") is None
    assert prefix_commands.find_command(tree, "hello !kick", "!") is None
    assert prefix_commands.find_command(tree, "!", "!") is None
