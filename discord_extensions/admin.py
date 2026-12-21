import asyncio
import os

import discord
from discord import app_commands
from discord.ext import commands, tasks
from core.config import DiscordConfig, SettingsConfig, DataConfig, ServerConfig, AccountConfig, RedisConfig
from core.checks import has_override_role, has_command_role, is_owner, format_roles

import json
import aiohttp
from datetime import datetime


class Admin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.check_bot_status.start()

    @staticmethod
    def _persist_setting(key: str, value):
        """Persist a setting change to config.json so it survives restarts."""
        with open("config.json", "r") as f:
            config = json.load(f)

        if "settings" not in config:
            config["settings"] = {}
        config["settings"][key] = value

        with open("config.json", "w") as f:
            json.dump(config, f, indent=4)

    @app_commands.command(description="Toggles guild join / leave notifications")
    @has_override_role
    async def notifications(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=discord.Embed(color=0x1ABC9C, description="`/g notifications` has been sent!"),
            ephemeral=True,
        )
        await self.bot.mineflayer_bot.chat("/g notifications")

    @app_commands.command(description="Toggles auto accepting guild join requests")
    @has_override_role
    async def toggleaccept(self, interaction: discord.Interaction):
        if SettingsConfig.autoaccept:
            embedVar = discord.Embed(
                description=":white_check_mark: Auto accepting guild join requests is now ``off``!"
                )
            SettingsConfig.autoaccept = False
            self._persist_setting("autoaccept", False)
        else:
            embedVar = discord.Embed(description=":white_check_mark: Auto accepting guild join requests is now ``on``!")
            SettingsConfig.autoaccept = True
            self._persist_setting("autoaccept", True)
        await interaction.response.send_message(embed=embedVar)

    @app_commands.command(description="Toggles hiding guild invite messages (Owner only)")
    @is_owner
    async def toggleinvites(self, interaction: discord.Interaction):
        if SettingsConfig.hideInviteMessages:
            embedVar = discord.Embed(
                description=":white_check_mark: Guild invite messages will now be ``shown``!"
            )
            SettingsConfig.hideInviteMessages = False
            self._persist_setting("hideInviteMessages", False)
        else:
            embedVar = discord.Embed(
                description=":white_check_mark: Guild invite messages will now be ``hidden``!"
            )
            SettingsConfig.hideInviteMessages = True
            self._persist_setting("hideInviteMessages", True)
        
        await interaction.response.send_message(embed=embedVar)

    @app_commands.command(description="Toggles printing in-game chat to the console")
    @has_override_role
    async def toggleprintchat(self, interaction: discord.Interaction):
        if SettingsConfig.printChat:
            embedVar = discord.Embed(
                description=":white_check_mark: Chat printing is now ``off``!"
            )
            SettingsConfig.printChat = False
            self._persist_setting("printChat", False)
        else:
            embedVar = discord.Embed(
                description=":white_check_mark: Chat printing is now ``on``!"
            )
            SettingsConfig.printChat = True
            self._persist_setting("printChat", True)

        await interaction.response.send_message(embed=embedVar)
        

    @app_commands.command(description="Relogs the Minecraft bot")
    @has_command_role
    async def relog(self, interaction: discord.Interaction):
        embedVar = discord.Embed(color=0x1ABC9C).set_author(name="Restarting the bot...")
        await interaction.response.send_message(embed=embedVar)
        try:
            self.bot.mineflayer_bot.stop(True)
        except Exception as e:
            print(e)
            embedVar = discord.Embed(color=0x1ABC9C).set_author(name="Error while restarting the bot!")
            await interaction.edit_original_response(embed=embedVar)

    @app_commands.command(description="Forces the bot to run a Minecraft command")
    @app_commands.describe(command="The command to run, without the leading /")
    @has_override_role
    async def override(self, interaction: discord.Interaction, command: str):
        command = command.removeprefix("/")
        embedVar = discord.Embed(color=0x1ABC9C, description=f"`/{command}` has been sent!")
        await interaction.response.send_message(embed=embedVar)
        await self.bot.mineflayer_bot.chat("/" + command)

    @app_commands.command(description="Updates the bot and restarts it")
    @has_override_role
    async def update(self, interaction: discord.Interaction):
        if os.getenv("IS_DOCKER") == "1":
            embedVar = discord.Embed(
                color=discord.Color.red(),
                description=":x: Automatic updating is not supported in Docker deployments!\n"
                            "Instead, you will need to run these commands in your bridge bot server's terminal:\n"
                            "```sh\n"
                            "docker compose -f compose.yml pull\n"
                            "docker compose -f compose.yml up -d\n"
                            "```"
            )
            await interaction.response.send_message(embed=embedVar)
            return
        embedVar = discord.Embed(color=0x1ABC9C).set_author(name="Updating the bot...")
        await interaction.response.send_message(embed=embedVar)
        url = "https://api.github.com/repos/castersbridge1/GuildBridgeBot/commits/main"
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()

                    latest_commit_date = data["commit"]["committer"]["date"]
                    latest_commit_date = datetime.strptime(latest_commit_date, "%Y-%m-%dT%H:%M:%SZ")

                    with open("config.json", "r") as f:
                        config = json.load(f)

                    config["data"]["current_version"] = latest_commit_date.strftime("%Y-%m-%dT%H:%M:%SZ")
                    config["data"]["latest_version"] = latest_commit_date.strftime("%Y-%m-%dT%H:%M:%SZ")

                    with open("config.json", "w") as f:
                        json.dump(config, f, indent=4)

                    DataConfig.current_version = latest_commit_date.strftime("%Y-%m-%dT%H:%M:%SZ")
                    DataConfig.latest_version = latest_commit_date.strftime("%Y-%m-%dT%H:%M:%SZ")

                    print(f"Updated config.json with latest commit date: {latest_commit_date}")
                else:
                    print(f"Failed to check for updates. HTTP Status: {response.status}")

        os.system("git pull")
        await self.bot.close()
        await asyncio.sleep(10)

    @app_commands.command(description="Reloads the bot's extensions")
    @has_override_role
    async def reload(self, interaction: discord.Interaction):
        embedVar = discord.Embed(color=0x1ABC9C).set_author(name="Reloading extensions...")
        await interaction.response.send_message(embed=embedVar)
        if os.getenv("IS_DOCKER") != "1":
            os.system("git pull")
        for ext in list(self.bot.extensions):
            await self.bot.reload_extension(ext)
        # pick up slash commands that were added, removed or changed by the update
        await self.bot.sync_app_commands()
        embed = discord.Embed(color=0x1ABC9C).set_author(name="Extensions reloaded!")
        await interaction.edit_original_response(embed=embed)

    @app_commands.command(description="Shows the current bot configuration (Owner only)")
    @is_owner
    async def config(self, interaction: discord.Interaction):
        embedVar = discord.Embed(
            title="⚙️ Bot Configuration",
            color=0x1ABC9C,
            timestamp=discord.utils.utcnow()
        )

        # Server Config
        embedVar.add_field(
            name="🖥️ Server",
            value=f"**Host:** `{ServerConfig.host}`\n**Port:** `{ServerConfig.port}`",
            inline=False
        )

        # Discord Config (hide sensitive data)
        discord_info = (
            f"**Channel:** <#{DiscordConfig.channel}>\n"
            f"**Officer Channel:** {f'<#{DiscordConfig.officerChannel}>' if DiscordConfig.officerChannel else '`Not set`'}\n"
            f"**Command Roles:** {format_roles(DiscordConfig.commandRole) or '`Not set`'}\n"
            f"**Override Roles:** {format_roles(DiscordConfig.overrideRole) or '`Not set`'}\n"
            f"**In-game Prefix:** `{DiscordConfig.prefix}`\n"
            f"**Webhook:** `{'✅ Configured' if DiscordConfig.webhookURL else '❌ Not set'}`\n"
            f"**Officer Webhook:** `{'✅ Configured' if DiscordConfig.officerWebhookURL else '❌ Not set'}`\n"
            f"**Debug Webhook:** `{'✅ Configured' if DiscordConfig.debugWebhookURL else '❌ Not set'}`"
        )
        embedVar.add_field(
            name="💬 Discord",
            value=discord_info,
            inline=False
        )

        # Redis Config
        redis_status = "✅ Enabled" if RedisConfig.host else "❌ Disabled"
        redis_info = f"**Status:** `{redis_status}`"
        if RedisConfig.host:
            redis_info += (
                f"\n**Host:** `{RedisConfig.host}`\n"
                f"**Port:** `{RedisConfig.port}`\n"
                f"**Client Name:** `{RedisConfig.clientName or 'Not set'}`"
            )
        embedVar.add_field(
            name="🔴 Redis",
            value=redis_info,
            inline=False
        )

        # Settings Config
        settings_info = (
            f"**Auto Accept:** `{'✅ On' if SettingsConfig.autoaccept else '❌ Off'}`\n"
            f"**Date Limit:** `{SettingsConfig.dateLimit} days`\n"
            f"**Print Chat:** `{'✅ On' if SettingsConfig.printChat else '❌ Off'}`\n"
            f"**Hide Invite Messages:** `{'✅ On' if SettingsConfig.hideInviteMessages else '❌ Off'}`\n"
            f"**Extensions:** `{len(SettingsConfig.extensions)} loaded`"
        )
        embedVar.add_field(
            name="⚙️ Settings",
            value=settings_info,
            inline=False
        )

        # Data Config
        if DataConfig.current_version:
            embedVar.add_field(
                name="📊 Version Info",
                value=f"**Current:** `{DataConfig.current_version}`",
                inline=False
            )

        embedVar.set_footer(text=f"Requested by {interaction.user}")
        await interaction.response.send_message(embed=embedVar, ephemeral=True)

    @tasks.loop(seconds=60)
    async def check_bot_status(self):
        try:
            mc_bot = self.bot.mineflayer_bot
            if mc_bot is not None:
                if mc_bot.is_online():
                    pass
                elif mc_bot.login_timed_out():
                    print("Discord > Minecraft bot did not log in in time!")
                    await self.bot.close()
                    await asyncio.sleep(10)
                elif mc_bot.is_starting():
                    pass
                else:
                    print("Discord > Bot is offline!")
                    await self.bot.close()
                    await asyncio.sleep(10)
        except Exception as e:
            print(e)


async def setup(bot):
    await bot.add_cog(Admin(bot))
