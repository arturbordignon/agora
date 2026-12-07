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
    # A verified event AGORA does not act on (recorded, then skipped).
    IGNORED = "ignored"


class WebhookVerificationError(Exception):
    """The request did not come from the provider, or was altered or replayed."""


class ProviderError(Exception):
    """The provider refused or failed a request; the message is safe to show."""


@dataclass(frozen=True)
class CheckoutRequest:
    reference: str
    amount_minor: int
    currency: str
    description: str
    payer_email: str
    idempotency_key: str
    # Absolute URLs the provider returns the payer to.
    success_url: str
    cancel_url: str


@dataclass(frozen=True)
class CheckoutSession:
    provider_payment_id: str
    checkout_url: str


@dataclass(frozen=True)
class CaptureDetails:
    """What the provider recorded for a captured payment."""

    # The charge that funds later transfers (Stripe requires it in Brazil).
    charge_id: str
    # The provider's processing fee, paid by the platform.
    fee_minor: int


@dataclass(frozen=True)
class RecipientOnboarding:
    provider_account_id: str
    onboarding_url: str


@dataclass(frozen=True)
class PayoutResult:
    provider_payout_id: str
    # True when the provider completed the transfer in the request itself;
    # False when completion arrives later as a webhook.
    settled: bool


@dataclass(frozen=True)
class ProviderEvent:
    """A verified, provider-neutral webhook event."""

    event_id: str
    type: EventType
    # The provider id of the payment, refund, payout or recipient account.
    object_id: str
    amount_minor: int | None = None
    currency: str | None = None
    reason: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class PaymentProvider(Protocol):
    name: str
    livemode: bool

    def create_checkout(self, request: CheckoutRequest) -> CheckoutSession: ...

    def capture_details(self, provider_payment_id: str) -> CaptureDetails: ...

    def refund(
        self,
        provider_payment_id: str,
        charge_id: str | None,
        amount_minor: int,
        idempotency_key: str,
    ) -> str:
        """Request a refund; completion arrives as a webhook. Returns the refund id."""
        ...

    def onboard_recipient(self, user_reference: str, email: str) -> RecipientOnboarding: ...

    def onboarding_link(self, provider_account_id: str) -> str:
        """A fresh link to continue the provider's verification (links can be single-use)."""
        ...

    def create_payout(
        self,
        provider_account_id: str,
        amount_minor: int,
        currency: str,
        source_charge_id: str | None,
        idempotency_key: str,
    ) -> PayoutResult:
        """Send money to a verified recipient, funded by ``source_charge_id`` when given."""
        ...

    def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> ProviderEvent: ...
