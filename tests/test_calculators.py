import asyncio

import pytest

from extensions.game_commands.classavg_calculator import calculate_classavg
from extensions.game_commands.slayer_calculators import (
    SLAYER_DATA,
    calculate_slayer_level,
    get_kills_needed,
    get_next_slayer_level,
)

CLASSES = ("mage", "archer", "berserk", "healer", "tank")
LVL50_XP = 569809640


@pytest.mark.parametrize(
    "xp, level",
    [
        (0, 0),
        (9, 0),
        (10, 1),
        (29, 1),
        (30, 2),
        (1_000_000, 9),
        (5_000_000, 9),
    ],
)
def test_slayer_level(xp, level):
    # the bot only ever shows the whole part of the level
    assert int(calculate_slayer_level("blaze", xp)) == level


@pytest.mark.parametrize("boss", SLAYER_DATA)
def test_max_xp_gives_max_level(boss):
    levels = SLAYER_DATA[boss]["levels"]

    assert calculate_slayer_level(boss, levels[-1]) == len(levels)


def test_next_slayer_level():
    assert get_next_slayer_level("blaze", 12) == (30, 18)


def test_next_slayer_level_when_maxed():
    assert get_next_slayer_level("blaze", 1_000_000) == (None, None)


def test_kills_needed_rounds_up():
    assert get_kills_needed("blaze", 101) == [21, 5, 2, 1]


@pytest.mark.parametrize(
    "function", [calculate_slayer_level, get_next_slayer_level, get_kills_needed]
)
def test_unknown_boss_raises(function):
    with pytest.raises(ValueError):
        function("dragon", 100)


def member_data(experience):
    classes = {name: {"experience": experience} for name in CLASSES}
    return {"dungeons": {"player_classes": classes}}


def test_classavg_needs_no_runs_at_level_50():
    result = asyncio.run(calculate_classavg(member_data(LVL50_XP)))

    assert result["total_runs"] == 0
    assert result["runs"] == {name: 0 for name in CLASSES}


def test_classavg_total_matches_per_class_runs():
    result = asyncio.run(calculate_classavg({}))

    assert result["total_runs"] > 0
    assert result["total_runs"] == sum(result["runs"].values())


def test_classavg_boosts_reduce_runs():
    normal = asyncio.run(calculate_classavg({}))
    boosted = asyncio.run(calculate_classavg({}, global_boost=0.2, mayor_boost=0.5))

    assert boosted["total_runs"] < normal["total_runs"]
