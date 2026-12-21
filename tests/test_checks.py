from unittest.mock import MagicMock

import discord

from core import checks


def make_member(*role_ids):
    member = MagicMock(spec=discord.Member)
    member._roles = list(role_ids)
    return member


def test_developer_role_id_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("BRIDGE_DEVELOPER_ROLE_ID", " 123 ")
    assert checks._read_developer_role_id() == 123


def test_developer_role_id_unset_or_invalid_is_ignored(monkeypatch):
    monkeypatch.delenv("BRIDGE_DEVELOPER_ROLE_ID", raising=False)
    assert checks._read_developer_role_id() is None

    monkeypatch.setenv("BRIDGE_DEVELOPER_ROLE_ID", "not-a-number")
    assert checks._read_developer_role_id() is None


def test_member_with_developer_role_has_it(monkeypatch):
    monkeypatch.setattr(checks, "developer_role_id", 123)

    assert checks.has_developer_role(make_member(5, 123))
    assert not checks.has_developer_role(make_member(5))


def test_nobody_has_developer_role_when_unset(monkeypatch):
    monkeypatch.setattr(checks, "developer_role_id", None)

    assert not checks.has_developer_role(make_member(123))


def test_non_member_users_never_have_developer_role(monkeypatch):
    monkeypatch.setattr(checks, "developer_role_id", 123)

    assert not checks.has_developer_role(MagicMock(spec=discord.User))


def make_interaction(user, *, owner=False):
    interaction = MagicMock(spec=discord.Interaction)
    interaction.user = user
    interaction.client = MagicMock()

    async def is_owner(_user):
        return owner

    interaction.client.is_owner = is_owner
    return interaction


def test_command_role_check_allows_role_and_owner(monkeypatch):
    import asyncio
    import pytest
    from discord import app_commands

    monkeypatch.setattr(checks.DiscordConfig, "commandRole", [6, 7])

    assert asyncio.run(checks.has_command_role_predicate(make_interaction(make_member(6))))
    assert asyncio.run(checks.has_command_role_predicate(make_interaction(make_member(7))))
    assert asyncio.run(checks.has_command_role_predicate(make_interaction(make_member(), owner=True)))
    with pytest.raises(app_commands.MissingAnyRole):
        asyncio.run(checks.has_command_role_predicate(make_interaction(make_member(8))))
    # users outside a server have no roles
    with pytest.raises(app_commands.MissingAnyRole):
        asyncio.run(checks.has_command_role_predicate(make_interaction(MagicMock(spec=discord.User))))


def test_owner_check_rejects_everyone_else():
    import asyncio
    import pytest

    assert asyncio.run(checks.is_owner_predicate(make_interaction(make_member(), owner=True)))
    with pytest.raises(checks.NotOwner):
        asyncio.run(checks.is_owner_predicate(make_interaction(make_member())))


def test_role_keys_accept_single_ids_and_lists():
    key = checks.DiscordConfig.keys["commandRole"]

    assert key.validate(7) == [7]
    assert key.validate("7") == [7]
    assert key.validate("7, 8,") == [7, 8]
    assert key.validate([7, "8"]) == [7, 8]
    assert key.validate("") == []
