import asyncio
import os
import sys
from collections import defaultdict

import discord
from discord import app_commands

from .core.session import build_initial_messages, run_agent_turn
from .self_edit import consume_restart_request

RESET_CMD = "!reset"
MAX_ECHO_CHARS = 500


def _parse_guild_id(raw: str) -> tuple[int | None, bool]:
    text = (raw or "").strip()
    if not text:
        return None, False
    if text.isdigit():
        return int(text), False
    return None, True


DISCORD_GUILD_ID_RAW = (os.getenv("DISCORD_GUILD_ID") or "").strip()
DISCORD_GUILD_ID, DISCORD_GUILD_ID_INVALID = _parse_guild_id(DISCORD_GUILD_ID_RAW)

intents = discord.Intents.default()
intents.message_content = True
intents.messages = True
intents.guilds = True

client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)
commands_synced = False
restart_task: asyncio.Task | None = None

# Keep separate conversation state per channel.
channel_histories: dict[int, list] = {}
channel_locks = defaultdict(asyncio.Lock)


def _chunks(text: str, size: int = 1900):
    if size <= 0:
        raise ValueError("size must be positive")
    for i in range(0, len(text), size):
        yield text[i : i + size]


def _format_prompt_echo(prompt: str) -> str:
    compact = " ".join((prompt or "").split()).strip()
    if len(compact) > MAX_ECHO_CHARS:
        compact = compact[:MAX_ECHO_CHARS].rstrip() + "..."
    return f"**You:** {compact}"


def _extract_prompt_from_message(content: str) -> str | None:
    """Return user prompt from a Discord message, or None if it should be ignored."""
    text = (content or "").strip()
    if not text:
        return None

    lowered = text.lower()
    if lowered == RESET_CMD:
        return None

    if text.startswith("!"):
        return None

    return text


def _conversation_key(channel_id: int | None, user_id: int | None) -> int:
    if channel_id is not None:
        return channel_id
    if user_id is not None:
        return user_id
    return 0


def _get_or_init_history(key: int) -> list:
    if key not in channel_histories:
        channel_histories[key] = build_initial_messages()
    return channel_histories[key]


def _log_discord_http_error(action: str, error: Exception) -> None:
    print(f"Discord API error during {action}: {error}")


async def _safe_followup_send(interaction: discord.Interaction, text: str) -> bool:
    try:
        await interaction.followup.send(text)
        return True
    except discord.DiscordException as e:
        _log_discord_http_error("interaction followup send", e)
        return False


async def _safe_interaction_defer(
    interaction: discord.Interaction,
    *,
    thinking: bool = False,
    ephemeral: bool = False,
) -> bool:
    try:
        await interaction.response.defer(thinking=thinking, ephemeral=ephemeral)
        return True
    except discord.DiscordException as e:
        _log_discord_http_error("interaction defer", e)
        return False


async def _safe_interaction_send(
    interaction: discord.Interaction,
    text: str,
    *,
    ephemeral: bool = False,
) -> bool:
    try:
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=ephemeral)
        else:
            await interaction.response.send_message(text, ephemeral=ephemeral)
        return True
    except discord.DiscordException as e:
        _log_discord_http_error("interaction send", e)
        return False


async def _safe_message_reply(message: discord.Message, text: str) -> bool:
    try:
        await message.reply(text, mention_author=False)
        return True
    except discord.DiscordException as e:
        _log_discord_http_error("message reply", e)
        return False


def _perform_process_restart() -> None:
    os.execv(sys.executable, [sys.executable, "-m", "local_agent.discord_bot"])


async def _delayed_restart() -> None:
    await asyncio.sleep(1.0)
    _perform_process_restart()


async def _maybe_schedule_restart_if_requested() -> None:
    global restart_task

    if restart_task is not None and not restart_task.done():
        return
    if not consume_restart_request():
        return

    restart_task = asyncio.create_task(_delayed_restart())


async def _run_turn_with_lock(key: int, prompt: str) -> str:
    lock = channel_locks[key]

    async with lock:
        try:
            history = _get_or_init_history(key)
            return await asyncio.to_thread(run_agent_turn, history, prompt)
        except Exception as e:
            return f"ERROR: {e}"


@client.event
async def on_ready():
    global commands_synced
    if DISCORD_GUILD_ID_INVALID:
        print(
            f"DISCORD_GUILD_ID '{DISCORD_GUILD_ID_RAW}' is invalid. "
            "Falling back to global slash-command sync."
        )
    if not commands_synced:
        try:
            if DISCORD_GUILD_ID:
                guild = discord.Object(id=DISCORD_GUILD_ID)
                tree.copy_global_to(guild=guild)
                synced = await tree.sync(guild=guild)
                print(f"Synced {len(synced)} slash commands to guild {DISCORD_GUILD_ID}.")
            else:
                synced = await tree.sync()
                print(f"Synced {len(synced)} global slash commands.")
            commands_synced = True
        except Exception as e:
            print(f"Slash command sync failed: {e}")
    print(f"Discord bot logged in as {client.user}")


@tree.command(name="ask", description="Ask the agent a question.")
@app_commands.describe(prompt="Your question or instruction for the agent")
async def ask(interaction: discord.Interaction, prompt: str):
    prompt = (prompt or "").strip()
    if not prompt:
        await _safe_interaction_send(interaction, "Usage: /ask <your question>", ephemeral=True)
        return

    key = _conversation_key(interaction.channel_id, interaction.user.id if interaction.user else None)

    if not await _safe_interaction_defer(interaction, thinking=True):
        if not interaction.response.is_done():
            await _safe_interaction_send(
                interaction,
                "Discord API is temporarily unavailable. Please try again.",
                ephemeral=True,
            )
        return

    if not await _safe_followup_send(interaction, _format_prompt_echo(prompt)):
        return
    reply = await _run_turn_with_lock(key, prompt)

    all_sent = True
    for part in _chunks(reply):
        if not await _safe_followup_send(interaction, part):
            all_sent = False
            break
    if all_sent:
        await _maybe_schedule_restart_if_requested()


@tree.command(name="reset", description="Reset conversation memory for this channel.")
async def reset(interaction: discord.Interaction):
    key = _conversation_key(interaction.channel_id, interaction.user.id if interaction.user else None)
    if not await _safe_interaction_defer(interaction):
        if not interaction.response.is_done():
            await _safe_interaction_send(
                interaction,
                "Discord API is temporarily unavailable. Please try again.",
                ephemeral=True,
            )
        return

    try:
        channel_histories[key] = build_initial_messages()
    except Exception as e:
        await _safe_interaction_send(
            interaction,
            f"Reset failed: {e}",
            ephemeral=True,
        )
        return

    await _safe_interaction_send(interaction, "Conversation reset for this channel.")


@client.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    content = (message.content or "").strip()
    key = _conversation_key(message.channel.id, message.author.id)

    if content.lower() == RESET_CMD:
        try:
            channel_histories[key] = build_initial_messages()
        except Exception as e:
            await _safe_message_reply(message, f"Reset failed: {e}")
            return

        await _safe_message_reply(message, "Conversation reset for this channel.")
        return

    prompt = _extract_prompt_from_message(content)
    if not prompt:
        return

    async with message.channel.typing():
        reply = await _run_turn_with_lock(key, prompt)

    all_sent = True
    for part in _chunks(reply):
        if not await _safe_message_reply(message, part):
            all_sent = False
            break
    if all_sent:
        await _maybe_schedule_restart_if_requested()


def main() -> None:
    token = (os.getenv("DISCORD_BOT_TOKEN") or "").strip()
    if not token:
        raise RuntimeError("DISCORD_BOT_TOKEN is not set")

    client.run(token)


if __name__ == "__main__":
    main()
