import re

# mob ids per bestiary family, kill caps and tiers, kept up to date by the NEU repo
BESTIARY_URL = "https://raw.githubusercontent.com/NotEnoughUpdates/NotEnoughUpdates-REPO/master/constants/bestiary.json"

# mobs Hypixel renamed that still have their old name in the NEU repo
RENAMED_MOBS = {"Guardian Defender": "Hub Guardian", "Deep Sea Protector": "Outpost Protector"}


def _normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def parse_bestiary(data: dict) -> list[dict]:
    """Flattens the NEU bestiary constants to a list of {name, area, ids, tiers}."""
    families = []

    def add_area(area):
        for mob in area.get("mobs", []):
            brackets = data["brackets"]
            if "bracketType" in mob:
                brackets = data["bracketSets"][mob["bracketType"]]
            name = re.sub("§.", "", mob["name"])
            families.append({
                "name": RENAMED_MOBS.get(name, name),
                "area": re.sub("§.", "", area["name"]),
                "ids": mob["mobs"],
                "tiers": [kills for kills in brackets[str(mob["bracket"])] if kills <= mob["cap"]],
            })
        for value in area.values():
            if isinstance(value, dict):  # subcategories, e.g. fishing -> lava
                add_area(value)

    for key, area in data.items():
        if key not in ("brackets", "bracketSets"):
            add_area(area)
    return families


def find_families(families: list[dict], name: str) -> list[dict]:
    """Returns the families with that exact name, or else all whose name contains it."""
    name = _normalize(name)
    if not name:
        return []
    exact = [f for f in families if _normalize(f["name"]) == name]
    return exact or [f for f in families if name in _normalize(f["name"])]


def split_mob_and_player(families: list[dict], words: list[str]) -> tuple[list[dict], str | None]:
    """Splits "sea walker Steve" into the matching families and the player, who may be left out."""
    found = find_families(families, " ".join(words))
    if found or len(words) < 2:
        return found, None
    return find_families(families, " ".join(words[:-1])), words[-1]


def calculate_bestiary_tier(family: dict, kills: dict) -> tuple[int, int, int | None]:
    """Returns (kills, tier, kills needed for the next tier), the last one is None at max tier."""
    total = sum(kills.get(mob_id, 0) for mob_id in family["ids"])
    for tier, needed in enumerate(family["tiers"]):
        if total < needed:
            return total, tier, needed - total
    return total, len(family["tiers"]), None
