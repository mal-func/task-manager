"""Scheduled reminder worker; call run_once from the application's job runner."""
import asyncio
import logging
from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionLocal
from app.domains.reminders.providers import ReminderProvider
from app.domains.reminders.service import run_reminder_cycle

logger = logging.getLogger(__name__)


async def run_once(
    session_factory: Callable[[], AsyncSession] = SessionLocal,
    provider: ReminderProvider | None = None,
    batch_size: int = 100,
) -> dict:
    """Run one idempotent reminder synchronization and delivery pass."""
    async with session_factory() as db:
        result = await run_reminder_cycle(db, provider=provider, batch_size=batch_size)
        logger.info("Reminder worker pass completed: %s", result)
        return result


async def run_forever(
    interval_seconds: int = 30,
    session_factory: Callable[[], AsyncSession] = SessionLocal,
    provider: ReminderProvider | None = None,
    batch_size: int = 100,
) -> None:
    """Optional standalone loop. Production deployments should run one or more worker processes."""
    if interval_seconds < 1:
        raise ValueError("interval_seconds must be positive")
    while True:
        try:
            await run_once(session_factory, provider, batch_size)
        except Exception:
            logger.exception("Reminder worker pass failed")
        await asyncio.sleep(interval_seconds)


if __name__ == "__main__":
    asyncio.run(run_forever())
