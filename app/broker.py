"""RabbitMQ broker: job schema + publish/consume helpers (aio-pika)."""

import json
from dataclasses import asdict, dataclass

import aio_pika


@dataclass
class TranscriptionJob:
    """Only the data needed to transcribe and reply to the user."""

    user_id: int
    chat_id: int
    message_id: int
    username: str | None
    file_id: str
    status_message_id: int
    duration: int
    enqueued_at: float

    def to_bytes(self) -> bytes:
        return json.dumps(asdict(self), ensure_ascii=False).encode("utf-8")

    @classmethod
    def from_bytes(cls, data: bytes) -> "TranscriptionJob":
        return cls(**json.loads(data.decode("utf-8")))


async def connect(url: str) -> aio_pika.RobustConnection:
    return await aio_pika.connect_robust(url)


async def declare_queue(
    channel: aio_pika.abc.AbstractChannel, name: str
) -> aio_pika.abc.AbstractQueue:
    return await channel.declare_queue(name, durable=True)


async def publish(
    channel: aio_pika.abc.AbstractChannel,
    queue_name: str,
    job: TranscriptionJob,
) -> None:
    await channel.default_exchange.publish(
        aio_pika.Message(
            body=job.to_bytes(),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            content_type="application/json",
        ),
        routing_key=queue_name,
    )
