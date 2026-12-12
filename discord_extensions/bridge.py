import asyncio

import discord
from discord import app_commands
from discord.ext import commands
from core.config import DiscordConfig, SettingsConfig
from core.checks import has_command_role


def channel_cooldown(rate: int, per: float):
    """A cooldown shared by everyone in the channel, like the old prefix commands had."""
    return app_commands.checks.cooldown(rate, per, key=lambda i: i.channel_id)


class Bridge(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.date_limit = SettingsConfig.dateLimit
        if self.date_limit < 0:
            self.date_limit = 30

    @staticmethod
    def _embed(description, color):
        return discord.Embed(description=description, color=color)

    async def _send_info_command(self, interaction: discord.Interaction, command: str):
        """Runs a /guild command whose output is bridged to the guild channel."""
        name = command.split(" ")[0]
        description = f"Sent the `/guild {name}` command."
        if interaction.channel_id != DiscordConfig.channel:
            description += f" Output will appear in <#{DiscordConfig.channel}>."
        await interaction.response.send_message(
            embed=self._embed(description, discord.Color.blurple()),
            ephemeral=True,
        )
        await self.bot.mineflayer_bot.chat("/g " + command)

    @app_commands.command(description="Invites the user to the guild")
    @app_commands.describe(username="Minecraft username")
    @has_command_role
    async def invite(self, interaction: discord.Interaction, username: str):
        await interaction.response.send_message(
            embed=self._embed("Sending invite command...", discord.Color.gold())
        )
        result = await self.bot.send_invite(username)
        await self.bot.send_debug_message(f"Invite to {username}: {result}")
        if not result[0] and result[1] == "timeout":
            embed = self._embed("Something went wrong trying to send an invite.", discord.Color.red())
        elif not result[0]:
            embed = self._embed(f"Could not invite {username} to the guild.", discord.Color.red())
        else:
            embed = self._embed(f"Invited {username} to the guild!", discord.Color.green())
        await interaction.edit_original_response(embed=embed)

    @app_commands.command(description="Kicks the user from the guild")
    @app_commands.describe(username="Minecraft username", reason="Reason for the kick")
    @has_command_role
    async def kick(self, interaction: discord.Interaction, username: str, reason: str):
        await interaction.response.send_message(
            embed=self._embed("Sending kick command...", discord.Color.gold())
        )
        await self.bot.mineflayer_bot.chat("/g kick " + username + " " + reason)
        try:
            username = await self.bot.wait_for(
                "hypixel_guild_member_kick",
                check=lambda m: m.lower() == username.lower(),
                timeout=5
            )
        except asyncio.TimeoutError:
            embed = self._embed(f"Could not confirm if {username} was kicked.", discord.Color.red())
        else:
            embed = self._embed(f"Kicked {username} from the guild.", discord.Color.green())
        await interaction.edit_original_response(embed=embed)

    @app_commands.command(description="Mutes the user for a specific time")
    @app_commands.describe(username="Minecraft username", time="Duration, for example 30m, 1h or 1d")
    @has_command_role
    async def mute(self, interaction: discord.Interaction, username: str, time: str):
        await interaction.response.send_message(
            embed=self._embed("Sending mute command...", discord.Color.gold())
        )
        await self.bot.mineflayer_bot.chat("/g mute " + username + " " + time)
        try:
            res = await self.bot.wait_for(
                "hypixel_guild_member_muted",
                check=lambda p, m, d: m.lower() == username.lower(),
                timeout=5
            )
        except asyncio.TimeoutError:
            embed = self._embed(f"Could not confirm if {username} was muted.", discord.Color.red())
        else:
            embed = self._embed(f"Muted {username} for {res[2]}.", discord.Color.green())
        await interaction.edit_original_response(embed=embed)

    @app_commands.command(description="Unmutes the user")
    @app_commands.describe(username="Minecraft username")
    @has_command_role
    async def unmute(self, interaction: discord.Interaction, username: str):
        await interaction.response.send_message(
            embed=self._embed("Sending unmute command...", discord.Color.gold())
        )
        await self.bot.mineflayer_bot.chat("/g unmute " + username)
        try:
            await self.bot.wait_for(
                "hypixel_guild_member_unmuted",
                check=lambda p, m: m.lower() == username.lower(),
                timeout=5
            )
        except asyncio.TimeoutError:
            embed = self._embed(f"Could not confirm if {username} was unmuted.", discord.Color.red())
        else:
            embed = self._embed(f"Unmuted {username}.", discord.Color.green())
        await interaction.edit_original_response(embed=embed)

    @app_commands.command(description="Sets the user to a specific rank")
    @app_commands.describe(username="Minecraft username", rank="Guild rank to set")
    @has_command_role
    async def setrank(self, interaction: discord.Interaction, username: str, rank: str):
        await interaction.response.send_message(
            embed=self._embed("Sending setrank command...", discord.Color.gold())
        )
        await self.bot.mineflayer_bot.chat("/g setrank " + username + " " + rank)

        def check(player, from_rank, to_rank):
            return player.lower() == username.lower() and to_rank.lower() == rank.lower()

        waiters = [
            asyncio.create_task(self.bot.wait_for(event, check=check))
            for event in ("hypixel_guild_member_demote", "hypixel_guild_member_promote")
        ]
        done, pending = await asyncio.wait(waiters, timeout=10, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        if not done:
            embed = self._embed(f"Could not confirm if {username} was set to {rank}.", discord.Color.red())
        else:
            player, from_rank, to_rank = done.pop().result()
            embed = self._embed(
                f"{player}'s rank was changed from {from_rank} to {to_rank}.", discord.Color.green()
            )
        await interaction.edit_original_response(embed=embed)

    @app_commands.command(description="Promotes the user")
    @app_commands.describe(username="Minecraft username")
    @has_command_role
    async def promote(self, interaction: discord.Interaction, username: str):
        await interaction.response.send_message(
            embed=self._embed("Sending promote command...", discord.Color.gold())
        )
        await self.bot.mineflayer_bot.chat("/g promote " + username)
        try:
            username, from_rank, to_rank = await self.bot.wait_for(
                "hypixel_guild_member_promote",
                check=lambda p, f, t: p.lower() == username.lower(),
                timeout=5
            )
        except asyncio.TimeoutError:
            embed = self._embed(f"Could not confirm if {username} was promoted.", discord.Color.red())
        else:
            embed = self._embed(f"Promoted {username} from {from_rank} to {to_rank}.", discord.Color.green())
        await interaction.edit_original_response(embed=embed)

    @app_commands.command(description="Demotes the user")
    @app_commands.describe(username="Minecraft username")
    @has_command_role
    async def demote(self, interaction: discord.Interaction, username: str):
        await interaction.response.send_message(
            embed=self._embed("Sending demote command...", discord.Color.gold())
        )
        await self.bot.mineflayer_bot.chat("/g demote " + username)
        try:
            username, from_rank, to_rank = await self.bot.wait_for(
                "hypixel_guild_member_demote",
                check=lambda p, f, t: p.lower() == username.lower(),
                timeout=5
            )
        except asyncio.TimeoutError:
            embed = self._embed(f"Could not confirm if {username} was demoted.", discord.Color.red())
        else:
            embed = self._embed(f"Demoted {username} from {from_rank} to {to_rank}.", discord.Color.red())
        await interaction.edit_original_response(embed=embed)

    @app_commands.command(description="Shows the online members")
    @channel_cooldown(1, 5)
    async def online(self, interaction: discord.Interaction):
        await self._send_info_command(interaction, "online")

    @app_commands.command(name="list", description="Shows the list of members")
    @channel_cooldown(1, 5)
    async def _list(self, interaction: discord.Interaction):
        await self._send_info_command(interaction, "list")

    @app_commands.command(description="Shows the experience ranking of members")
    @app_commands.describe(days_ago="How many days back to look (0 = today)")
    @channel_cooldown(1, 5)
    async def top(self, interaction: discord.Interaction, days_ago: int = 0):
        if not 0 <= days_ago <= self.date_limit:
            await interaction.response.send_message(
                embed=self._embed(f"Can only view {self.date_limit} days of history.", discord.Color.red()),
                ephemeral=True,
            )
            return
        await self._send_info_command(interaction, f"top {days_ago}")

    @app_commands.command(description="Shows guild information")
    @channel_cooldown(1, 5)
    async def info(self, interaction: discord.Interaction):
        await self._send_info_command(interaction, "info")

    @app_commands.command(description="Shows the guild audit log")
    @app_commands.describe(params="Optional player name and/or page number")
    @channel_cooldown(1, 3)
    @has_command_role
    async def log(self, interaction: discord.Interaction, params: str = ""):
        if DiscordConfig.officerChannel is not None and interaction.channel_id != DiscordConfig.officerChannel:
            await interaction.response.send_message(
                embed=self._embed(
                    f"The log command must be used in the officer channel: <#{DiscordConfig.officerChannel}>.",
                    discord.Color.red()
                ),
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            embed=self._embed("Sent the `/guild log` command.", discord.Color.blurple()),
            ephemeral=True,
        )
        await self.bot.mineflayer_bot.chat(("/g log " + params).strip())


async def setup(bot):
    await bot.add_cog(Bridge(bot))
