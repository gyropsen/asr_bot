"""Telegram bot handlers (producer side)."""

import logging
import time

import aio_pika
from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from .broker import TranscriptionJob, publish
from .logging_conf import log_event

logger = logging.getLogger("bot")

WELCOME = (
    "👋 Привет! Пришли мне голосовое сообщение, "
    "и я пришлю его расшифровку текстом."
)
ACCEPTED = "🎙️ Сообщение принято, распознаю…"
NOT_VOICE = "Это не голосовое сообщение. Пришли голосовое сообщение 🎙️"


def build_router(
    channel: aio_pika.abc.AbstractChannel, queue_name: str
) -> Router:
    router = Router()

    @router.message(CommandStart())
    async def on_start(message: Message) -> None:
        user = message.from_user
        log_event(
            logger,
            "start",
            user_id=user.id,
            username=user.username,
            name=user.full_name,
        )
        await message.answer(WELCOME)

    @router.message(F.voice)
    async def on_voice(message: Message) -> None:
        user = message.from_user
        voice = message.voice
        log_event(
            logger,
            "voice_received",
            user_id=user.id,
            username=user.username,
            name=user.full_name,
            message_id=message.message_id,
            duration=voice.duration,
        )
        status = await message.answer(ACCEPTED)
        job = TranscriptionJob(
            user_id=user.id,
            chat_id=message.chat.id,
            message_id=message.message_id,
            username=user.username or user.full_name,
            file_id=voice.file_id,
            status_message_id=status.message_id,
            duration=voice.duration,
            enqueued_at=time.time(),
        )
        await publish(channel, queue_name, job)
        log_event(
            logger,
            "voice_enqueued",
            user_id=user.id,
            message_id=message.message_id,
        )

    @router.message()
    async def on_other(message: Message) -> None:
        user = message.from_user
        log_event(
            logger,
            "non_voice",
            user_id=user.id,
            username=user.username,
            name=user.full_name,
            message_id=message.message_id,
        )
        await message.answer(NOT_VOICE)

    return router
