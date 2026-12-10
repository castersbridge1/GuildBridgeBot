"""
Skill level calculations.
"""

# XP needed to go from the previous level to this one, for levels 1-50
SKILL_XP_PER_LEVEL = [
    50, 125, 200, 300, 500, 750, 1_000, 1_500, 2_000, 3_500,
    5_000, 7_500, 10_000, 15_000, 20_000, 30_000, 50_000, 75_000, 100_000, 200_000,
    300_000, 400_000, 500_000, 600_000, 700_000, 800_000, 900_000, 1_000_000, 1_100_000, 1_200_000,
    1_300_000, 1_400_000, 1_500_000, 1_600_000, 1_700_000, 1_800_000, 1_900_000, 2_000_000, 2_100_000, 2_200_000,
    2_300_000, 2_400_000, 2_500_000, 2_600_000, 2_750_000, 2_900_000, 3_100_000, 3_400_000, 3_700_000, 4_000_000,
]

FISHING_MAX_LEVEL = 50


def calculate_fishing_level(xp: float):
    """
    Returns (level, xp_into_level, xp_for_next_level).

    At max level, xp_into_level is the overflow XP and xp_for_next_level is None.
    """
    for level, needed in enumerate(SKILL_XP_PER_LEVEL[:FISHING_MAX_LEVEL]):
        if xp < needed:
            return level, xp, needed
        xp -= needed
    return FISHING_MAX_LEVEL, xp, None
