"""Builds the configured payment provider at startup."""

from __future__ import annotations

import logging
import secrets

from agora.config import PaymentMode, SecretStore, Settings
from agora.payments.providers.base import PaymentProvider
from agora.payments.providers.sandbox import SandboxProvider

logger = logging.getLogger("agora.payments")


def build_provider(settings: Settings, secret_store: SecretStore) -> PaymentProvider | None:
    payments = settings.payments
    if payments.mode is PaymentMode.DISABLED:
        return None
    if payments.provider == "sandbox":
        secret = secret_store.get("sandbox_webhook_secret")
        if secret is None:
            secret = secrets.token_hex(24)
            logger.warning(
                "no sandbox_webhook_secret configured; using a random one for this process"
            )
        return SandboxProvider(secret, settings.server.web_origin)
    # Real provider adapters are added here once implemented and verified
    # against the provider's current documentation.
    raise RuntimeError(f"payment provider {payments.provider!r} is not implemented")
