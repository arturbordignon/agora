"""The contract every payment provider adapter implements.

AGORA never handles card numbers: payers enter payment details on the
provider's hosted checkout. Adapters translate between AGORA and one
provider's API and webhook format. See docs/PAYMENT_ARCHITECTURE.md.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol


class EventType(StrEnum):
    PAYMENT_SUCCEEDED = "payment.succeeded"
    PAYMENT_FAILED = "payment.failed"
    REFUND_SUCCEEDED = "refund.succeeded"
    REFUND_FAILED = "refund.failed"
    PAYOUT_PAID = "payout.paid"
    PAYOUT_FAILED = "payout.failed"
    RECIPIENT_ACTIVE = "recipient.active"
    RECIPIENT_REJECTED = "recipient.rejected"


class WebhookVerificationError(Exception):
    """The request did not come from the provider, or was altered or replayed."""


@dataclass(frozen=True)
class CheckoutRequest:
    reference: str
    amount_minor: int
    currency: str
    description: str
    payer_email: str
    idempotency_key: str


@dataclass(frozen=True)
class CheckoutSession:
    provider_payment_id: str
    checkout_url: str


@dataclass(frozen=True)
class RecipientOnboarding:
    provider_account_id: str
    onboarding_url: str


@dataclass(frozen=True)
class ProviderEvent:
    """A verified, provider-neutral webhook event."""

    event_id: str
    type: EventType
    # The provider id of the payment, payout or recipient account concerned.
    object_id: str
    amount_minor: int | None = None
    currency: str | None = None
    reason: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class PaymentProvider(Protocol):
    name: str
    livemode: bool

    def create_checkout(self, request: CheckoutRequest) -> CheckoutSession: ...

    def refund(self, provider_payment_id: str, amount_minor: int, idempotency_key: str) -> str:
        """Request a refund; completion arrives as a webhook. Returns the refund id."""
        ...

    def onboard_recipient(self, user_reference: str, email: str) -> RecipientOnboarding: ...

    def create_payout(
        self, provider_account_id: str, amount_minor: int, currency: str, idempotency_key: str
    ) -> str:
        """Request a payout; completion arrives as a webhook. Returns the payout id."""
        ...

    def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> ProviderEvent: ...
