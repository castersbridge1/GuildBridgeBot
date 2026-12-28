import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from extensions.game_commands import game_commands
from extensions.game_commands.bestiary_calculators import (
    calculate_bestiary_tier,
    find_families,
    parse_bestiary,
    split_mob_and_player,
)

DATA = {
    "brackets": {"1": [10, 20, 50, 100], "2": [1, 2, 3]},
    "bracketSets": {"CRITTERS": {"1": [1, 5, 10]}},
    "hub": {"name": "Hub", "icon": {}, "mobs": [
        {"name": "§aZombie", "cap": 50, "mobs": ["zombie_1", "zombie_2"], "bracket": 1},
        {"name": "§aZombie Villager", "cap": 50, "mobs": ["zombie_villager_1"], "bracket": 1},
        {"name": "§aEnderman", "cap": 50, "mobs": ["enderman_1"], "bracket": 1},
    ]},
    "end": {"name": "The End", "icon": {}, "mobs": [
        {"name": "§aEnderman", "cap": 100, "mobs": ["enderman_50"], "bracket": 1},
    ]},
    "park": {"name": "The Park", "icon": {}, "mobs": [
        {"name": "§aCod", "cap": 10, "mobs": ["cod_2"], "bracket": 1, "bracketType": "CRITTERS"},
    ]},
    "fishing": {"name": "Fishing", "icon": {}, "hasSubcategories": True, "lava": {"name": "Lava", "icon": {}, "mobs": [
        {"name": "§cLord Jawbus", "cap": 3, "mobs": ["lord_jawbus_600"], "bracket": 2},
        {"name": "§aGuardian Defender", "cap": 3, "mobs": ["guardian_defender_45"], "bracket": 2},
    ]}},
}
FAMILIES = parse_bestiary(DATA)


def names(families):
    return [f["name"] for f in families]


def test_parse_reads_subcategories_caps_and_bracket_types():
    tiers = {f["name"]: f["tiers"] for f in FAMILIES}
    assert tiers["Lord Jawbus"] == [1, 2, 3]
    assert tiers["Zombie"] == [10, 20, 50]
    assert tiers["Cod"] == [1, 5, 10]


def test_renamed_mob_is_found_by_its_current_name():
    assert find_families(FAMILIES, "hub guardian")[0]["ids"] == ["guardian_defender_45"]


def test_exact_name_wins_over_partial_matches():
    assert names(find_families(FAMILIES, "zombie")) == ["Zombie"]
    assert names(find_families(FAMILIES, "zomb")) == ["Zombie", "Zombie Villager"]
    assert find_families(FAMILIES, "'") == []


@pytest.mark.parametrize("text, mob, player", [
    ("lord jawbus", "Lord Jawbus", None),
    ("lord jawbus Steve", "Lord Jawbus", "Steve"),
    ("jawbus Steve", "Lord Jawbus", "Steve"),
    ("zombie villager", "Zombie Villager", None),
    ("zombie Steve", "Zombie", "Steve"),
])
def test_split_mob_and_player(text, mob, player):
    families, found_player = split_mob_and_player(FAMILIES, text.split())
    assert (names(families), found_player) == ([mob], player)


@pytest.mark.parametrize("kills, expected", [
    ({}, (0, 0, 10)),
    ({"zombie_1": 6, "zombie_2": 4, "last_killed_mob": "zombie_1"}, (10, 1, 10)),
    ({"zombie_1": 1000}, (1000, 3, None)),
])
def test_bestiary_tier(kills, expected):
    assert calculate_bestiary_tier(find_families(FAMILIES, "zombie")[0], kills) == expected


@pytest.fixture
def run(monkeypatch):
    """Runs a command with a fake API and returns what it said."""
    cog = game_commands.GameCommands(SimpleNamespace(startup_messages=[]))
    said = []
    member = {
        "bestiary": {"kills": {"zombie_1": 12, "enderman_1": 60, "last_killed_mob": "zombie_1"}},
        "player_stats": {"pets": {"milestone": {"sea_creatures_killed": 12345}}},
    }

    async def get_families():
        return FAMILIES

    async def get_info(username):
        return "id", {"linked-uuid": "Linked"}.get(username, username)

    async def hypixel_request(url):
        return {"success": True, "profiles": [{"cute_name": "Apple", "selected": True, "members": {"id": member}}]}

    async def send_chat_message(name, content, **kwargs):
        said.append(content)

    async def reply_in_discord(embed):
        said.append(embed.description)

    monkeypatch.setattr(cog, "get_bestiary_families", get_families)
    monkeypatch.setattr(cog, "get_info", get_info)
    monkeypatch.setattr(cog, "hypixel_request", hypixel_request)
    monkeypatch.setattr(cog, "send_chat_message", send_chat_message)
    monkeypatch.setattr(cog, "reply_in_discord", reply_in_discord)
    monkeypatch.setattr(game_commands, "get_linked_uuid", {1: "linked-uuid"}.get)

    def run(message, discord_user=None):
        async def main():
            cog.last_command = None
            if discord_user is None:
                return await cog.process_command("Alex", message)
            interaction = SimpleNamespace(
                user=MagicMock(id=discord_user), channel_id=1, response=AsyncMock(), edit_original_response=AsyncMock()
            )
            command, *words = message.split()
            await cog.run_from_discord(interaction, command, words)
        asyncio.run(main())
        return said.pop()

    return run


def test_bestiary_command(run):
    assert run("be zombie") == "Alex (Apple): Zombie 1/3 (12 kills) - Next tier in 8 kills"
    assert run("bestiary zombie Steve").startswith("Steve (Apple): Zombie 1/3")
    assert run("be enderman") == (
        "Alex (Apple): Enderman (Hub) 3/3 (60 kills) - Max tier reached"
        " / Enderman (The End) 0/4 (0 kills) - Next tier in 10 kills"
    )
    assert run("be") == "Usage: !bestiary <mob> (player)"
    assert run("be herobrine") == "Unknown mob: herobrine."
    assert run("be zomb") == "Multiple mobs found: Zombie, Zombie Villager."


def test_bestiary_from_discord_uses_the_linked_account(run):
    assert run("bestiary zombie", discord_user=1).startswith("Linked (Apple): Zombie")
    assert run("bestiary zombie Steve", discord_user=1).startswith("Steve (Apple): Zombie")
    assert run("bestiary", discord_user=1).startswith("Usage:")
    assert "isn't linked" in run("bestiary zombie", discord_user=2)
    assert run("bestiary zombie Steve", discord_user=2).startswith("Steve (Apple): Zombie")


def test_sckills_command(run):
    assert run("sckills") == "Alex (Apple): 12,345 sea creature kills."
    assert run("sckills Steve") == "Steve (Apple): 12,345 sea creature kills."
    assert run("sckills", discord_user=1) == "Linked (Apple): 12,345 sea creature kills."
