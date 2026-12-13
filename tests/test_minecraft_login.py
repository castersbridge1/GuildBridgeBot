import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from core import minecraft_bot
from core.minecraft_bot import MinecraftBotManager
from discord_extensions.admin import Admin


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(minecraft_bot.time, "monotonic", lambda: now[0])
    return now


def make_starting_bot():
    bot = MinecraftBotManager(MagicMock(), MagicMock())
    bot._starting = True
    return bot


def run_status_check(mc_bot, monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    cog = object.__new__(Admin)
    cog.bot = MagicMock()
    cog.bot.mineflayer_bot = mc_bot
    cog.bot.close = AsyncMock()
    asyncio.run(Admin.check_bot_status.coro(cog))
    return cog.bot.close


def test_bot_waiting_for_sign_in_is_not_shut_down(clock, monkeypatch):
    bot = make_starting_bot()
    clock[0] += 5 * 60  # still within the 15 minutes a sign-in code is valid

    assert not bot.login_timed_out()
    run_status_check(bot, monkeypatch).assert_not_awaited()


def test_bot_that_never_logs_in_is_shut_down(clock, monkeypatch):
    bot = make_starting_bot()
    clock[0] += MinecraftBotManager.LOGIN_TIMEOUT + 1

    assert bot.login_timed_out()
    run_status_check(bot, monkeypatch).assert_awaited_once()


def test_online_bot_is_not_shut_down(clock, monkeypatch):
    bot = make_starting_bot()
    bot._online = True
    bot._starting = False
    clock[0] += MinecraftBotManager.LOGIN_TIMEOUT + 1

    run_status_check(bot, monkeypatch).assert_not_awaited()


def test_offline_bot_is_shut_down(clock, monkeypatch):
    bot = MinecraftBotManager(MagicMock(), MagicMock())

    run_status_check(bot, monkeypatch).assert_awaited_once()


def test_stop_only_runs_once(monkeypatch):
    terminate = MagicMock()
    monkeypatch.setattr(minecraft_bot.javascript, "terminate", terminate)
    bot = make_starting_bot()

    bot.stop(False)
    bot.stop(False)

    terminate.assert_called_once()
