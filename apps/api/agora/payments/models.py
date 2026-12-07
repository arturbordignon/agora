"""Payment provider records.

These rows mirror what the payment provider reports. Their status changes
only in response to verified provider webhooks, never because a browser was
redirected to a success page.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from agora.database.base import Base, TimestampMixin, new_id
from agora.identity.models import enum_column


class PaymentStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUND_PENDING = "refund_pending"
    REFUNDED = "refunded"


class LotStatus(StrEnum):
    AVAILABLE = "available"
    PAYING = "paying"
    PAID = "paid"
    # Held while a refund of its source payment is pending.
    HELD = "held"
    CANCELLED = "cancelled"


class PayoutStatus(StrEnum):
    PROCESSING = "processing"
    PAID = "paid"
    FAILED = "failed"


class RecipientStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    REJECTED = "rejected"


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("provider", "provider_payment_id"),
        CheckConstraint("amount_minor > 0", name="positive_amount"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    provider: Mapped[str] = mapped_column(String(40))
    provider_payment_id: Mapped[str] = mapped_column(String(120))
    livemode: Mapped[bool]
    # What the payment is for, e.g. "bounty_funding", and the id of that thing.
    purpose: Mapped[str] = mapped_column(String(40))
    reference_id: Mapped[uuid.UUID] = mapped_column(index=True)
    payer_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[PaymentStatus] = mapped_column(enum_column(PaymentStatus, "payment_status"))
    checkout_url: Mapped[str] = mapped_column(String(1000))
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    provider_refund_id: Mapped[str | None] = mapped_column(String(120))
    # Recorded from the provider when the payment is captured.
    provider_charge_id: Mapped[str | None] = mapped_column(String(120))
    provider_fee_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class EarningLot(TimestampMixin, Base):
    """Money owed to one person from one funding payment.

    Payouts are made lot by lot, because a provider transfer must name the
    charge that funded it (Stripe requires this in Brazil).
    """

    __tablename__ = "earning_lots"
    __table_args__ = (CheckConstraint("amount_minor > 0", name="positive_amount"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    currency: Mapped[str] = mapped_column(String(3))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    source_payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"))
    # What earned it, e.g. "bounty_award" or "theme_sale", and that thing's id.
    kind: Mapped[str] = mapped_column(String(40))
    reference_id: Mapped[uuid.UUID]
    status: Mapped[LotStatus] = mapped_column(enum_column(LotStatus, "earning_lot_status"))
    # Increments when a payout of this lot fails, so a retry is a new transfer
    # while a crashed request retried with the same attempt cannot double-pay.
    failed_attempts: Mapped[int] = mapped_column(default=0)


class RecipientAccount(TimestampMixin, Base):
    """A user's account at the payment provider for receiving payouts (KYC there)."""

    __tablename__ = "recipient_accounts"
    __table_args__ = (UniqueConstraint("user_id", "provider"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    provider: Mapped[str] = mapped_column(String(40))
    provider_account_id: Mapped[str] = mapped_column(String(120), unique=True)
    status: Mapped[RecipientStatus] = mapped_column(
        enum_column(RecipientStatus, "recipient_status")
    )
    onboarding_url: Mapped[str] = mapped_column(String(1000))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Payout(TimestampMixin, Base):
    __tablename__ = "payouts"
    __table_args__ = (
        UniqueConstraint("provider", "provider_payout_id"),
        CheckConstraint("amount_minor > 0", name="positive_amount"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recipient_accounts.id"))
    provider: Mapped[str] = mapped_column(String(40))
    provider_payout_id: Mapped[str] = mapped_column(String(120))
    livemode: Mapped[bool]
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[PayoutStatus] = mapped_column(enum_column(PayoutStatus, "payout_status"))
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    earning_lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("earning_lots.id"))
    failure_reason: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class WebhookEvent(Base):
    """Every verified provider event, stored once. Duplicates are acknowledged and skipped."""

    __tablename__ = "webhook_events"
    __table_args__ = (UniqueConstraint("provider", "event_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    provider: Mapped[str] = mapped_column(String(40))
    event_id: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
