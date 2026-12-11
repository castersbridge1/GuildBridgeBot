import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from core.redis_handler import RedisManager


def make_manager(connected=True):
    bot = MagicMock()
    bot.mineflayer_bot = AsyncMock() if connected else None
    bot.wait_for = AsyncMock()
    return RedisManager(bot)


def process(manager, endpoint, **data):
    return asyncio.run(manager.process_request({"endpoint": endpoint, "data": data}))


def test_request_fails_without_minecraft_bot():
    result = process(make_manager(connected=False), "alive")

    assert result == {"success": False, "error": "bot not connected"}


def test_unknown_endpoint():
    result = process(make_manager(), "nope")

    assert result == {"success": False, "error": "invalid endpoint"}


@pytest.mark.parametrize(
    "endpoint, data, command",
    [
        ("alive", {}, "/ping"),
        ("kick", {"username": "Steve", "reason": "afk"}, "/g kick Steve afk"),
        ("mute", {"username": "Steve"}, "/g mute Steve"),
        ("unmute", {"username": "Steve"}, "/g unmute Steve"),
        ("promote", {"username": "Steve"}, "/g promote Steve"),
        ("demote", {"username": "Steve"}, "/g demote Steve"),
        ("override", {"command": "/g online"}, "/g online"),
    ],
)
def test_endpoint_sends_command(endpoint, data, command):
    manager = make_manager()

    result = process(manager, endpoint, **data)

    assert result == {"success": True}
    manager.mineflayer_bot.chat.assert_awaited_once_with(command)


def test_timeout_is_reported():
    manager = make_manager()
    manager.bot.wait_for.side_effect = asyncio.TimeoutError

    result = process(manager, "promote", username="Steve")

    assert result == {"success": False, "error": "timeout"}


@pytest.mark.parametrize(
    "invite_result, expected",
    [
        ((True, None), {"success": True}),
        ((False, "guildFull"), {"success": False, "error": "guildFull"}),
    ],
)
def test_invite(invite_result, expected):
    manager = make_manager()
    manager.bot.send_invite = AsyncMock(return_value=invite_result)

    assert process(manager, "invite", username="Steve") == expected


def test_send_message_requires_connection():
    with pytest.raises(RuntimeError):
        asyncio.run(make_manager().send_message(data={}))


def test_send_message_publishes_payload():
    manager = make_manager()
    manager.redis = AsyncMock()
    manager.client_name = "client"
    manager.send_channel = "channel"

    message_id = asyncio.run(manager.send_message(data={"a": 1}))

    channel, payload = manager.redis.publish.await_args.args
    assert channel == "channel"
    assert json.loads(payload) == {
        "data": {"a": 1},
        "uuid": message_id,
        "type": "request",
        "source": "client",
    }
