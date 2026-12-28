import asyncio
from types import SimpleNamespace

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
        return "id", username

    async def hypixel_request(url):
        return {"success": True, "profiles": [{"cute_name": "Apple", "selected": True, "members": {"id": member}}]}

    async def send_chat_message(name, content, **kwargs):
        said.append(content)

    monkeypatch.setattr(cog, "get_bestiary_families", get_families)
    monkeypatch.setattr(cog, "get_info", get_info)
    monkeypatch.setattr(cog, "hypixel_request", hypixel_request)
    monkeypatch.setattr(cog, "send_chat_message", send_chat_message)

    def run(message, name="Alex", display_name=None):
        async def main():
            interaction = SimpleNamespace(user=SimpleNamespace(display_name=display_name))
            game_commands._discord_reply.set({"interaction": interaction} if display_name else None)
            cog.last_command = None
            await cog.process_command(name, message)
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
    assert run("be") == "Usage: !bestiary <mob> [player]"
    assert run("be herobrine") == "Unknown mob: herobrine."
    assert run("be zomb") == "Multiple mobs found: Zombie, Zombie Villager."


def test_bestiary_from_discord_defaults_to_the_display_name(run):
    assert run("be zombie", name="@alex", display_name="AlexMC").startswith("AlexMC (Apple)")
    assert "provide a username" in run("be zombie", name="@alex", display_name="Alex | Guild")


def test_sckills_command(run):
    assert run("sckills") == "Alex (Apple): 12,345 sea creature kills."
    assert run("sckills Steve") == "Steve (Apple): 12,345 sea creature kills."
    assert run("sckills", name="@alex", display_name="AlexMC") == "Must provide player name for Discord commands."
