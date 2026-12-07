"""Builds the configured payment provider at startup."""

from __future__ import annotations

import logging
import secrets

from agora.config import ConfigError, PaymentMode, SecretStore, Settings
from agora.payments.providers.base import PaymentProvider
from agora.payments.providers.sandbox import SandboxProvider
from agora.payments.providers.stripe import StripeProvider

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
    if payments.provider == "stripe":
        secret_key = secret_store.get("stripe_secret_key")
        webhook_secret = secret_store.get("stripe_webhook_secret")
        if not secret_key or not webhook_secret:
            raise ConfigError(
                "payments.provider = 'stripe' needs the stripe_secret_key and "
                "stripe_webhook_secret secrets"
            )
        provider = StripeProvider(
            secret_key=secret_key,
            webhook_secret=webhook_secret,
            connect_webhook_secret=secret_store.get("stripe_connect_webhook_secret"),
            web_origin=settings.server.web_origin,
            api_version=payments.stripe.api_version or None,
            payment_method_types=payments.stripe.payment_method_types,
        )
        # Test keys never move real money; live keys only in production mode.
        if provider.livemode != (payments.mode is PaymentMode.PRODUCTION):
            raise ConfigError(
                "use Stripe test keys with payments.mode = 'sandbox' and live keys only with "
                "payments.mode = 'production'"
            )
        return provider
    raise ConfigError(f"payment provider {payments.provider!r} is not implemented")
