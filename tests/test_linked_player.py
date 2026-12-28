import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from core import links, prefix_commands
from extensions.game_commands import game_commands
from extensions.game_commands.game_commands import GameCommands

UUID = "069a79f444e94726a5befca90e38aaf5"
LINKED_USER, OTHER_USER = 1, 2


@pytest.fixture
def cog(monkeypatch, tmp_path):
    path = tmp_path / "links.json"
    path.write_text(json.dumps({str(LINKED_USER): {"uuid": UUID, "username": "Notch"}}))
    monkeypatch.setattr(game_commands, "get_linked_uuid", lambda user_id: links.get_linked_uuid(user_id, str(path)))
    cog = GameCommands(MagicMock(startup_messages=[]))
    cog.run_command = AsyncMock()
    return cog


def make_interaction(user_id):
    return SimpleNamespace(
        user=MagicMock(id=user_id), channel_id=1, response=AsyncMock(), edit_original_response=AsyncMock()
    )


def run_slash(cog, command, user_id, **options):
    interaction = make_interaction(user_id)
    asyncio.run(command.callback(cog, interaction, **options))
    return interaction


def used_args(cog):
    return cog.run_command.await_args.args[2]


def test_missing_links_file_means_not_linked(tmp_path):
    assert links.get_linked_uuid(LINKED_USER, str(tmp_path / "links.json")) is None


def test_player_is_optional_in_every_game_command(cog):
    for command in cog.get_app_commands():
        player = next(p for p in command.parameters if p.name in ("player", "username"))
        assert not player.required, command.name


def test_linked_account_is_used_without_username(cog):
    run_slash(cog, cog.level_slash, LINKED_USER)
    assert used_args(cog) == [UUID]


def test_profile_without_username_is_not_taken_as_the_player(cog):
    run_slash(cog, cog.level_slash, LINKED_USER, profile="Apple")
    assert used_args(cog) == [UUID, "Apple"]


def test_given_username_wins_over_the_linked_account(cog):
    run_slash(cog, cog.level_slash, LINKED_USER, player="Steve")
    assert used_args(cog) == ["Steve"]
    run_slash(cog, cog.level_slash, OTHER_USER, player="Steve")
    assert used_args(cog) == ["Steve"]


def test_not_linked_shows_how_to_link(cog):
    interaction = run_slash(cog, cog.level_slash, OTHER_USER)
    cog.run_command.assert_not_awaited()
    interaction.response.defer.assert_not_awaited()
    kwargs = interaction.response.send_message.await_args.kwargs
    assert kwargs["ephemeral"] is True
    assert "</link:1585881800230576250>" in kwargs["embed"].description


@pytest.mark.parametrize("words, expected", [
    ([], [UUID]),
    (["m5", "g10"], [UUID, "m5", "g10"]),
    (["mayor", "5"], [UUID, "mayor", "5"]),
    (["Steve", "m5"], ["Steve", "m5"]),
])
def test_old_prefix_command_uses_the_linked_account(cog, words, expected):
    message = MagicMock(spec=discord.Message)
    message.author, message.channel = MagicMock(id=LINKED_USER), MagicMock(id=1, typing=AsyncMock())
    message.guild, message.created_at, message.reply = None, None, AsyncMock()
    client = MagicMock()
    client.tree.interaction_check = AsyncMock(return_value=True)
    client.tree.on_error = AsyncMock()
    asyncio.run(prefix_commands.run(client, message, cog.ca50_slash, words))
    client.tree.on_error.assert_not_awaited()
    assert used_args(cog) == expected
