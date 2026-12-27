"""Discord 채널 어댑터 — Gateway + Slash Command.

사용:
    dartlab share --discord $BOT_TOKEN
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from importlib import import_module
from typing import Protocol

from dartlab.channel.adapters.base import ChannelAdapter

logger = logging.getLogger(__name__)


class _ReplyTarget(Protocol):
    send: Callable[[str], Awaitable[object]]


class _DiscordChannel(_ReplyTarget, Protocol):
    id: int


class _DiscordUser(Protocol):
    id: int


class _DeferredReply(Protocol):
    defer: Callable[[], Awaitable[object]]


class _Interaction(Protocol):
    response: _DeferredReply
    followup: _ReplyTarget
    channel_id: int | None


class _DiscordMessage(Protocol):
    author: _DiscordUser
    guild: object | None
    mentions: list[_DiscordUser]
    content: str
    channel: _DiscordChannel


class _CommandTree(Protocol):
    sync: Callable[[], Awaitable[list[object]]]
    command: Callable[..., Callable]


class _DiscordBot(Protocol):
    tree: _CommandTree
    user: _DiscordUser | None
    add_listener: Callable[[Callable, str], None]
    start: Callable[[str], Awaitable[None]]
    close: Callable[[], Awaitable[None]]
    get_channel: Callable[[int], _DiscordChannel | None]


class DiscordAdapter(ChannelAdapter):
    """discord.py 기반 Discord 어댑터."""

    name = "discord"
    max_message_length = 2000

    def __init__(self, token: str):
        self._token = token
        self._bot: _DiscordBot | None = None
        # 동시에 여러 채널에서 질문해도 답변이 섞이지 않도록 요청별 목적지를 저장한다.
        self._reply: ContextVar[_ReplyTarget | None] = ContextVar("discordReply", default=None)

    async def start(self) -> None:
        """Discord 봇을 시작하고 이벤트 리스너 등록."""
        try:
            discord = import_module("discord")
            appCommands = import_module("discord.app_commands")
            commands = import_module("discord.ext.commands")
        except ImportError as exc:
            raise RuntimeError("Discord 어댑터를 사용하려면:\n  uv pip install discord.py") from exc

        intents = discord.Intents.default()
        intents.message_content = True
        bot: _DiscordBot = commands.Bot(command_prefix="!", intents=intents)
        self._bot = bot
        adapter = self

        async def onReady():
            """Discord 봇 ready event — bot 준비 완료 시 slash command 동기화."""
            logger.info("Discord 봇 준비 완료: %s", bot.user)
            try:
                synced = await bot.tree.sync()
                logger.info("Slash commands 동기화: %d개", len(synced))
            except discord.HTTPException:
                logger.warning("Slash commands 동기화 실패")

        @bot.tree.command(name="ask", description="DartLab 기업 분석")
        @appCommands.describe(query="종목명 + 질문 (예: 삼성전자 배당 분석)")
        async def askCmd(interaction: _Interaction, query: str):
            """/ask slash command — interaction → DartLab 분석 위임."""
            await interaction.response.defer()
            await adapter._answer(interaction.followup, str(interaction.channel_id), query)

        async def onMessage(message: _DiscordMessage):
            """Discord 메시지 event — DM 또는 mention 시 DartLab 분석 위임."""
            if message.author == bot.user:
                return
            # DM이거나 봇이 멘션된 경우
            is_dm = message.guild is None
            is_mentioned = bot.user in message.mentions if bot.user else False
            if not is_dm and not is_mentioned:
                return

            text = message.content
            # 멘션 제거
            if bot.user:
                text = text.replace(f"<@{bot.user.id}>", "").strip()

            await adapter._answer(message.channel, str(message.channel.id), text)

        bot.add_listener(onReady, "on_ready")
        bot.add_listener(onMessage, "on_message")

        logger.info("Discord 봇 시작")
        await bot.start(self._token)

    async def _answer(self, target: _ReplyTarget, channelId: str, text: str) -> None:
        token = self._reply.set(target)
        try:
            await self.handleAsk(channelId, text)
        finally:
            self._reply.reset(token)

    async def stop(self) -> None:
        """Discord 봇 연결 종료."""
        if self._bot:
            await self._bot.close()

    async def sendText(self, channelId: str, text: str) -> None:
        """Discord 채널에 텍스트 메시지 전송."""
        target = self._reply.get()
        if target is None and self._bot:
            target = self._bot.get_channel(int(channelId))
        if target is not None:
            await target.send(text)


def create(*, token: str, **kwargs) -> DiscordAdapter:
    """DiscordAdapter 팩토리."""
    return DiscordAdapter(token)
