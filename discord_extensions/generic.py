import discord
from discord import app_commands
from discord.ext import commands
from core.config import DiscordConfig

HELP_EMBED = discord.Embed(
    title="Bridge Bot | Help Commands",
    description="``< >`` = Required arguments\n``[ ]`` = Optional arguments",
    colour=0x1ABC9C
)
HELP_EMBED.add_field(
    name="Command Prefix",
    value=f"Discord: ``/`` (slash commands, ``{DiscordConfig.prefix}`` still works)\nIn-game: ``{DiscordConfig.prefix}``"
)
HELP_EMBED.add_field(
    name="Discord Commands",
    value="``/invite <username>`` Invites the user to the guild\n"
          "``/promote <username>`` Promotes the given user\n"
          "``/demote <username>`` Demotes the given user\n"
          "``/setrank <username> <rank>`` Sets the given user to a specific rank\n"
          "``/kick <username> <reason>`` Kicks the given user\n"
          "``/mute <username> <time>`` Mutes the user for a specific time\n"
          "``/unmute <username>`` Unmutes the user\n"
          "``/notifications`` Toggles join / leave notifications\n"
          "``/online`` Shows the online members\n"
          "``/list`` Shows the list of members\n"
          "``/top [days_ago]`` Shows experience ranking of members for the day\n"
          "``/info`` Shows guild information\n"
          "``/log [params]`` Shows guild audit logs\n"
          "``/relog`` Relogs the Minecraft bot\n"
          "``/override <command>`` Forces the bot to use a given command\n"
          "``/toggleaccept`` Toggles auto accepting members joining the guild\n"
          "``/toggleinvites`` Toggles hiding guild invite messages (Owner only)\n"
          "``/config`` Shows current bot configuration (Owner only)",
    inline=False
)
HELP_EMBED.add_field(
    name="Info",
    value="Guild Channel: " + (f"<#{DiscordConfig.channel}>" if DiscordConfig.channel else "❌") + "\n" +
          "Officer Channel: " + (f"<#{DiscordConfig.officerChannel}>" if DiscordConfig.officerChannel else "❌") + "\n" +
          "Command Role: " + (f"<@&{DiscordConfig.commandRole}>" if DiscordConfig.commandRole else "❌") + "\n" +
          "Override Role: " + (f"<@&{DiscordConfig.overrideRole}>" if DiscordConfig.overrideRole else "❌") + "\n",
    inline=False
)


class Generic(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(description="Shows the bridge bot's commands")
    async def help(self, interaction: discord.Interaction):
        HELP_EMBED.timestamp = interaction.created_at
        await interaction.response.send_message(embed=HELP_EMBED)


async def setup(bot):
    await bot.add_cog(Generic(bot))
