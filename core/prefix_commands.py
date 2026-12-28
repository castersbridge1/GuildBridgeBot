"""
Runs old prefix commands typed in Discord (like "!kick Bob reason") through the slash commands,
so both share one implementation: checks, cooldowns, replies and logging.
"""
import discord
from discord import app_commands

# replies that would be ephemeral for a slash command are deleted after this many seconds
EPHEMERAL_DELETE_AFTER = 10

OLD_COMMAND_ALIASES = {"i": "invite", "r": "relog", "o": "override", "over": "override", "nw": "networth",
                       "be": "bestiary"}


class _Namespace:
    def __init__(self, values: dict):
        self._values = values

    def __iter__(self):
        return iter(self._values.items())


class _Response:
    def __init__(self, interaction: "PrefixInteraction"):
        self._interaction = interaction
        self._done = False

    def is_done(self) -> bool:
        return self._done

    async def send_message(self, content=None, *, embed=None, ephemeral=False, **kwargs):
        self._done = True
        self._interaction.original = await self._interaction._reply(content, embed=embed, ephemeral=ephemeral)

    async def defer(self, *, thinking=False, ephemeral=False):
        self._done = True
        if thinking:
            await self._interaction.channel.typing()


class _Followup:
    def __init__(self, interaction: "PrefixInteraction"):
        self._interaction = interaction

    async def send(self, content=None, *, embed=None, file=None, ephemeral=False, **kwargs):
        message = await self._interaction._reply(content, embed=embed, file=file, ephemeral=ephemeral)
        if self._interaction.original is None:
            self._interaction.original = message
        return message


class PrefixInteraction:
    """The parts of discord.Interaction the bridge's slash commands use, backed by a message."""
    type = discord.InteractionType.application_command

    def __init__(self, client, message: discord.Message, command: app_commands.Command, hint: str | None = None):
        self.client = client
        # put above the first reply, so the hint and the command's answer are one message
        self.hint = hint
        self.message = message
        self.command = command
        self.user = message.author
        self.channel = message.channel
        self.channel_id = message.channel.id
        self.guild = message.guild
        self.guild_id = message.guild.id if message.guild else None
        self.created_at = message.created_at
        self.data = {"name": command.name}
        self.namespace = _Namespace({})
        self.original: discord.Message | None = None
        self.response = _Response(self)
        self.followup = _Followup(self)

    async def _reply(self, content=None, *, embed=None, file=None, ephemeral=False):
        if self.hint:
            content = self.hint if content is None else f"{self.hint}\n{content}"
            self.hint = None
        kwargs = {"content": content, "embed": embed, "mention_author": False,
                  "allowed_mentions": discord.AllowedMentions.none()}
        if file is not None:
            kwargs["file"] = file
        if ephemeral:
            kwargs["delete_after"] = EPHEMERAL_DELETE_AFTER
        return await self.message.reply(**kwargs)

    async def edit_original_response(self, *, content=discord.utils.MISSING, embed=discord.utils.MISSING, **kwargs):
        if self.original is None:
            self.original = await self._reply(
                None if content is discord.utils.MISSING else content,
                embed=None if embed is discord.utils.MISSING else embed,
            )
            return self.original
        return await self.original.edit(content=content, embed=embed)


def find_command(tree: app_commands.CommandTree, content: str, prefix: str):
    """Returns (command, argument words) for an old prefix command like "!kick Bob", or None for normal chat."""
    if not content.startswith(prefix):
        return None
    words = content[len(prefix):].split()
    if not words:
        return None
    name = OLD_COMMAND_ALIASES.get(words[0].lower(), words[0].lower())
    command = tree.get_command(name)
    if not isinstance(command, app_commands.Command):
        return None
    return command, words[1:]


def parse_arguments(command: app_commands.Command, words: list[str]) -> dict:
    """Maps words to the command's options in order; the last text option takes the rest of the line."""
    values = {}
    parameters = command.parameters
    for index, parameter in enumerate(parameters):
        if not words:
            if parameter.required:
                raise app_commands.AppCommandError(f"Missing argument `{parameter.name}`.")
            break
        is_last = index == len(parameters) - 1
        if is_last and parameter.type is discord.AppCommandOptionType.string:
            raw, words = " ".join(words), []
        else:
            raw, words = words[0], words[1:]
        try:
            if parameter.type is discord.AppCommandOptionType.integer:
                values[parameter.name] = int(raw)
            elif parameter.type is discord.AppCommandOptionType.number:
                values[parameter.name] = float(raw.rstrip("%"))
            else:
                values[parameter.name] = raw
        except ValueError:
            raise app_commands.AppCommandError(f"`{raw}` is not a valid `{parameter.name}`.")
    return values


async def run(client, message: discord.Message, command: app_commands.Command, words: list[str],
              hint: str | None = None) -> None:
    tree = client.tree
    interaction = PrefixInteraction(client, message, command, hint)
    if not await tree.interaction_check(interaction):
        return
    try:
        game_commands = command.binding if hasattr(command.binding, "run_from_discord") else None
        if game_commands is not None:
            # game commands keep their in-game argument syntax, e.g. "!ca50 Steve m5 g10"
            if not await command._check_can_run(interaction):
                raise app_commands.CheckFailure()
            await game_commands.run_from_discord(interaction, command.name, words)
        else:
            values = parse_arguments(command, words)
            interaction.namespace = _Namespace(values)
            if not await command._check_can_run(interaction):
                raise app_commands.CheckFailure()
            await command.callback(command.binding, interaction, **values)
    except app_commands.AppCommandError as error:
        if type(error) is app_commands.AppCommandError:
            # argument problems: say what's wrong instead of a generic error
            await interaction.response.send_message(
                embed=discord.Embed(description=f"{error} Use {client.command_mention(command.name, message.guild)}.",
                                    color=discord.Color.red()),
                ephemeral=True,
            )
            return
        await tree.on_error(interaction, error)
    except Exception as error:
        await tree.on_error(interaction, app_commands.CommandInvokeError(command, error))
    else:
        client.dispatch("app_command_completion", interaction, command)
