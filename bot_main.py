"""Producer entrypoint: Telegram bot that enqueues transcription jobs."""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from dotenv import load_dotenv

from app import broker
from app.config import load_config
from app.handlers import build_router
from app.logging_conf import log_event, setup_logging


async def main() -> None:
    load_dotenv()
    config = load_config()
    setup_logging(config.log_level)
    logger = logging.getLogger("bot")

    connection = await broker.connect(config.rabbitmq_url)
    channel = await connection.channel()
    await broker.declare_queue(channel, config.rabbitmq_queue)

    bot = Bot(config.bot_token)
    dp = Dispatcher()
    dp.include_router(build_router(channel, config.rabbitmq_queue))

    log_event(logger, "bot_started", queue=config.rabbitmq_queue)
    try:
        await dp.start_polling(bot)
    finally:
        await connection.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
