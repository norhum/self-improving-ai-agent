import pytest

from local_agent import discord_bot


def test_chunks_splits_text_by_size():
    text = "a" * 4500
    parts = list(discord_bot._chunks(text, size=1900))

    assert len(parts) == 3
    assert len(parts[0]) == 1900
    assert len(parts[1]) == 1900
    assert len(parts[2]) == 700


def test_chunks_rejects_non_positive_size():
    with pytest.raises(ValueError, match="size must be positive"):
        list(discord_bot._chunks("abc", size=0))


def test_format_prompt_echo_compacts_whitespace():
    result = discord_bot._format_prompt_echo("  hello   world \n\n again ")
    assert result == "**You:** hello world again"


def test_format_prompt_echo_truncates_long_text(monkeypatch):
    monkeypatch.setattr(discord_bot, "MAX_ECHO_CHARS", 10)
    result = discord_bot._format_prompt_echo("123456789012345")
    assert result == "**You:** 1234567890..."


def test_extract_prompt_from_plain_message():
    assert discord_bot._extract_prompt_from_message("hello there") == "hello there"


def test_extract_prompt_ignores_reset_and_other_bang_commands():
    assert discord_bot._extract_prompt_from_message("!reset") is None
    assert discord_bot._extract_prompt_from_message("!ask hello there") is None
    assert discord_bot._extract_prompt_from_message("!unknown command") is None


def test_extract_prompt_ignores_empty_and_bare_bang_command():
    assert discord_bot._extract_prompt_from_message("   ") is None
    assert discord_bot._extract_prompt_from_message("!ask") is None


def test_conversation_key_prefers_channel_id():
    key = discord_bot._conversation_key(channel_id=123, user_id=999)
    assert key == 123


def test_conversation_key_falls_back_to_user_id():
    key = discord_bot._conversation_key(channel_id=None, user_id=999)
    assert key == 999


def test_parse_guild_id():
    assert discord_bot._parse_guild_id("123456") == (123456, False)
    assert discord_bot._parse_guild_id("") == (None, False)
    assert discord_bot._parse_guild_id("not-a-number") == (None, True)


def test_get_or_init_history_creates_once(monkeypatch):
    discord_bot.channel_histories.clear()
    monkeypatch.setattr(discord_bot, "build_initial_messages", lambda: [{"role": "system", "content": "x"}])

    first = discord_bot._get_or_init_history(7)
    second = discord_bot._get_or_init_history(7)

    assert first is second
    assert first == [{"role": "system", "content": "x"}]


def test_main_requires_discord_token(monkeypatch):
    monkeypatch.delenv("DISCORD_BOT_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="DISCORD_BOT_TOKEN is not set"):
        discord_bot.main()


def test_main_passes_token_to_client_run(monkeypatch):
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "abc-token")
    called = {}
    monkeypatch.setattr(discord_bot.client, "run", lambda token: called.setdefault("token", token))

    discord_bot.main()

    assert called["token"] == "abc-token"


def test_run_turn_with_lock_returns_error_when_history_init_fails(monkeypatch):
    monkeypatch.setattr(discord_bot, "_get_or_init_history", lambda _key: (_ for _ in ()).throw(RuntimeError("boom")))

    import asyncio

    result = asyncio.run(discord_bot._run_turn_with_lock(7, "hello"))

    assert result == "ERROR: boom"


def test_reset_reports_error_when_initial_messages_fail(monkeypatch):
    class FakeResponse:
        def __init__(self):
            self.deferred = []
            self.messages = []
            self.done = False

        def is_done(self):
            return self.done

        async def defer(self, thinking=False, ephemeral=False):
            self.deferred.append((thinking, ephemeral))
            self.done = True

        async def send_message(self, text, ephemeral=False):
            self.messages.append((text, ephemeral))

    class FakeFollowup:
        def __init__(self):
            self.messages = []

        async def send(self, text, ephemeral=False):
            self.messages.append((text, ephemeral))

    class FakeInteraction:
        channel_id = 123
        user = type("User", (), {"id": 456})()

        def __init__(self):
            self.response = FakeResponse()
            self.followup = FakeFollowup()

    monkeypatch.setattr(discord_bot, "build_initial_messages", lambda: (_ for _ in ()).throw(RuntimeError("bad init")))
    interaction = FakeInteraction()

    import asyncio

    asyncio.run(discord_bot.reset.callback(interaction))

    assert interaction.response.deferred == [(False, False)]
    assert interaction.response.messages == []
    assert interaction.followup.messages == [("Reset failed: bad init", True)]


def test_reset_sends_followup_success_after_defer(monkeypatch):
    class FakeResponse:
        def __init__(self):
            self.done = False

        def is_done(self):
            return self.done

        async def defer(self, thinking=False, ephemeral=False):
            self.done = True

    class FakeFollowup:
        def __init__(self):
            self.messages = []

        async def send(self, text, ephemeral=False):
            self.messages.append((text, ephemeral))

    class FakeInteraction:
        channel_id = 123
        user = type("User", (), {"id": 456})()

        def __init__(self):
            self.response = FakeResponse()
            self.followup = FakeFollowup()

    monkeypatch.setattr(discord_bot, "build_initial_messages", lambda: [{"role": "system", "content": "x"}])
    interaction = FakeInteraction()

    import asyncio

    asyncio.run(discord_bot.reset.callback(interaction))

    assert interaction.followup.messages == [("Conversation reset for this channel.", False)]


def test_ask_empty_prompt_uses_ephemeral_interaction_response():
    class FakeResponse:
        def __init__(self):
            self.messages = []

        def is_done(self):
            return False

        async def send_message(self, text, ephemeral=False):
            self.messages.append((text, ephemeral))

    class FakeFollowup:
        def __init__(self):
            self.messages = []

        async def send(self, text, ephemeral=False):
            self.messages.append((text, ephemeral))

    class FakeInteraction:
        channel_id = 123
        user = type("User", (), {"id": 456})()

        def __init__(self):
            self.response = FakeResponse()
            self.followup = FakeFollowup()

    interaction = FakeInteraction()

    import asyncio

    asyncio.run(discord_bot.ask.callback(interaction, "   "))

    assert interaction.response.messages == [("Usage: /ask <your question>", True)]
    assert interaction.followup.messages == []


def test_ask_reports_error_when_defer_fails(monkeypatch):
    sent = []

    async def fake_safe_interaction_defer(_interaction, *, thinking=False, ephemeral=False):
        assert thinking is True
        assert ephemeral is False
        return False

    async def fake_safe_interaction_send(_interaction, text, *, ephemeral=False):
        sent.append((text, ephemeral))
        return True

    monkeypatch.setattr(discord_bot, "_safe_interaction_defer", fake_safe_interaction_defer)
    monkeypatch.setattr(discord_bot, "_safe_interaction_send", fake_safe_interaction_send)

    class FakeResponse:
        def is_done(self):
            return False

    class FakeInteraction:
        channel_id = 123
        user = type("User", (), {"id": 456})()

        def __init__(self):
            self.response = FakeResponse()
            self.followup = object()

    interaction = FakeInteraction()

    import asyncio

    asyncio.run(discord_bot.ask.callback(interaction, "hello"))

    assert sent == [("Discord API is temporarily unavailable. Please try again.", True)]


def test_maybe_schedule_restart_if_requested(monkeypatch):
    class FakeTask:
        def done(self):
            return False

    created = {"count": 0}

    def fake_create_task(coro):
        created["count"] += 1
        coro.close()
        return FakeTask()

    monkeypatch.setattr(discord_bot, "restart_task", None)
    monkeypatch.setattr(discord_bot, "consume_restart_request", lambda: True)
    monkeypatch.setattr(discord_bot.asyncio, "create_task", fake_create_task)

    import asyncio

    asyncio.run(discord_bot._maybe_schedule_restart_if_requested())
    asyncio.run(discord_bot._maybe_schedule_restart_if_requested())

    assert created["count"] == 1
