"""Application configuration read from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    bot_token: str
    gigaam_model: str
    rabbitmq_url: str
    rabbitmq_queue: str
    worker_prefetch: int
    device: str
    log_level: str
    hf_token: str | None  # enables longform (>25s) transcription when set


def load_config() -> Config:
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN environment variable is not set")

    return Config(
        bot_token=token,
        gigaam_model=os.environ.get("GIGAAM_MODEL", "ctc"),
        rabbitmq_url=os.environ.get(
            "RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/"
        ),
        rabbitmq_queue=os.environ.get("RABBITMQ_QUEUE", "transcription"),
        worker_prefetch=int(os.environ.get("WORKER_PREFETCH", "1")),
        device=os.environ.get("DEVICE", "cuda"),
        log_level=os.environ.get("LOG_LEVEL", "info").upper(),
        hf_token=os.environ.get("HF_TOKEN") or None,
    )
