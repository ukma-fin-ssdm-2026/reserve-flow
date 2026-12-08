"""Фоновий планувальник автоматичних нагадувань (FR-014, US-005, PERF-002).

Опитує таблицю `notifications` кожні `REMINDER_POLL_INTERVAL_SECONDS` секунд
(за замовчуванням 30 с — удвічі швидше за ліміт 60 с із PERF-002) у фоновій
задачі FastAPI lifespan без блокування event loop (`asyncio.to_thread`).
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress

from sqlalchemy.engine import Engine
from sqlmodel import Session

from db import get_engine
from services.notifications import process_due_reminders

logger = logging.getLogger("reserve_flow.scheduler")

# PERF-002: ініціювання <= 60 с від настання тригера; опитуємо кожні 30 с.
DEFAULT_POLL_INTERVAL_SECONDS = 30.0
PERF_002_MAX_DELAY_SECONDS = 60.0

_DISABLE_VALUES = {"0", "false", "no", "off"}


def is_scheduler_enabled() -> bool:
    """Чи увімкнений фоновий планувальник нагадувань."""
    raw = os.getenv("REMINDER_SCHEDULER_ENABLED", "1").strip().lower()
    return raw not in _DISABLE_VALUES


def get_poll_interval_seconds() -> float:
    """Інтервал опитування черги нагадувань у секундах (за замовчуванням 30 с)."""
    raw = os.getenv("REMINDER_POLL_INTERVAL_SECONDS", "").strip()
    if not raw:
        return DEFAULT_POLL_INTERVAL_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning(
            "Некоректне значення REMINDER_POLL_INTERVAL_SECONDS=%r, використано %.1f с.",
            raw,
            DEFAULT_POLL_INTERVAL_SECONDS,
        )
        return DEFAULT_POLL_INTERVAL_SECONDS
    return value if value > 0 else DEFAULT_POLL_INTERVAL_SECONDS


def run_reminder_cycle(engine: Engine | None = None) -> int:
    """Виконує один прохід планувальника у власній сесії БД."""
    try:
        with Session(engine or get_engine()) as session:
            return process_due_reminders(session)
    except Exception:
        logger.exception("Помилка виконання циклу планувальника нагадувань")
        return 0


async def _wait_or_stop(stop_event: asyncio.Event, timeout: float) -> bool:
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=timeout)
        return True
    except TimeoutError:
        return False


async def reminder_scheduler_loop(
    stop_event: asyncio.Event,
    *,
    poll_interval: float | None = None,
    engine: Engine | None = None,
) -> None:
    """Періодично запускає обробку нагадувань до встановлення `stop_event`."""
    interval = poll_interval if poll_interval is not None else get_poll_interval_seconds()
    while not stop_event.is_set():
        await asyncio.to_thread(run_reminder_cycle, engine)
        if await _wait_or_stop(stop_event, interval):
            break


@asynccontextmanager
async def run_reminder_scheduler(
    *,
    poll_interval: float | None = None,
    engine: Engine | None = None,
    enabled: bool | None = None,
):
    """Контекстний менеджер для життєвого циклу фонового планувальника у FastAPI lifespan."""
    should_run = is_scheduler_enabled() if enabled is None else enabled
    if not should_run:
        logger.info("Фоновий планувальник нагадувань вимкнено.")
        yield
        return

    interval = poll_interval if poll_interval is not None else get_poll_interval_seconds()
    stop_event = asyncio.Event()
    task = asyncio.create_task(
        reminder_scheduler_loop(stop_event, poll_interval=interval, engine=engine)
    )
    logger.info("Фоновий планувальник нагадувань запущено (інтервал %.1f с).", interval)
    try:
        yield
    finally:
        stop_event.set()
        with suppress(asyncio.CancelledError):
            await task


# Використання ШІ: модуль фонового планувальника підготовлено за допомогою ШІ Gemini;
# перевірено учасником команди.
