"""Small facade for invoking the provider-backed delivery service."""
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.reminders.providers import ReminderProvider
from app.domains.reminders.service import deliver_due_reminders


async def deliver_due(
    db: AsyncSession,
    provider: ReminderProvider | None = None,
    now: datetime | None = None,
    batch_size: int = 100,
) -> dict:
    return await deliver_due_reminders(db, provider=provider, now=now, batch_size=batch_size)
