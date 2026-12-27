"""선택 SDK를 실제로 설치하지 않은 채 채널의 수신·전송 경계를 검사한다."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from dartlab.channel.adapters import discord, slack, telegram

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("module", "adapter", "package"),
    [
        (discord, discord.DiscordAdapter("token"), "discord.py"),
        (slack, slack.SlackAdapter("token", "app-token"), "slack-bolt"),
        (telegram, telegram.TelegramAdapter("token"), "python-telegram-bot"),
    ],
)
def testMissingChannelSdk(module, adapter, package, monkeypatch):
    def missing(name):
        raise ImportError(name)

    monkeypatch.setattr(module, "import_module", missing)
    with pytest.raises(RuntimeError, match=package):
        asyncio.run(adapter.start())


def testDiscordConcurrentReplies(monkeypatch):
    adapter = discord.DiscordAdapter("token")
    bot = MagicMock()
    bot.start = AsyncMock()
    bot.close = AsyncMock()
    bot.tree.command.return_value = lambda fn: fn
    decorators = SimpleNamespace(describe=lambda **_: lambda fn: fn)
    modules = {
        "discord": MagicMock(),
        "discord.app_commands": decorators,
        "discord.ext.commands": SimpleNamespace(Bot=lambda **_: bot),
    }
    monkeypatch.setattr(discord, "import_module", modules.__getitem__)

    async def reply(channelId, text):
        await asyncio.sleep(0)
        await adapter.sendText(channelId, text)

    monkeypatch.setattr(adapter, "handleAsk", reply)

    async def run():
        await adapter.start()
        assert {call.args[1] for call in bot.add_listener.call_args_list} == {"on_ready", "on_message"}
        left, right = AsyncMock(), AsyncMock()
        await asyncio.gather(adapter._answer(left, "1", "first"), adapter._answer(right, "2", "second"))
        left.send.assert_awaited_once_with("first")
        right.send.assert_awaited_once_with("second")
        await adapter.stop()

    asyncio.run(run())
    bot.close.assert_awaited_once()


def testTelegramStartsPollAndCloses(monkeypatch):
    adapter = telegram.TelegramAdapter("token")
    sdk = MagicMock()
    app = sdk.ApplicationBuilder.return_value.token.return_value.build.return_value
    app.initialize = AsyncMock()
    app.start = AsyncMock()
    app.stop = AsyncMock()
    app.shutdown = AsyncMock()
    app.updater.start_polling = AsyncMock(side_effect=adapter.stop)
    app.updater.stop = AsyncMock()
    app.bot.send_message = AsyncMock()
    monkeypatch.setattr(telegram, "import_module", lambda name: sdk)

    async def run():
        await adapter.start()
        await adapter.sendText("1", "분석 완료")

    asyncio.run(run())
    assert app.add_handler.call_count == 3
    app.updater.stop.assert_awaited_once()
    app.shutdown.assert_awaited_once()
    app.bot.send_message.assert_awaited_once_with(chat_id="1", text="분석 완료")


def testSlackSocketLifecycle(monkeypatch):
    adapter = slack.SlackAdapter("token", "app-token")
    sdk = MagicMock()
    monkeypatch.setattr(slack, "import_module", lambda name: sdk)

    async def run():
        await adapter.start()
        await adapter.sendText("2", "전송")
        await adapter.stop()

    asyncio.run(run())
    app = sdk.App.return_value
    sdk.SocketModeHandler.assert_called_once_with(app, "app-token")
    sdk.SocketModeHandler.return_value.start.assert_called_once()
    sdk.SocketModeHandler.return_value.close.assert_called_once()
    app.client.chat_postMessage.assert_called_once_with(channel="2", text="전송")
