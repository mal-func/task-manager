"""Delivery provider boundary. External push providers implement this protocol."""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.reminders.models import Reminder


@dataclass(frozen=True)
class DeliveryReceipt:
    provider_message_id: str
    delivered_at: datetime


class ReminderProvider(Protocol):
    channel: str

    async def deliver(
        self,
        db: AsyncSession,
        reminder: Reminder,
        delivery_key: str,
        payload: dict,
        now: datetime,
    ) -> DeliveryReceipt: ...


class InAppReminderProvider:
    """Persist an in-app notification; delivery_key makes retries idempotent."""

    channel = "in_app"

    async def deliver(
        self,
        db: AsyncSession,
        reminder: Reminder,
        delivery_key: str,
        payload: dict,
        now: datetime,
    ) -> DeliveryReceipt:
        from sqlalchemy import select

        from app.domains.reminders.models import InAppNotification

        existing = await db.scalar(select(InAppNotification).where(
            InAppNotification.delivery_key == delivery_key
        ))
        if existing is None:
            notification = InAppNotification(
                owner_id=reminder.owner_id,
                reminder_id=reminder.id,
                delivery_key=delivery_key,
                title=payload["title"],
                body=payload.get("body"),
                data=payload.get("data", {}),
                created_at=now,
            )
            db.add(notification)
            await db.flush()
        return DeliveryReceipt(provider_message_id=delivery_key, delivered_at=now)
