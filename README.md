# ACR Bot — распознавание голосовых сообщений в Telegram

Бот принимает голосовые сообщения и присылает текстовую расшифровку.
Распознавание — [GigaAM](https://github.com/salute-developers/GigaAM) (CTC, GPU/CUDA).
Очередь — RabbitMQ. Логи — Grafana + Loki.

Подробное описание задачи и архитектуры — в [TASK.md](./TASK.md).

## Поведение бота

- `/start` — приветственное сообщение.
- голосовое сообщение — «принято» → расшифровка текстом.
- любое другое сообщение — «Это не голосовое сообщение».

## Архитектура (кратко)

```
Telegram → bot (aiogram, producer) → RabbitMQ → worker (GPU): ffmpeg → GigaAM CTC → ответ
                         \                                  /
                          → JSON-логи в stdout → promtail → Loki → Grafana
```

## Запуск

Нужны: Docker, Docker Compose и **NVIDIA Container Toolkit** на хосте (для GPU).

```bash
cp .env.example .env
# впишите BOT_TOKEN (токен бота от @BotFather)

docker compose up -d --build
```

Сервисы:

| Сервис    | Адрес                      | Назначение                |
|-----------|----------------------------|---------------------------|
| Grafana   | http://localhost:3000      | просмотр логов (Explore → Loki) |
| RabbitMQ  | http://localhost:15672     | management UI (guest/guest) |

Первый старт воркера скачивает веса GigaAM (кэшируются в volume `gigaam-cache`).

## Просмотр логов

Grafana → **Explore** → datasource **Loki**. Примеры запросов:

```logql
{container="acr_bot-worker-1"}
{container=~"acr_bot-bot-1|acr_bot-worker-1"} | json | level="error"
{container="acr_bot-bot-1"} | json | event="voice_received"
```

Логируются: событие, `user_id`, `username`/`name`, `message_id`, длительность,
время обработки, ошибки.

## Локальная разработка (без Docker)

```bash
uv sync                       # базовые зависимости (bot)
uv pip install ".[worker]"    # gigaam + torch для воркера
# нужен установленный ffmpeg и запущенный RabbitMQ

python bot_main.py            # терминал 1
python worker_main.py         # терминал 2
```

## Конфигурация (env)

| Переменная        | По умолчанию                              | Описание |
|-------------------|-------------------------------------------|----------|
| `BOT_TOKEN`       | —                                         | токен Telegram-бота (обязательно) |
| `GIGAAM_MODEL`    | `ctc`                                      | профиль модели GigaAM |
| `RABBITMQ_URL`    | `amqp://guest:guest@rabbitmq:5672/`       | подключение к брокеру |
| `RABBITMQ_QUEUE`  | `transcription`                           | имя очереди |
| `WORKER_PREFETCH` | `1`                                        | задач в обработке параллельно на воркер |
| `DEVICE`          | `cuda`                                     | `cuda` или `cpu` |
| `LOG_LEVEL`       | `info`                                     | уровень логов |
| `HF_TOKEN`        | — (пусто)                                  | HuggingFace-токен; включает распознавание ГС **длиннее 25с** (VAD-модель pyannote) |

## Длинные голосовые (> 25 секунд)

GigaAM CTC распознаёт за раз клипы до ~25 секунд. По умолчанию на более длинное ГС
бот отвечает, что сообщение длиннее 25с (короткие работают как обычно).

Опционально можно включить `transcribe_longform` (нарезка по VAD через pyannote).
Он **не входит в образ по умолчанию**, т.к. extra `gigaam[longform]` тянет
bleeding-edge пины (`torch==2.10.*`, `torchcodec`, `transformers==5.*`,
`pyannote.audio==4.0.*`), конфликтующие со стабильной CUDA-сборкой torch.

Чтобы включить:
1. установите в worker-образе extra longform (отдельным шагом в `Dockerfile.worker`,
   с учётом пинов torch);
2. примите условия модели сегментации pyannote на HuggingFace;
3. задайте `HF_TOKEN` в `.env`.

Код уже поддерживает этот путь: при заданном `HF_TOKEN` воркер вызывает
`transcribe_longform`, иначе — отвечает «длиннее 25с».

## Масштабирование

```bash
docker compose up -d --scale worker=2   # по числу доступных GPU
```
