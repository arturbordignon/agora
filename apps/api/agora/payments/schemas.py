from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from agora.payments.models import PaymentStatus, PayoutStatus, RecipientStatus


class CurrencyEarnings(BaseModel):
    currency: str
    # Total ever awarded to you (after platform fees).
    awarded_minor: int
    # Confirmed paid by the provider.
    paid_out_minor: int
    # Requested and not yet confirmed by the provider.
    processing_minor: int
    # Can be requested now. Zero until your payout account is verified.
    available_minor: int
    owed_minor: int


class RecipientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    provider: str
    status: RecipientStatus
    onboarding_url: str


class EarningsOut(BaseModel):
    payments_mode: str
    recipient: RecipientOut | None
    currencies: list[CurrencyEarnings]


class PayoutIn(BaseModel):
    currency: str = Field(min_length=3, max_length=3)


class PayoutOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    amount_minor: int
    currency: str
    status: PayoutStatus
    livemode: bool
    failure_reason: str | None
    created_at: datetime


class WebhookAck(BaseModel):
    received: bool
    duplicate: bool


class SandboxCheckoutOut(BaseModel):
    provider_payment_id: str
    purpose: str
    reference_id: uuid.UUID
    amount_minor: int
    currency: str
    status: PaymentStatus
    # Where the web app returns the payer when the checkout ends.
    return_path: str


class SandboxOutcomeIn(BaseModel):
    outcome: Literal["succeeded", "failed"]
