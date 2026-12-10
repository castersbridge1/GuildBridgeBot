"""How Hypixel chat lines are turned into bot events."""
import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from core.discord_bot import DiscordBridgeBot


def handle(line):
    """Run one chat line through the bot without connecting to Discord."""
    bot = MagicMock()
    bot.mineflayer_bot.bot.username = "BridgeBot"
    bot.send_message = AsyncMock()
    bot.send_user_message = AsyncMock()
    bot.send_debug_message = AsyncMock()
    bot.on_error = AsyncMock()

    asyncio.run(DiscordBridgeBot.send_discord_message(bot, line))

    bot.on_error.assert_not_awaited()
    return bot


@pytest.mark.parametrize(
    "line",
    [
        "Guild > Steve: hello there",
        "Guild > [MVP+] Steve: hello there",
        "Guild > [VIP] Steve [GM]: hello there",
    ],
)
def test_guild_message(line):
    bot = handle(line)

    bot.dispatch.assert_called_once_with("hypixel_guild_message", "Steve", "hello there")
    bot.send_user_message.assert_awaited_once_with("Steve", "hello there")


def test_officer_message():
    bot = handle("Officer > [MVP+] Steve: secret")

    bot.dispatch.assert_called_once_with("hypixel_guild_officer_message", "Steve", "secret")
    bot.send_user_message.assert_awaited_once_with("Steve", "secret", officer=True)


def test_own_message_is_ignored():
    bot = handle("Guild > BridgeBot: hello")

    bot.dispatch.assert_not_called()
    bot.send_user_message.assert_not_awaited()


@pytest.mark.parametrize(
    "line, event",
    [
        ("Steve joined the guild!", ("hypixel_guild_member_join", "Steve")),
        ("[MVP+] Steve left the guild!", ("hypixel_guild_member_leave", "Steve")),
        (
            "[VIP] Steve was promoted from Member to Officer",
            ("hypixel_guild_member_promote", "Steve", "Member", "Officer"),
        ),
        (
            "Steve was demoted from Officer to Member",
            ("hypixel_guild_member_demote", "Steve", "Officer", "Member"),
        ),
        (
            "[MVP] Alex has muted [VIP] Steve for 1h",
            ("hypixel_guild_member_muted", "Alex", "Steve", "1h"),
        ),
        (
            "Alex has unmuted Steve",
            ("hypixel_guild_member_unmuted", "Alex", "Steve"),
        ),
    ],
)
def test_guild_event(line, event):
    bot = handle(line)

    bot.dispatch.assert_called_once_with(*event)
    bot.send_message.assert_awaited_once()
