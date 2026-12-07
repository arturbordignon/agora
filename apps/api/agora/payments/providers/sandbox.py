"""Sandbox provider: a local stand-in for a real payment provider.

It moves no money. Checkouts, refunds, payouts and recipient onboarding are
recorded as pending, and a person completes them by pressing a button on a
page clearly marked SANDBOX, which sends a signed webhook through exactly the
same verification and processing path a real provider's webhook uses.

Signature scheme: header ``Agora-Sandbox-Signature: t=<unix>,v1=<hex>`` where
``hex = HMAC-SHA256(secret, f"{t}." + body)``. Events older than five minutes
are rejected to limit replay.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from collections.abc import Mapping
from typing import Any

from agora.payments.providers.base import (
    CaptureDetails,
    CheckoutRequest,
    CheckoutSession,
    EventType,
    PayoutResult,
    ProviderEvent,
    RecipientOnboarding,
    WebhookVerificationError,
)

SIGNATURE_HEADER = "agora-sandbox-signature"
TOLERANCE_SECONDS = 300


class SandboxProvider:
    name = "sandbox"
    livemode = False

    def __init__(self, webhook_secret: str, web_origin: str) -> None:
        self._secret = webhook_secret.encode()
        self._web = web_origin.rstrip("/")

    def create_checkout(self, request: CheckoutRequest) -> CheckoutSession:
        payment_id = f"sbx_pay_{uuid.uuid4().hex}"
        return CheckoutSession(payment_id, f"{self._web}/sandbox/checkout/{payment_id}")

    def capture_details(self, provider_payment_id: str) -> CaptureDetails:
        # The sandbox charges no fee.
        return CaptureDetails(charge_id=f"sbx_ch_{provider_payment_id}", fee_minor=0)

    def refund(
        self,
        provider_payment_id: str,
        charge_id: str | None,
        amount_minor: int,
        idempotency_key: str,
    ) -> str:
        return f"sbx_ref_{uuid.uuid4().hex}"

    def onboard_recipient(self, user_reference: str, email: str) -> RecipientOnboarding:
        account_id = f"sbx_acct_{uuid.uuid4().hex}"
        return RecipientOnboarding(account_id, self.onboarding_link(account_id))

    def onboarding_link(self, provider_account_id: str) -> str:
        return f"{self._web}/sandbox/onboarding/{provider_account_id}"

    def create_payout(
        self,
        provider_account_id: str,
        amount_minor: int,
        currency: str,
        source_charge_id: str | None,
        idempotency_key: str,
    ) -> PayoutResult:
        # Completion arrives when someone presses the sandbox button.
        return PayoutResult(provider_payout_id=f"sbx_po_{uuid.uuid4().hex}", settled=False)

    # --- webhooks -----------------------------------------------------------

    def sign(self, body: bytes, timestamp: int | None = None) -> str:
        t = int(time.time()) if timestamp is None else timestamp
        digest = hmac.new(self._secret, f"{t}.".encode() + body, hashlib.sha256).hexdigest()
        return f"t={t},v1={digest}"

    def build_event(
        self,
        type: EventType,
        object_id: str,
        *,
        amount_minor: int | None = None,
        currency: str | None = None,
        reason: str | None = None,
    ) -> tuple[bytes, dict[str, str]]:
        """Produce a signed webhook request body and headers (sandbox only)."""
        payload: dict[str, Any] = {
            "id": f"sbx_evt_{uuid.uuid4().hex}",
            "type": type.value,
            "object_id": object_id,
            "amount_minor": amount_minor,
            "currency": currency,
            "reason": reason,
        }
        body = json.dumps(payload, separators=(",", ":")).encode()
        return body, {SIGNATURE_HEADER: self.sign(body)}

    def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> ProviderEvent:
        header = next((v for k, v in headers.items() if k.lower() == SIGNATURE_HEADER), "")
        parts = dict(item.split("=", 1) for item in header.split(",") if "=" in item)
        try:
            timestamp = int(parts["t"])
            signature = parts["v1"]
        except (KeyError, ValueError) as exc:
            raise WebhookVerificationError("missing or malformed signature header") from exc
        if abs(time.time() - timestamp) > TOLERANCE_SECONDS:
            raise WebhookVerificationError("signature timestamp outside tolerance")
        expected = self.sign(body, timestamp).split("v1=", 1)[1]
        if not hmac.compare_digest(expected, signature):
            raise WebhookVerificationError("signature mismatch")
        try:
            payload = json.loads(body)
            return ProviderEvent(
                event_id=str(payload["id"]),
                type=EventType(payload["type"]),
                object_id=str(payload["object_id"]),
                amount_minor=payload.get("amount_minor"),
                currency=payload.get("currency"),
                reason=payload.get("reason"),
                raw=payload,
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise WebhookVerificationError("malformed event payload") from exc
