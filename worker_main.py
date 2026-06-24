"""Consumer entrypoint: download -> ffmpeg decode -> GigaAM -> reply to user."""

import asyncio
import logging
import os
import tempfile
import time

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from dotenv import load_dotenv

from app import broker
from app.asr import AudioTooLongError, Transcriber
from app.audio import decode_to_wav
from app.config import load_config
from app.logging_conf import log_event, setup_logging

logger = logging.getLogger("worker")

ERROR_TEXT = "⚠️ Не удалось распознать голосовое сообщение."
EMPTY_TEXT = "🤔 Не удалось разобрать речь (пустая расшифровка)."
TOO_LONG_TEXT = (
    "🕑 Голосовое длиннее 25 секунд. Распознавание длинных сообщений отключено "
    "(не задан HF_TOKEN). Пришлите сообщение покороче."
)
TELEGRAM_LIMIT = 4096


async def process_job(
    job: broker.TranscriptionJob, bot: Bot, transcriber: Transcriber
) -> None:
    started = time.time()
    log_event(
        logger,
        "job_started",
        user_id=job.user_id,
        username=job.username,
        message_id=job.message_id,
        duration=job.duration,
    )

    with tempfile.TemporaryDirectory() as tmp:
        oga_path = os.path.join(tmp, "voice.oga")
        wav_path = os.path.join(tmp, "voice.wav")

        file = await bot.get_file(job.file_id)
        await bot.download_file(file.file_path, destination=oga_path)
        await decode_to_wav(oga_path, wav_path)
        try:
            text = await transcriber.transcribe(wav_path)
        except AudioTooLongError:
            await _send_result(bot, job, TOO_LONG_TEXT)
            log_event(
                logger,
                "job_too_long",
                user_id=job.user_id,
                message_id=job.message_id,
                duration=job.duration,
            )
            return

    text = (text or "").strip()
    await _send_result(bot, job, text or EMPTY_TEXT)

    log_event(
        logger,
        "job_done",
        user_id=job.user_id,
        message_id=job.message_id,
        chars=len(text),
        processing_ms=int((time.time() - started) * 1000),
    )


async def _send_result(bot: Bot, job: broker.TranscriptionJob, text: str) -> None:
    body = text if len(text) <= TELEGRAM_LIMIT else text[: TELEGRAM_LIMIT - 1] + "…"
    try:
        # Replace the "accepted" status message with the transcription.
        await bot.edit_message_text(
            chat_id=job.chat_id,
            message_id=job.status_message_id,
            text=body,
        )
    except TelegramBadRequest:
        await bot.send_message(
            job.chat_id, body, reply_to_message_id=job.message_id
        )


async def main() -> None:
    load_dotenv()
    config = load_config()
    setup_logging(config.log_level)

    longform = config.hf_token is not None
    log_event(
        logger,
        "worker_loading_model",
        model=config.gigaam_model,
        device=config.device,
        longform=longform,
    )
    transcriber = Transcriber(
        config.gigaam_model, config.device, enable_longform=longform
    )
    bot = Bot(config.bot_token)

    connection = await broker.connect(config.rabbitmq_url)
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=config.worker_prefetch)
    queue = await broker.declare_queue(channel, config.rabbitmq_queue)

    log_event(logger, "worker_started", queue=config.rabbitmq_queue)
    try:
        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                # requeue=False: don't loop on poison messages; we notify the user.
                async with message.process(requeue=False):
                    await _handle_message(message, bot, transcriber)
    finally:
        await connection.close()
        await bot.session.close()


async def _handle_message(message, bot: Bot, transcriber: Transcriber) -> None:
    try:
        job = broker.TranscriptionJob.from_bytes(message.body)
    except Exception:
        logger.exception("job_decode_failed")
        return

    try:
        await process_job(job, bot, transcriber)
    except Exception:
        log_event(
            logger,
            "job_failed",
            level=logging.ERROR,
            user_id=job.user_id,
            message_id=job.message_id,
        )
        logger.exception("job_failed_traceback")
        try:
            await bot.send_message(job.chat_id, ERROR_TEXT)
        except Exception:
            logger.exception("error_notify_failed")


if __name__ == "__main__":
    asyncio.run(main())
