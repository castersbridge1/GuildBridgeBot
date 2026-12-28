"""
Adds commands that can be run in-game.

Uses the Hypixel API.
"""

import aiohttp
import asyncio
import contextvars
import traceback
import time
import re

from core.colors import Color

import discord
from discord import app_commands
from discord.ext import commands
from core.config import ExtensionConfig, ConfigKey, DiscordConfig, HypixelAPIConfig
from core.links import LINK_COMMAND_MENTION, get_linked_uuid
from discord_extensions.generic import HELP_EMBED

from .slayer_calculators import calculate_slayer_level, get_next_slayer_level, get_kills_needed

from .bestiary_calculators import BESTIARY_URL, calculate_bestiary_tier, parse_bestiary, split_mob_and_player
from .classavg_calculator import calculate_classavg
from .skill_calculators import calculate_fishing_level

from hashlib import sha256
from urllib.parse import quote


class GameCommandConfig(ExtensionConfig, base_key="game_commands"):
    hypixel_api_key: str | None = ConfigKey(str, default=None)
    enabled_commands: list = ConfigKey(list, default=[], list_type=str)
    use_antispam: bool = ConfigKey(bool, default=False)
    command_cooldown: float = ConfigKey(float, default=5.0)  # seconds

PREFIX = DiscordConfig.prefix
# The slash (or Discord ! command) being run right now in this task, if any: its output is
# posted as the reply to it, so Discord shows who ran it. In-game commands leave this unset.
_discord_reply: contextvars.ContextVar[dict | None] = contextvars.ContextVar("game_command_discord_reply", default=None)
HELP_FIELD_NAME = "Game Commands"
HELP_DESCRIPTION_LINE = "``( )`` = Optional in-game, and in Discord if you linked your account"

def _is_boost_arg(arg: str) -> bool:
    """Whether a ca50 argument is an XP boost like "m5" or "global" instead of a player or profile."""
    arg = arg.lower()
    return arg in ("m", "g", "mayor", "global") or re.fullmatch(r"[mg]\d+(?:\.\d+)?%?", arg) is not None

def _fmt_coins(value: float) -> str:
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:,.2f}B"
    if value >= 1_000_000:
        return f"{value / 1_000_000:,.2f}M"
    if value >= 1_000:
        return f"{value / 1_000:,.2f}K"
    return f"{value:,.0f}"

_networth_lib = None

def _calculate_networth(member: dict, bank: float) -> tuple[float, bool]:
    """Calculates networth with the SkyHelper-Networth npm package. Blocking, run in a thread."""
    global _networth_lib
    if _networth_lib is None:
        from javascript import require
        _networth_lib = require("skyhelper-networth", "2.12.1")  # installed on first use
    lib = _networth_lib
    # fetch prices ourselves, the library passes these arguments in the wrong order internally
    prices = lib.getPrices(True, 300_000, 3, timeout=30)
    calculator = lib.ProfileNetworthCalculator(member, None, bank)
    result = calculator.getNetworth({"prices": prices, "onlyNetworth": True}, timeout=30)
    return float(result.networth), bool(result.noInventory)

COMMAND_INFO = {
    "help": {
        "description": "Get help on commands.",
        "usage": f"{PREFIX}help [command]",
    },
    "level": {
        "description": "Get the level of a player.",
        "usage": f"{PREFIX}level (player) [profile]",
    },
    "slayers": {
        "description": "Get the slayer levels of a player.",
        "usage": f"{PREFIX}slayers (player) [profile] [boss]",
    },
    "ca50": {
        "description": "Get the missing M7 runs for a player to reach Class Average 50.",
        "usage": f"{PREFIX}ca50 (player) [profile] [m<mayor%>] [g<global%>]",
    },
    "networth": {
        "description": "Get the networth of a player.",
        "usage": f"{PREFIX}networth (player) [profile]",
    },
    "nw": {
        "description": "Alias for networth.",
        "usage": f"{PREFIX}nw (player) [profile]",
    },
    "skycrypt": {
        "description": "Get a link to a player's SkyCrypt page (sent in Discord).",
        "usage": f"{PREFIX}skycrypt (player) [profile]",
    },
    "overflow": {
        "description": "Get the fishing overflow XP of a player, or their level if below 50.",
        "usage": f"{PREFIX}overflow (player) [profile]",
    },
    "bestiary": {
        "description": "Get the bestiary kills and tier of a player for a mob.",
        "usage": f"{PREFIX}bestiary <mob> [player]",
    },
    "be": {
        "description": "Alias for bestiary.",
        "usage": f"{PREFIX}be <mob> [player]",
    },
    "sckills": {
        "description": "Get the total sea creature kills of a player.",
        "usage": f"{PREFIX}sckills (player) [profile]",
    },
}

class GameCommands(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        valid_commands = {
            "level": self.level,
            "slayers": self.slayers,
            "ca50": self.ca50,
            "networth": self.networth,
            "nw": self.networth,
            "skycrypt": self.skycrypt,
            "overflow": self.overflow,
            "bestiary": self.bestiary,
            "be": self.bestiary,
            "sckills": self.sckills,
        }
        cmd_list = list(GameCommandConfig.enabled_commands)
        if not GameCommandConfig.enabled_commands:
            print(f"{Color.MAGENTA}Game Commands{Color.RESET} > No commands enabled, defaulting to all.")
            cmd_list = list(valid_commands.keys())
        self.commands = {k: v for k, v in valid_commands.items() if k in cmd_list}
        self.commands["help"] = self.help  # always add help command
        for command in cmd_list:
            if command not in self.commands:
                print(f"{Color.MAGENTA}Game Commands{Color.RESET} > {Color.YELLOW}[WARNING]{Color.RESET} Command '{command}' is not valid and will be ignored.")
        for command in valid_commands.keys():
            if command not in cmd_list:
                print(f"{Color.MAGENTA}Game Commands{Color.RESET} > Command '{command}' is disabled.")
        self.session = None
        self.bestiary_families = None
        self.bestiary_fetched_at = 0
        self.index = 0
        self.last_command = None
        HELP_EMBED.description += "\n" + HELP_DESCRIPTION_LINE
        HELP_EMBED.insert_field_at(
            2,
            name=HELP_FIELD_NAME,
            value=f"In-game with ``{PREFIX}``, in Discord as slash commands (``/level``, ...)\n" + "\n".join(
                [f"``{v['usage']}`` {v['description']}" for k, v in COMMAND_INFO.items() if k in cmd_list]
            ),
            inline=False
        )
        if GameCommandConfig.hypixel_api_key and not HypixelAPIConfig.key:
            self.bot.startup_messages.append("[WARNING] Game Commands: The GAME_COMMANDS_HYPIXEL_API_KEY setting is deprecated and may be removed soon. Use HYPIXEL_API_KEY instead.")
            print(f"{Color.MAGENTA}Game Commands{Color.RESET} > {Color.YELLOW}[WARNING]{Color.RESET} The GAME_COMMANDS_HYPIXEL_API_KEY setting is deprecated and may be removed soon. Use HYPIXEL_API_KEY instead.")


    @property
    def hypixel_api_key(self):
        if HypixelAPIConfig.key:
            return HypixelAPIConfig.key
        return GameCommandConfig.hypixel_api_key

    @property
    def hypixel_api_url(self):
        return HypixelAPIConfig.url

    @property
    def antispam(self):
        self.index += 1
        return sha256(str(self.index).encode()).hexdigest()[:10]

    async def send_chat_message(self, name, content, *, officer: bool = False, head: str = None):
        cmd = ("/oc " if officer else "/gc ")
        msg = f"[CMD] {name}: {content}"
        if GameCommandConfig.use_antispam:
            msg += f" / {self.antispam}"
        await self.bot.mineflayer_bot.chat(cmd + msg)
        try:
            await self.bot.wait_for("hypixel_guild_message_send_failed", timeout=1)
            print("Command output blocked.")
        except asyncio.TimeoutError:
            pass
        else:
            while True:
                await self.bot.mineflayer_bot.chat(cmd + "Output blocked, check Discord. / " + self.antispam)
                try:
                    await self.bot.wait_for("hypixel_guild_message_send_failed", timeout=1)
                except asyncio.TimeoutError:
                    break
        if not await self.reply_in_discord(embed=discord.Embed(description=content, colour=0x1ABC9C)):
            await self.bot.send_user_message(name, content, officer=officer, command=True, head=head)

    async def reply_in_discord(self, **kwargs) -> bool:
        """Posts output as the reply to the Discord command being run, if there is one."""
        state = _discord_reply.get()
        if state is None:
            return False
        try:
            await state["interaction"].followup.send(allowed_mentions=discord.AllowedMentions.none(), **kwargs)
        except discord.HTTPException as e:
            print(f"{Color.MAGENTA}Game Commands{Color.RESET} > Failed to reply in Discord: {e}")
            return False
        state["replied"] = True
        return True

    def cooldown_remaining(self) -> float:
        if self.last_command is None:
            return 0.0
        return max(0.0, GameCommandConfig.command_cooldown - (time.time() - self.last_command))

    async def process_command(self, name, message, *, officer: bool = False, head: str = None):
        command = message.split(" ")[0]
        args = message.split(" ")[1:]
        await self.run_command(name, command, args, officer=officer, head=head)

    async def run_command(self, name, command, args, *, officer: bool = False, head: str = None):
        if self.cooldown_remaining() > 0:
            return
        self.last_command = time.time()
        try:
            cmd = self.commands.get(command)
            if cmd:
                await cmd(name, args, officer=officer, head=head)
            else:
                await self.unknown_command(name, args, officer=officer, head=head)
        except Exception as e:
            await self.send_chat_message(name, f"Error processing command '{command}': {str(e)}", officer=officer, head=head)
            print(f"{Color.MAGENTA}Game Commands{Color.RESET} > {Color.RED}[ERROR]{Color.RESET} Error processing command '{command}' from {name}: {e}")
            tb = traceback.format_exc()
            for line in tb.splitlines():
                print(f"{Color.MAGENTA}Game Commands{Color.RESET} > {Color.RED}[ERROR]{Color.RESET} {line}")

    @commands.Cog.listener()
    async def on_hypixel_guild_message(self, name, message, *, head: str = None):
        if not message.startswith(PREFIX):
            return
        await self.process_command(name, message[1:], head=head)

    @commands.Cog.listener()
    async def on_hypixel_guild_officer_message(self, name, message, *, head: str = None):
        if not message.startswith(PREFIX):
            return
        await self.process_command(name, message[1:], officer=True, head=head)

    # discord invocation (slash commands)
    async def run_from_discord(self, interaction: discord.Interaction, command: str, args: list):
        # the player comes first: slash commands pass None if it was left out, "!" commands just have no word for it
        no_player = not args or args[0] is None or (command == "ca50" and _is_boost_arg(args[0]))
        args = [str(arg) for arg in args if arg is not None and str(arg) != ""]
        if command not in self.commands:
            return await interaction.response.send_message(f"The `{command}` command is disabled.", ephemeral=True)
        remaining = self.cooldown_remaining()
        if remaining > 0:
            return await interaction.response.send_message(
                f"Game commands are on cooldown. Try again in {remaining:.1f} seconds.", ephemeral=True
            )
        if no_player:
            uuid = get_linked_uuid(interaction.user.id)
            if uuid is None:
                return await interaction.response.send_message(
                    embed=discord.Embed(
                        description=f"Your Minecraft account isn't linked. Use {LINK_COMMAND_MENTION} to link it, "
                                    "or specify a username.",
                        color=discord.Color.red(),
                    ),
                    ephemeral=True,
                )
            args.insert(0, uuid)
        officer = interaction.channel_id == DiscordConfig.officerChannel
        await interaction.response.defer(thinking=True)
        print(f"{Color.MAGENTA}Game Commands{Color.RESET} > Invoking from Discord")
        state = {"interaction": interaction, "replied": False}
        token = _discord_reply.set(state)
        try:
            await self.run_command(
                "@" + interaction.user.name, command, args,
                officer=officer, head=interaction.user.display_avatar.url,
            )
        finally:
            _discord_reply.reset(token)
        if not state["replied"]:
            await interaction.edit_original_response(content="The command didn't return anything.")

    @app_commands.command(name="level", description=COMMAND_INFO["level"]["description"])
    @app_commands.describe(player="Minecraft username, defaults to your linked account", profile="SkyBlock profile name")
    async def level_slash(self, interaction: discord.Interaction, player: str = None, profile: str = None):
        await self.run_from_discord(interaction, "level", [player, profile])

    @app_commands.command(name="slayers", description=COMMAND_INFO["slayers"]["description"])
    @app_commands.describe(player="Minecraft username, defaults to your linked account", profile="SkyBlock profile name", boss="Only show this slayer boss")
    async def slayers_slash(self, interaction: discord.Interaction, player: str = None, profile: str = None, boss: str = None):
        if boss is not None and profile is None:
            return await interaction.response.send_message(
                "Please also pick a profile when choosing a boss.", ephemeral=True
            )
        await self.run_from_discord(interaction, "slayers", [player, profile, boss])

    @app_commands.command(name="ca50", description=COMMAND_INFO["ca50"]["description"])
    @app_commands.describe(
        player="Minecraft username, defaults to your linked account", profile="SkyBlock profile name",
        mayor="Mayor XP boost in percent", global_boost="Global XP boost in percent",
    )
    async def ca50_slash(
        self, interaction: discord.Interaction, player: str = None, profile: str = None,
        mayor: float = None, global_boost: float = None,
    ):
        args = [player, profile]
        if mayor is not None:
            args.append(f"m{mayor:g}")
        if global_boost is not None:
            args.append(f"g{global_boost:g}")
        await self.run_from_discord(interaction, "ca50", args)

    @app_commands.command(name="networth", description=COMMAND_INFO["networth"]["description"])
    @app_commands.describe(player="Minecraft username, defaults to your linked account", profile="SkyBlock profile name")
    async def networth_slash(self, interaction: discord.Interaction, player: str = None, profile: str = None):
        await self.run_from_discord(interaction, "networth", [player, profile])

    @app_commands.command(name="skycrypt", description="Get a link to a player's SkyCrypt page.")
    @app_commands.describe(player="Minecraft username, defaults to your linked account", profile="SkyBlock profile name")
    async def skycrypt_slash(self, interaction: discord.Interaction, player: str = None, profile: str = None):
        await self.run_from_discord(interaction, "skycrypt", [player, profile])

    @app_commands.command(name="overflow", description=COMMAND_INFO["overflow"]["description"])
    @app_commands.describe(player="Minecraft username, defaults to your linked account", profile="SkyBlock profile name")
    async def overflow_slash(self, interaction: discord.Interaction, player: str = None, profile: str = None):
        await self.run_from_discord(interaction, "overflow", [player, profile])

    @app_commands.command(name="bestiary", description=COMMAND_INFO["bestiary"]["description"])
    @app_commands.describe(mob="Mob name, e.g. Sea Walker", username="Minecraft username, defaults to your name in this server")
    async def bestiary_slash(self, interaction: discord.Interaction, mob: str, username: str = None):
        await self.run_from_discord(interaction, "bestiary", [mob, username])

    @app_commands.command(name="sckills", description=COMMAND_INFO["sckills"]["description"])
    @app_commands.describe(player="Minecraft username", profile="SkyBlock profile name")
    async def sckills_slash(self, interaction: discord.Interaction, player: str, profile: str = None):
        await self.run_from_discord(interaction, "sckills", [player, profile])

    async def hypixel_request(self, *args, **kwargs):
        if "headers" not in kwargs:  
            kwargs["headers"] = {"API-Key": self.hypixel_api_key}
        else:
            kwargs["headers"]["API-Key"] = self.hypixel_api_key
        if self.session is None:
            self.session = aiohttp.ClientSession()
        async with self.session.get(*args, **kwargs) as resp:
            data = await resp.json()
            if resp.status not in (200, 404):
                print(f"{Color.MAGENTA}Game Commands{Color.RESET} > {Color.RED}[ERROR]{Color.RESET} Non-OK response from Hypixel: {data}")
            return data
        
    async def cog_unload(self) -> None:
        if self.session is not None:
            await self.session.close()
        for i, field in enumerate(HELP_EMBED.fields):
            if field.name == HELP_FIELD_NAME:
                HELP_EMBED.remove_field(i)
                break
        # remove line from description
        HELP_EMBED.description = "\n".join([line for line in HELP_EMBED.description.splitlines() if not line == HELP_DESCRIPTION_LINE])

    async def get_info(self, player):
        """The UUID and username of a player, given either of them."""
        # usernames have at most 16 characters
        path = player if len(player) == 32 else f"name/{player}"
        if self.session is None:
            self.session = aiohttp.ClientSession()
        async with self.session.get(f"https://api.minecraftservices.com/minecraft/profile/lookup/{path}") as resp:
            resp.raise_for_status()
            data = await resp.json()
            return data["id"], data["name"]

    async def get_bestiary_families(self):
        # new mobs are added with SkyBlock updates, so refresh once a day
        if self.bestiary_families is None or time.time() - self.bestiary_fetched_at > 86400:
            if self.session is None:
                self.session = aiohttp.ClientSession()
            try:
                async with self.session.get(BESTIARY_URL) as resp:
                    resp.raise_for_status()
                    self.bestiary_families = parse_bestiary(await resp.json(content_type=None))
            except Exception as e:
                if self.bestiary_families is None:
                    raise
                print(f"{Color.MAGENTA}Game Commands{Color.RESET} > Failed to refresh the bestiary data: {e}")
            self.bestiary_fetched_at = time.time()
        return self.bestiary_families

    async def get_member(self, player, profile, chat_msg):
        """Returns (player name, profile name, member data), or None after telling the user what went wrong."""
        try:
            uuid, player = await self.get_info(player)
        except aiohttp.ClientResponseError as e:
            if e.status == 404:
                return await chat_msg(f"{player} does not exist.")
            raise
        data = await self.hypixel_request(f"{self.hypixel_api_url}/skyblock/profiles?uuid={uuid}")
        if not data.get("success"):
            return await chat_msg(f"Failed to get {player}'s profile.")
        profiles = data["profiles"]
        if not profiles:
            return await chat_msg(f"{player} has no profiles.")
        if profile is None:
            profile = next((p for p in profiles if p.get("selected")), profiles[0])
        else:
            profile = next((p for p in profiles if p["cute_name"].lower() == profile.lower()), None)
            if profile is None:
                return await chat_msg(f"Invalid profile: {', '.join([p['cute_name'] for p in profiles])}.")
        member = profile["members"].get(uuid)
        if member is None:
            return await chat_msg(f"{player} is not in the profile.")
        return player, profile["cute_name"], member

    # commands
    async def unknown_command(self, name, args, *, officer: bool = False, head: str = None):
        return
    
    async def help(self, name, args, *, officer: bool = False, head: str = None):
        chat_msg = lambda msg: self.send_chat_message(name, msg, officer=officer, head=head)
        if len(args) == 0:
            return await chat_msg("Commands: " + ", ".join([PREFIX + k for k in self.commands.keys()]))
        command = args[0]
        if command not in self.commands:
            return await chat_msg(f"Unknown command: {command}.")
        if command in COMMAND_INFO:
            return await chat_msg(f"{COMMAND_INFO[command]['usage']} - {COMMAND_INFO[command]['description']}")
        return await chat_msg(f"Command '{command}' does not have help information.")

    async def level(self, name, args, *, officer: bool = False, head: str = None):
        chat_msg = lambda msg: self.send_chat_message(name, msg, officer=officer, head=head)
        if len(args) == 0 and name.startswith("@"):
            return await chat_msg(f"Must provide player name for Discord commands.")
        player = args.pop(0) if args else name
        profile = args.pop(0) if args else None
        try:
            uuid, player = await self.get_info(player)
        except aiohttp.ClientResponseError as e:
            if e.status == 404:
                return await chat_msg(f"{player} does not exist.")
            raise
        data = await self.hypixel_request(f"{self.hypixel_api_url}/skyblock/profiles?uuid={uuid}")
        if not data["success"]:
            return await chat_msg(f"Failed to get {player}'s profile.")
        profiles = data["profiles"]
        if not profiles:
            return await chat_msg(f"{player} has no profiles.")
        if profile is None:
            profile = [p for p in profiles if p.get("selected")]
            if not profile:
                profile = profiles
            profile = profile[0]
        else:
            profile = [p for p in profiles if p["cute_name"].lower() == profile.lower()]
            if not profile:
                return await chat_msg(f"Invalid profile: {', '.join([p['cute_name'] for p in profiles])}.")
            profile = profile[0]
        member = profile["members"].get(uuid)
        if member is None:
            return await chat_msg(f"{player} is not in the profile.")
        xp = member.get("leveling", {}).get("experience", 0)
        level, extra = divmod(xp, 100)
        await chat_msg(f"{player} ({profile['cute_name']}): Level {level:,}, {extra}/100 xp to next level.")

    async def skycrypt(self, name, args, *, officer: bool = False, head: str = None):
        chat_msg = lambda msg: self.send_chat_message(name, msg, officer=officer, head=head)
        if len(args) == 0 and name.startswith("@"):
            return await chat_msg("Must provide player name for Discord commands.")
        player = args.pop(0) if args else name
        profile = args.pop(0) if args else None
        try:
            uuid, player = await self.get_info(player)
        except aiohttp.ClientResponseError as e:
            if e.status == 404:
                return await chat_msg(f"{player} does not exist.")
            raise
        url = f"https://sky.shiiyu.moe/stats/{player}"
        if profile is not None:
            url += f"/{quote(profile.capitalize(), safe='')}"
        # Discord only, Hypixel may treat links in guild chat as advertising.
        # Sent as plain content (not an embed) so Discord shows the SkyCrypt link preview.
        if not await self.reply_in_discord(content=url):
            await self.bot.send_user_link(name, url, officer=officer, head=head)

    async def overflow(self, name, args, *, officer: bool = False, head: str = None):
        chat_msg = lambda msg: self.send_chat_message(name, msg, officer=officer, head=head)
        if len(args) == 0 and name.startswith("@"):
            return await chat_msg("Must provide player name for Discord commands.")
        player = args.pop(0) if args else name
        profile = args.pop(0) if args else None
        try:
            uuid, player = await self.get_info(player)
        except aiohttp.ClientResponseError as e:
            if e.status == 404:
                return await chat_msg(f"{player} does not exist.")
            raise
        data = await self.hypixel_request(f"{self.hypixel_api_url}/skyblock/profiles?uuid={uuid}")
        if not data["success"]:
            return await chat_msg(f"Failed to get {player}'s profile.")
        profiles = data["profiles"]
        if not profiles:
            return await chat_msg(f"{player} has no profiles.")
        if profile is None:
            profile = [p for p in profiles if p.get("selected")]
            if not profile:
                profile = profiles
            profile = profile[0]
        else:
            profile = [p for p in profiles if p["cute_name"].lower() == profile.lower()]
            if not profile:
                return await chat_msg(f"Invalid profile: {', '.join([p['cute_name'] for p in profiles])}.")
            profile = profile[0]
        member = profile["members"].get(uuid)
        if member is None:
            return await chat_msg(f"{player} is not in the profile.")
        xp = member.get("player_data", {}).get("experience", {}).get("SKILL_FISHING")
        if xp is None:
            return await chat_msg(f"{player} ({profile['cute_name']}) has no fishing data, their skills API may be disabled.")
        level, progress, needed = calculate_fishing_level(xp)
        if needed is None:
            return await chat_msg(f"{player} ({profile['cute_name']}): Fishing {level}, {int(progress):,} overflow xp.")
        await chat_msg(
            f"{player} ({profile['cute_name']}): Fishing {level}, {int(progress):,}/{needed:,} xp to next level."
        )

    async def bestiary(self, name, args, *, officer: bool = False, head: str = None):
        chat_msg = lambda msg: self.send_chat_message(name, msg, officer=officer, head=head)
        words = " ".join(args).split()
        if not words:
            return await chat_msg(f"Usage: {COMMAND_INFO['bestiary']['usage']}")
        families, player = split_mob_and_player(await self.get_bestiary_families(), words)
        if not families:
            return await chat_msg(f"Unknown mob: {' '.join(words)[:50]}.")
        if len({f["name"] for f in families}) > 1:
            names = list(dict.fromkeys(f["name"] for f in families))
            more = ", ..." if len(names) > 8 else "."
            return await chat_msg(f"Multiple mobs found: {', '.join(names[:8])}{more}")
        if player is None:
            player = name
            if name.startswith("@"):
                # guild members usually go by their Minecraft name in Discord
                player = _discord_reply.get()["interaction"].user.display_name
                if not re.fullmatch(r"\w{1,16}", player, re.ASCII):
                    return await chat_msg("Your name in this server isn't a Minecraft name, please provide a username.")
        result = await self.get_member(player, None, chat_msg)
        if result is None:
            return
        player, profile, member = result
        kills = member.get("bestiary", {}).get("kills")
        if kills is None:
            return await chat_msg(f"{player} ({profile}) has no bestiary data.")
        texts = []
        for family in families:
            total, tier, needed = calculate_bestiary_tier(family, kills)
            # a few mobs exist in two areas with the same name
            area = f" ({family['area']})" if len(families) > 1 else ""
            next_tier = "Max tier reached" if needed is None else f"Next tier in {needed:,} kills"
            texts.append(f"{family['name']}{area} {tier}/{len(family['tiers'])} ({total:,} kills) - {next_tier}")
        await chat_msg(f"{player} ({profile}): {' / '.join(texts)}")

    async def sckills(self, name, args, *, officer: bool = False, head: str = None):
        chat_msg = lambda msg: self.send_chat_message(name, msg, officer=officer, head=head)
        if len(args) == 0 and name.startswith("@"):
            return await chat_msg("Must provide player name for Discord commands.")
        player = args.pop(0) if args else name
        profile = args.pop(0) if args else None
        result = await self.get_member(player, profile, chat_msg)
        if result is None:
            return
        player, profile, member = result
        kills = member.get("player_stats", {}).get("pets", {}).get("milestone", {}).get("sea_creatures_killed", 0)
        await chat_msg(f"{player} ({profile}): {int(kills):,} sea creature kills.")

    async def networth(self, name, args, *, officer: bool = False, head: str = None):
        chat_msg = lambda msg: self.send_chat_message(name, msg, officer=officer, head=head)
        if len(args) == 0 and name.startswith("@"):
            return await chat_msg("Must provide player name for Discord commands.")
        player = args.pop(0) if args else name
        profile = args.pop(0) if args else None
        try:
            uuid, player = await self.get_info(player)
        except aiohttp.ClientResponseError as e:
            if e.status == 404:
                return await chat_msg(f"{player} does not exist.")
            raise
        data = await self.hypixel_request(f"{self.hypixel_api_url}/skyblock/profiles?uuid={uuid}")
        if not data.get("success"):
            return await chat_msg(f"Failed to get {player}'s profile.")
        profiles = data["profiles"]
        if not profiles:
            return await chat_msg(f"{player} has no profiles.")
        if profile is None:
            profile = [p for p in profiles if p.get("selected")]
            if not profile:
                profile = profiles
            profile = profile[0]
        else:
            profile = [p for p in profiles if p["cute_name"].lower() == profile.lower()]
            if not profile:
                return await chat_msg(f"Invalid profile: {', '.join([p['cute_name'] for p in profiles])}.")
            profile = profile[0]
        member = profile["members"].get(uuid)
        if member is None:
            return await chat_msg(f"{player} is not in the profile.")
        bank = profile.get("banking", {}).get("balance", 0)
        try:
            networth, no_inventory = await asyncio.to_thread(_calculate_networth, member, bank)
        except Exception as e:
            print(f"{Color.MAGENTA}Game Commands{Color.RESET} > {Color.RED}[ERROR]{Color.RESET} Networth calculation failed: {e}")
            return await chat_msg(f"Failed to calculate {player}'s networth.")
        msg = f"{player} ({profile['cute_name']}): Networth {_fmt_coins(networth)} coins."
        if no_inventory:
            msg += " (Inventory API disabled)"
        await chat_msg(msg)

    async def slayers(self, name, args, *, officer: bool = False, head: str = None):
        chat_msg = lambda msg: self.send_chat_message(name, msg, officer=officer, head=head)
        if len(args) == 0 and name.startswith("@"):
            return await chat_msg(f"Must provide player name for Discord commands.")
        player = args.pop(0) if args else name
        profile = args.pop(0) if args else None
        selected_slayer = args.pop(0).lower() if args else None
        bosses = ["zombie", "spider", "wolf", "enderman", "blaze", "vampire"]
        if profile in bosses:
            selected_slayer = profile
            profile = None
        try:
            uuid, player = await self.get_info(player)
        except aiohttp.ClientResponseError as e:
            if e.status == 404:
                return await chat_msg(f"{player} does not exist.")
            raise
        data = await self.hypixel_request(f"{self.hypixel_api_url}/skyblock/profiles?uuid={uuid}")
        if not data["success"]:
            return await chat_msg(f"Failed to get {player}'s profile.")
        profiles = data["profiles"]
        if not profiles:
            return await chat_msg(f"{player} has no profiles.")
        if profile is None:
            profile = [p for p in profiles if p.get("selected")]
            if not profile:
                profile = profiles
            profile = profile[0]
        else:
            profile = [p for p in profiles if p["cute_name"].lower() == profile.lower()]
            if not profile:
                return await chat_msg(f"Invalid profile: {', '.join([p['cute_name'] for p in profiles])}.")
            profile = profile[0]
        member = profile["members"].get(uuid)
        if member is None:
            return await chat_msg(f"{player} is not in the profile.")
        slayers = member.get("slayer", {}).get("slayer_bosses")
        if slayers is None:
            return await chat_msg(f"{player} has no slayer data")
        if selected_slayer is None:
            message = f"{player} ({profile['cute_name']}): "
            boss_text = []
            for boss in bosses:
                if boss not in slayers:
                    continue
                xp = slayers[boss].get("xp", 0)
                level = calculate_slayer_level(boss, xp)
                boss_text.append(f"{boss.capitalize()} {int(level)} ({xp:,} xp)")
            if not boss_text:
                return await chat_msg(f"{player} has no slayer data")
            message += " / ".join(boss_text)
            return await chat_msg(message)
        else:
            if selected_slayer not in bosses:
                return await chat_msg(f"Invalid slayer: {', '.join(bosses)}.")
            boss = selected_slayer
            boss_data = slayers.get(selected_slayer)
            if boss_data is None:
                return await chat_msg(f"{player} has no data for {selected_slayer.capitalize()}.")
            message = f"{player} ({profile['cute_name']}): "
            xp = boss_data.get("xp", 0)
            level = calculate_slayer_level(boss, xp)
            next_level, xp_needed = get_next_slayer_level(selected_slayer, xp)
            if next_level is None:
                message += f"{selected_slayer.capitalize()} {int(level)} ({xp:,} xp) - Max level reached"
            else:
                message += f"{selected_slayer.capitalize()} {int(level)} ({xp:,} xp) - Next level in {xp_needed:,} xp (Kills: "
                kills_needed = get_kills_needed(selected_slayer, xp_needed)
                kn = []
                for tier, kills in enumerate(kills_needed):
                    kn.append(f"{kills:,} T{tier+1}")
                message += " / ".join(kn) + ")"
            return await chat_msg(message)
        
    async def ca50(self, name, args, *, officer: bool = False, head: str = None):
        chat_msg = lambda msg: self.send_chat_message(name, msg, officer=officer, head=head)

        args = list(args)

        player_name = None
        if args:
            if not _is_boost_arg(args[0]):
                player_name = args.pop(0)

        profile_name = None
        if args:
            if not _is_boost_arg(args[0]):
                profile_name = args.pop(0)

        if player_name is None and name.startswith("@"):
            return await chat_msg("Must provide player name for Discord commands.")
        elif player_name is None:
            player_name = name

        # Boost Parser
        global_boost = 0.0
        mayor_boost = 0.0
        while args:
            current = args.pop(0).lower()

            m_match = re.fullmatch(r"m(\d+(?:\.\d+)?)%?", current)
            g_match = re.fullmatch(r"g(\d+(?:\.\d+)?)%?", current)

            if m_match:
                mayor_boost = float(m_match.group(1)) / 100.0
                continue

            if g_match:
                global_boost = float(g_match.group(1)) / 100.0
                continue

            if current == "mayor":
                if not args:
                    return await chat_msg("Missing mayor boost value.")
                mayor_boost = float(args.pop(0).replace("%", "")) / 100.0
                continue

            if current == "global":
                if not args:
                    return await chat_msg("Missing global boost value.")
                global_boost = float(args.pop(0).replace("%", "")) / 100.0
                continue

            return await chat_msg(f"Unknown argument: '{current}'.")
        
        # API FETCHING
        try:
            uuid, player_name = await self.get_info(player_name)
        except aiohttp.ClientResponseError as e:
            if e.status == 404:
                return await chat_msg(f"{player_name} does not exist.")
            raise
        data = await self.hypixel_request(
            f"{self.hypixel_api_url}/skyblock/profiles?uuid={uuid}"
        )
        if not data.get("success", False):
            return await chat_msg(f"Failed to get {player_name}'s profile.")
        profiles = data.get("profiles", [])
        if not profiles:
            return await chat_msg(f"{player_name} has no profiles.")

        if profile_name is None:
            selected = [p for p in profiles if p.get("selected")]
            profile_obj = selected[0] if selected else profiles[0]
        else:
            matches = [
                p for p in profiles
                if p.get("cute_name", "").lower() == profile_name.lower()
            ]
            if not matches:
                valid = ", ".join(p.get("cute_name", "Unknown") for p in profiles)
                return await chat_msg(f"Invalid profile: {valid}.")
            profile_obj = matches[0]

        member = profile_obj.get("members", {}).get(uuid)
        if member is None:
            return await chat_msg(f"{player_name} is not in the profile.")

        # Calculation
        result = await calculate_classavg(
            member,
            global_boost=global_boost,
            mayor_boost=mayor_boost,
        )
        order = ["archer", "berserk", "healer", "mage", "tank"]
        details = ", ".join(
            f"{result['runs'][cls]} {cls.capitalize()}"
            for cls in order
            if result["runs"].get(cls, 0) > 0
        )
        if result["total_runs"] == 0:
            return await chat_msg(
                f"{player_name} ({profile_obj['cute_name']}) already has Class Average 50! GG!"
            )
        await chat_msg(
            f"It will take {result['total_runs']:,} M7 runs for {player_name} "
            f"({profile_obj['cute_name']}) to reach Class Average 50 ({details})"
        )