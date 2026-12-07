"""Stripe adapter: Checkout for payments, Connect for paying contributors.

Every operation follows Stripe's documentation as verified on 2026-12-07
(see docs/PAYMENT_ARCHITECTURE.md for the sources):

* Payments: Checkout Sessions in ``payment`` mode. Pix is enabled by adding
  ``pix`` to ``payments.stripe.payment_method_types`` (Stripe makes Pix
  invite-only for businesses in Brazil). Fulfilment follows
  ``checkout.session.completed`` (when ``payment_status`` is ``paid``) and
  ``checkout.session.async_payment_succeeded``; ``async_payment_failed`` and
  ``expired`` mark the payment failed.
* Refunds: ``POST /v1/refunds`` by charge; outcomes from ``refund.created``,
  ``refund.updated`` and ``refund.failed`` by refund status.
* Recipients: Accounts v1 with controller properties and Stripe-hosted
  onboarding through single-use account links; readiness from
  ``account.updated`` when the ``transfers`` capability is active.
* Payouts: separate charges and transfers. ``POST /v1/transfers`` with
  ``source_transaction`` (mandatory for transfers involving Brazil). A
  transfer succeeds at creation, so payouts settle synchronously.
* Webhooks: ``Stripe-Signature: t=<unix>,v1=<hex>``, HMAC-SHA256 over
  ``f"{t}." + raw_body`` with the endpoint secret, five-minute tolerance.

Stripe Brazil restricts cross-border flows: a platform in Brazil can pay only
connected accounts in Brazil.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections.abc import Mapping
from typing import Any

import httpx

from agora.payments.providers.base import (
    CaptureDetails,
    CheckoutRequest,
    CheckoutSession,
    EventType,
    PayoutResult,
    ProviderError,
    ProviderEvent,
    RecipientOnboarding,
    WebhookVerificationError,
)

API = "https://api.stripe.com"
SIGNATURE_HEADER = "stripe-signature"
TOLERANCE_SECONDS = 300


def flatten(data: Mapping[str, Any], prefix: str = "") -> dict[str, str]:
    """Encode nested params the way Stripe's form API expects: a[b][0][c]=v."""
    flat: dict[str, str] = {}
    for key, value in data.items():
        name = f"{prefix}[{key}]" if prefix else str(key)
        if value is None:
            continue
        if isinstance(value, Mapping):
            flat.update(flatten(value, name))
        elif isinstance(value, list | tuple):
            for index, item in enumerate(value):
                if isinstance(item, Mapping):
                    flat.update(flatten(item, f"{name}[{index}]"))
                else:
                    flat[f"{name}[{index}]"] = str(item)
        elif isinstance(value, bool):
            flat[name] = "true" if value else "false"
        else:
            flat[name] = str(value)
    return flat


class StripeProvider:
    name = "stripe"

    def __init__(
        self,
        *,
        secret_key: str,
        webhook_secret: str,
        connect_webhook_secret: str | None = None,
        web_origin: str,
        api_version: str | None,
        payment_method_types: list[str],
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not secret_key.startswith(("sk_test_", "sk_live_", "rk_test_", "rk_live_")):
            raise ValueError("stripe_secret_key must be a Stripe secret or restricted key")
        self.livemode = "_live_" in secret_key
        # Connect events (account.updated for connected accounts) arrive on a
        # separate endpoint with its own signing secret; accept either.
        self._webhook_secrets = [
            secret.encode() for secret in (webhook_secret, connect_webhook_secret) if secret
        ]
        self._web = web_origin.rstrip("/")
        self._payment_method_types = payment_method_types
        headers = {"Authorization": f"Bearer {secret_key}"}
        if api_version:
            headers["Stripe-Version"] = api_version
        self._http = httpx.Client(base_url=API, headers=headers, timeout=20.0, transport=transport)

    # --- HTTP -------------------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        *,
        data: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        try:
            response = self._http.request(
                method,
                path,
                data=flatten(data) if data else None,
                params=flatten(params) if params else None,
                headers=headers,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"could not reach Stripe: {exc}") from exc
        payload: dict[str, Any] = response.json() if response.content else {}
        if response.is_error:
            message = (payload.get("error") or {}).get("message") or f"HTTP {response.status_code}"
            raise ProviderError(f"Stripe refused the request: {message}")
        return payload

    # --- payments -----------------------------------------------------------------

    def create_checkout(self, request: CheckoutRequest) -> CheckoutSession:
        session = self._request(
            "POST",
            "/v1/checkout/sessions",
            idempotency_key=request.idempotency_key,
            data={
                "mode": "payment",
                "payment_method_types": self._payment_method_types,
                "line_items": [
                    {
                        "quantity": 1,
                        "price_data": {
                            "currency": request.currency.lower(),
                            "unit_amount": request.amount_minor,
                            "product_data": {"name": request.description[:250]},
                        },
                    }
                ],
                "customer_email": request.payer_email,
                "client_reference_id": request.reference,
                "metadata": {"agora_reference": request.reference},
                "payment_intent_data": {"metadata": {"agora_reference": request.reference}},
                "success_url": request.success_url,
                "cancel_url": request.cancel_url,
            },
        )
        return CheckoutSession(provider_payment_id=session["id"], checkout_url=session["url"])

    def capture_details(self, provider_payment_id: str) -> CaptureDetails:
        session = self._request(
            "GET",
            f"/v1/checkout/sessions/{provider_payment_id}",
            params={"expand": ["payment_intent.latest_charge.balance_transaction"]},
        )
        intent = session.get("payment_intent") or {}
        charge = intent.get("latest_charge") if isinstance(intent, dict) else None
        if not isinstance(charge, dict):
            raise ProviderError("Stripe returned no charge for this payment")
        balance = charge.get("balance_transaction")
        fee = int(balance.get("fee", 0)) if isinstance(balance, dict) else 0
        return CaptureDetails(charge_id=str(charge["id"]), fee_minor=fee)

    def refund(
        self,
        provider_payment_id: str,
        charge_id: str | None,
        amount_minor: int,
        idempotency_key: str,
    ) -> str:
        if charge_id is None:
            charge_id = self.capture_details(provider_payment_id).charge_id
        refund = self._request(
            "POST",
            "/v1/refunds",
            idempotency_key=idempotency_key,
            data={"charge": charge_id, "amount": amount_minor},
        )
        return str(refund["id"])

    # --- recipients and payouts -------------------------------------------------

    def onboard_recipient(self, user_reference: str, email: str) -> RecipientOnboarding:
        account = self._request(
            "POST",
            "/v1/accounts",
            idempotency_key=f"agora-recipient-{user_reference}",
            data={
                "controller": {
                    "fees": {"payer": "application"},
                    "losses": {"payments": "application"},
                    "stripe_dashboard": {"type": "express"},
                },
                "capabilities": {"transfers": {"requested": True}},
                "email": email,
                "metadata": {"agora_user": user_reference},
            },
        )
        account_id = str(account["id"])
        return RecipientOnboarding(account_id, self.onboarding_link(account_id))

    def onboarding_link(self, provider_account_id: str) -> str:
        link = self._request(
            "POST",
            "/v1/account_links",
            data={
                "account": provider_account_id,
                "type": "account_onboarding",
                "collection_options": {"fields": "eventually_due"},
                "refresh_url": f"{self._web}/earnings/payout-account",
                "return_url": f"{self._web}/earnings?onboarding=returned",
            },
        )
        return str(link["url"])

    def create_payout(
        self,
        provider_account_id: str,
        amount_minor: int,
        currency: str,
        source_charge_id: str | None,
        idempotency_key: str,
    ) -> PayoutResult:
        if source_charge_id is None:
            raise ProviderError("Stripe transfers need the charge that funded them")
        transfer = self._request(
            "POST",
            "/v1/transfers",
            idempotency_key=idempotency_key,
            data={
                "amount": amount_minor,
                "currency": currency.lower(),
                "destination": provider_account_id,
                "source_transaction": source_charge_id,
                "metadata": {"agora_payout": idempotency_key},
            },
        )
        # A transfer is complete once created; Stripe executes it when the
        # source charge's funds become available.
        return PayoutResult(provider_payout_id=str(transfer["id"]), settled=True)

    # --- webhooks -----------------------------------------------------------------

    def _expected_signatures(self, timestamp: int, body: bytes) -> list[str]:
        message = f"{timestamp}.".encode() + body
        return [
            hmac.new(secret, message, hashlib.sha256).hexdigest()
            for secret in self._webhook_secrets
        ]

    def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> ProviderEvent:
        header = next((v for k, v in headers.items() if k.lower() == SIGNATURE_HEADER), "")
        timestamp: int | None = None
        signatures: list[str] = []
        for item in header.split(","):
            key, _, value = item.strip().partition("=")
            if key == "t" and value.isdigit():
                timestamp = int(value)
            elif key == "v1":
                signatures.append(value)
        if timestamp is None or not signatures:
            raise WebhookVerificationError("missing or malformed Stripe-Signature header")
        if abs(time.time() - timestamp) > TOLERANCE_SECONDS:
            raise WebhookVerificationError("signature timestamp outside tolerance")
        # Several v1 values appear while an endpoint secret is being rotated.
        if not any(
            hmac.compare_digest(expected, signature)
            for expected in self._expected_signatures(timestamp, body)
            for signature in signatures
        ):
            raise WebhookVerificationError("signature mismatch")
        try:
            event = json.loads(body)
            obj = event["data"]["object"]
            event_id = str(event["id"])
            kind = str(event["type"])
        except (ValueError, KeyError, TypeError) as exc:
            raise WebhookVerificationError("malformed event payload") from exc
        if bool(event.get("livemode")) != self.livemode:
            raise WebhookVerificationError("event mode does not match the configured key")
        return self._translate(event_id, kind, obj, event)

    def _translate(
        self, event_id: str, kind: str, obj: dict[str, Any], raw: dict[str, Any]
    ) -> ProviderEvent:
        def ignored() -> ProviderEvent:
            return ProviderEvent(event_id, EventType.IGNORED, str(obj.get("id", "")), raw=raw)

        def money(event_type: EventType) -> ProviderEvent:
            currency = obj.get("currency")
            return ProviderEvent(
                event_id,
                event_type,
                str(obj["id"]),
                amount_minor=obj.get("amount_total", obj.get("amount")),
                currency=currency.upper() if isinstance(currency, str) else None,
                reason=obj.get("failure_reason"),
                raw=raw,
            )

        if kind == "checkout.session.completed":
            return (
                money(EventType.PAYMENT_SUCCEEDED)
                if obj.get("payment_status") == "paid"
                else ignored()
            )
        if kind == "checkout.session.async_payment_succeeded":
            return money(EventType.PAYMENT_SUCCEEDED)
        if kind in ("checkout.session.async_payment_failed", "checkout.session.expired"):
            return money(EventType.PAYMENT_FAILED)
        if kind in ("refund.created", "refund.updated", "refund.failed"):
            status = obj.get("status")
            if status == "succeeded":
                return money(EventType.REFUND_SUCCEEDED)
            if kind == "refund.failed" or status in ("failed", "canceled"):
                return money(EventType.REFUND_FAILED)
            return ignored()
        if kind == "account.updated":
            capabilities = obj.get("capabilities") or {}
            disabled = (obj.get("requirements") or {}).get("disabled_reason") or ""
            if capabilities.get("transfers") == "active":
                return ProviderEvent(event_id, EventType.RECIPIENT_ACTIVE, str(obj["id"]), raw=raw)
            if disabled.startswith("rejected"):
                return ProviderEvent(
                    event_id, EventType.RECIPIENT_REJECTED, str(obj["id"]), reason=disabled, raw=raw
                )
            return ignored()
        return ignored()
