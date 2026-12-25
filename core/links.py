"""Reads the Discord <-> Minecraft links that CastersUtility's /link command saves."""
import json

LINKS_FILE = "/root/link/links.json"
# /link belongs to CastersUtility, so its command ID can't be looked up from this bot
LINK_COMMAND_MENTION = "</link:1585881800230576250>"


def get_linked_uuid(discord_id: int, path: str = LINKS_FILE) -> str | None:
    """The UUID of the Minecraft account the Discord user has linked, if any."""
    try:
        with open(path, "r", encoding="utf-8") as file:
            links = json.load(file)
    except FileNotFoundError:
        return None
    link = links.get(str(discord_id))
    return link["uuid"] if link else None
