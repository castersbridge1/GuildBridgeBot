# GuildBridgeBot

Guild Bridge Bot is a powerful tool that bridges communication between Hypixel's Minecraft guilds and Discord, 
enabling seamless interaction between guild members and Discord users. 
This bot ensures real-time relay of all guild messages, notifications, 
and events, facilitating better communication and management.

## Features

- **Two-Way Communication**: Relay messages between Hypixel guild chat and a designated Discord channel.
- **Officer Chat Support**: Separate channel for officer communications with togglable modes.
- **Guild Event Notifications**: Automatically notify Discord about guild events such as:
  - Members joining or leaving
  - Promotions and demotions
  - Kicks
  - Mutes and unmutes
- **Command Handling**: Execute Hypixel guild commands from Discord with slash commands (`/invite`, `/kick`, `/help`, ...).
  The old `!` commands still work in Discord too, with a reminder of the slash command.
  In-game commands such as `!level` keep using the configured prefix.
- **Linked Accounts**: Game commands such as `/level` use your own Minecraft account if you leave out the username
  and linked it with CastersUtility's `/link`. The bot reads the links from `/root/link/links.json`, so with Docker
  `/root/link` has to be mounted as in `compose.yml`.
- **Auto-Accept Invites**: Optionally auto-accept guild invites.
- **Robust Error Handling**: Automatic reconnection and error reporting.
- **Customizable Appearance**: Use Discord webhooks for more control over bot messages.
- **Update Notifications**: Get notified in discord when theres a bridge update.

## Installation and Usage

Copy `example.config.json` to `config.json`, fill it in, then start the bot with `python main.py`.
The bot registers its slash commands in the server of the bridge channel when it starts, so it needs to be invited
with the `bot` and `applications.commands` scopes. Slash commands only work in the guild and officer channels.
Several bridge bots can share one bot token as long as each has its own channels: each bot ignores commands from
channels that aren't its own.
To use Docker instead, fill in the environment variables in `compose.yml` and run `docker compose up -d`.

`commandRole` and `overrideRole` each take a list of Discord role IDs, for example `[123, 456]`, and members with any
of them get access. With environment variables, separate the IDs with commas (`BRIDGE_DISCORD_COMMANDROLE=123,456`).

Optionally, set the `BRIDGE_DEVELOPER_ROLE_ID` environment variable to a Discord role ID. Members with that role
can use every command, including owner-only ones, as if they were the bot owner.

## Troubleshooting

If you need help troubleshooting, please open an ticket in our Discord server: https://discord.gg/fishing.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Disclaimer

This bot is not affiliated with or endorsed by Hypixel. Use at your own risk and ensure compliance with Hypixel's rules and terms of service. The bot adheres to Hypixel's API rate limits to prevent any bans.

## Support

If you encounter any issues or have questions, please open an issue on the GitHub repository.
