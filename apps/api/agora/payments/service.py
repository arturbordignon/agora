"""Payments, refunds, recipient onboarding, payouts and webhook processing.

Business domains that take payments (bounties today, marketplace orders later)
register a :class:`PurposeHandler`. This module never imports them, so the
payment flow stays independent of what is being paid for.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from agora.audit import service as audit
from agora.errors import Conflict, DomainError, NotFound, Unavailable
from agora.identity.principal import Principal
from agora.ledger import accounts
from agora.ledger import service as ledger
from agora.ledger.models import Side
from agora.payments.models import (
    Payment,
    PaymentStatus,
    Payout,
    PayoutStatus,
    RecipientAccount,
    RecipientStatus,
    WebhookEvent,
)
from agora.payments.providers.base import (
    CheckoutRequest,
    EventType,
    PaymentProvider,
    ProviderEvent,
)

logger = logging.getLogger("agora.payments")


class PurposeHandler(Protocol):
    def funding_credit_lines(self, db: Session, payment: Payment) -> list[ledger.Line]:
        """Ledger credit lines balancing the provider debit when a payment is captured."""
        ...

    def on_payment_succeeded(self, db: Session, payment: Payment) -> None: ...

    def on_payment_failed(self, db: Session, payment: Payment) -> None: ...

    def on_refund_succeeded(self, db: Session, payment: Payment) -> None: ...

    def on_refund_failed(self, db: Session, payment: Payment) -> None: ...

    def return_path(self, db: Session, payment: Payment) -> str:
        """Web path to send the payer back to after the provider's checkout."""
        ...


def return_path_for(db: Session, payment: Payment) -> str:
    return _handlers[payment.purpose].return_path(db, payment)


_handlers: dict[str, PurposeHandler] = {}


def register_purpose(purpose: str, handler: PurposeHandler) -> None:
    _handlers[purpose] = handler


def require_provider(provider: PaymentProvider | None) -> PaymentProvider:
    if provider is None:
        raise Unavailable("payments are disabled on this instance", code="payments_disabled")
    return provider


def ensure_environment_consistent(db: Session, provider: PaymentProvider) -> None:
    """Refuse to start a live provider against a database holding sandbox money records.

    Sandbox and production must use separate databases, so sandbox balances
    can never be mistaken for real ones.
    """
    if not provider.livemode:
        return
    sandbox_rows = db.scalar(select(func.count()).where(Payment.livemode.is_(False))) or 0
    sandbox_rows += db.scalar(select(func.count()).where(Payout.livemode.is_(False))) or 0
    if sandbox_rows:
        raise RuntimeError(
            "this database contains sandbox payment records; production payments need a "
            "fresh database"
        )


# --- payments ---------------------------------------------------------------


def start_payment(
    db: Session,
    provider: PaymentProvider,
    *,
    payer: Principal,
    payer_email: str,
    purpose: str,
    reference_id: uuid.UUID,
    amount_minor: int,
    currency: str,
    description: str,
    idempotency_key: str,
) -> Payment:
    """Create a hosted checkout, or return the payment already created for this key."""
    existing = db.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key))
    if existing is not None:
        if existing.reference_id != reference_id or existing.amount_minor != amount_minor:
            raise Conflict(
                "idempotency key reused for a different payment", code="idempotency_mismatch"
            )
        return existing
    session = provider.create_checkout(
        CheckoutRequest(
            reference=f"{purpose}:{reference_id}",
            amount_minor=amount_minor,
            currency=currency,
            description=description,
            payer_email=payer_email,
            idempotency_key=idempotency_key,
        )
    )
    payment = Payment(
        provider=provider.name,
        provider_payment_id=session.provider_payment_id,
        livemode=provider.livemode,
        purpose=purpose,
        reference_id=reference_id,
        payer_user_id=payer.user_id,
        amount_minor=amount_minor,
        currency=currency,
        status=PaymentStatus.PENDING,
        checkout_url=session.checkout_url,
        idempotency_key=idempotency_key,
    )
    db.add(payment)
    db.flush()
    audit.record(
        db,
        action="payments.checkout_created",
        target_type="payment",
        target_id=payment.id,
        principal=payer,
        details={
            "purpose": purpose,
            "amount_minor": amount_minor,
            "currency": currency,
            "livemode": provider.livemode,
        },
    )
    return payment


def request_refund(
    db: Session, provider: PaymentProvider, payment: Payment, principal: Principal
) -> Payment:
    if payment.status is PaymentStatus.REFUND_PENDING:
        return payment
    if payment.status is not PaymentStatus.SUCCEEDED:
        raise Conflict("only succeeded payments can be refunded", code="not_refundable")
    payment.provider_refund_id = provider.refund(
        payment.provider_payment_id, payment.amount_minor, f"refund:{payment.id}"
    )
    payment.status = PaymentStatus.REFUND_PENDING
    audit.record(
        db,
        action="payments.refund_requested",
        target_type="payment",
        target_id=payment.id,
        principal=principal,
    )
    return payment


def payment_by_provider_id(db: Session, provider: str, provider_payment_id: str) -> Payment:
    payment = db.scalar(
        select(Payment)
        .where(Payment.provider == provider, Payment.provider_payment_id == provider_payment_id)
        .with_for_update()
    )
    if payment is None:
        raise NotFound("payment not found")
    return payment


# --- recipients and payouts -------------------------------------------------


def recipient_account(
    db: Session, provider_name: str, user_id: uuid.UUID
) -> RecipientAccount | None:
    return db.scalar(
        select(RecipientAccount).where(
            RecipientAccount.user_id == user_id, RecipientAccount.provider == provider_name
        )
    )


def start_recipient_onboarding(
    db: Session, provider: PaymentProvider, principal: Principal, email: str
) -> RecipientAccount:
    existing = recipient_account(db, provider.name, principal.user_id)
    if existing is not None:
        return existing
    onboarding = provider.onboard_recipient(str(principal.user_id), email)
    account = RecipientAccount(
        user_id=principal.user_id,
        provider=provider.name,
        provider_account_id=onboarding.provider_account_id,
        status=RecipientStatus.PENDING,
        onboarding_url=onboarding.onboarding_url,
    )
    db.add(account)
    db.flush()
    return account


def processing_payouts_total(db: Session, user_id: uuid.UUID, currency: str) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(Payout.amount_minor), 0)).where(
                Payout.user_id == user_id,
                Payout.currency == currency,
                Payout.status == PayoutStatus.PROCESSING,
            )
        )
        or 0
    )


def available_for_payout(db: Session, user_id: uuid.UUID, currency: str) -> int:
    owed = ledger.balance_by_code(db, accounts.contributor_payable_code(user_id, currency))
    return owed - processing_payouts_total(db, user_id, currency)


def request_payout(
    db: Session,
    provider: PaymentProvider,
    principal: Principal,
    *,
    currency: str,
    idempotency_key: str,
) -> Payout:
    existing = db.scalar(select(Payout).where(Payout.idempotency_key == idempotency_key))
    if existing is not None:
        return existing
    account = db.scalar(
        select(RecipientAccount)
        .where(
            RecipientAccount.user_id == principal.user_id,
            RecipientAccount.provider == provider.name,
        )
        .with_for_update()
    )  # serializes payout requests per user
    if account is None or account.status is not RecipientStatus.ACTIVE:
        raise Conflict("finish payout account verification first", code="recipient_not_active")
    amount = available_for_payout(db, principal.user_id, currency)
    if amount <= 0:
        raise Conflict("nothing is available for payout", code="nothing_to_pay_out")
    provider_payout_id = provider.create_payout(
        account.provider_account_id, amount, currency, idempotency_key
    )
    payout = Payout(
        user_id=principal.user_id,
        recipient_account_id=account.id,
        provider=provider.name,
        provider_payout_id=provider_payout_id,
        livemode=provider.livemode,
        amount_minor=amount,
        currency=currency,
        status=PayoutStatus.PROCESSING,
        idempotency_key=idempotency_key,
    )
    db.add(payout)
    db.flush()
    audit.record(
        db,
        action="payments.payout_requested",
        target_type="payout",
        target_id=payout.id,
        principal=principal,
        details={"amount_minor": amount, "currency": currency},
    )
    return payout


# --- webhooks -----------------------------------------------------------------


def process_webhook(
    db: Session, provider: PaymentProvider, headers: Mapping[str, str], body: bytes
) -> bool:
    """Verify, deduplicate and apply a provider event.

    Returns False for an already-processed event. Runs in the request
    transaction: if applying the event fails, the dedupe row rolls back too and
    the provider's retry will be processed normally.
    """
    event = provider.verify_webhook(headers, body)
    inserted = db.execute(
        insert(WebhookEvent)
        .values(
            id=uuid.uuid4(),
            provider=provider.name,
            event_id=event.event_id,
            type=event.type.value,
            payload=event.raw,
        )
        .on_conflict_do_nothing(index_elements=["provider", "event_id"])
        .returning(WebhookEvent.id)
    ).first()
    if inserted is None:
        logger.info("duplicate webhook ignored", extra={"fields": {"event_id": event.event_id}})
        return False
    _apply(db, provider, event)
    return True


def _check_amount(event: ProviderEvent, amount_minor: int, currency: str) -> None:
    if event.amount_minor is not None and event.amount_minor != amount_minor:
        raise DomainError(
            "provider amount does not match the recorded amount", code="amount_mismatch"
        )
    if event.currency is not None and event.currency != currency:
        raise DomainError("provider currency does not match", code="amount_mismatch")


def _apply(db: Session, provider: PaymentProvider, event: ProviderEvent) -> None:
    match event.type:
        case EventType.PAYMENT_SUCCEEDED | EventType.PAYMENT_FAILED:
            payment = payment_by_provider_id(db, provider.name, event.object_id)
            _check_amount(event, payment.amount_minor, payment.currency)
            if payment.status is not PaymentStatus.PENDING:
                return  # a late or out-of-order event: the payment already settled
            handler = _handlers[payment.purpose]
            if event.type is EventType.PAYMENT_SUCCEEDED:
                payment.status = PaymentStatus.SUCCEEDED
                ledger.post(
                    db,
                    kind="payment.captured",
                    memo=f"{payment.purpose} payment captured",
                    idempotency_key=f"payment:{payment.id}:captured",
                    reference_type="payment",
                    reference_id=payment.id,
                    lines=[
                        ledger.Line(
                            accounts.provider_clearing(db, payment.provider, payment.currency),
                            Side.DEBIT,
                            payment.amount_minor,
                        ),
                        *handler.funding_credit_lines(db, payment),
                    ],
                )
                handler.on_payment_succeeded(db, payment)
            else:
                payment.status = PaymentStatus.FAILED
                handler.on_payment_failed(db, payment)
        case EventType.REFUND_SUCCEEDED | EventType.REFUND_FAILED:
            refunded = db.scalar(
                select(Payment)
                .where(
                    Payment.provider == provider.name,
                    Payment.provider_refund_id == event.object_id,
                )
                .with_for_update()
            )
            if refunded is None:
                raise NotFound("refund not found")
            if refunded.status is not PaymentStatus.REFUND_PENDING:
                return
            if event.type is EventType.REFUND_SUCCEEDED:
                refunded.status = PaymentStatus.REFUNDED
                _handlers[refunded.purpose].on_refund_succeeded(db, refunded)
            else:
                # The provider could not refund: the money is still held.
                refunded.status = PaymentStatus.SUCCEEDED
                refunded.provider_refund_id = None
                _handlers[refunded.purpose].on_refund_failed(db, refunded)
        case EventType.PAYOUT_PAID | EventType.PAYOUT_FAILED:
            payout = db.scalar(
                select(Payout)
                .where(
                    Payout.provider == provider.name, Payout.provider_payout_id == event.object_id
                )
                .with_for_update()
            )
            if payout is None:
                raise NotFound("payout not found")
            _check_amount(event, payout.amount_minor, payout.currency)
            if payout.status is not PayoutStatus.PROCESSING:
                return
            if event.type is EventType.PAYOUT_PAID:
                payout.status = PayoutStatus.PAID
                ledger.post(
                    db,
                    kind="payout.paid",
                    memo="contributor payout paid",
                    idempotency_key=f"payout:{payout.id}:paid",
                    reference_type="payout",
                    reference_id=payout.id,
                    lines=[
                        ledger.Line(
                            accounts.contributor_payable(db, payout.user_id, payout.currency),
                            Side.DEBIT,
                            payout.amount_minor,
                        ),
                        ledger.Line(
                            accounts.provider_clearing(db, payout.provider, payout.currency),
                            Side.CREDIT,
                            payout.amount_minor,
                        ),
                    ],
                )
            else:
                payout.status = PayoutStatus.FAILED
                payout.failure_reason = event.reason or "reported failed by provider"
        case EventType.RECIPIENT_ACTIVE | EventType.RECIPIENT_REJECTED:
            account = db.scalar(
                select(RecipientAccount).where(
                    RecipientAccount.provider == provider.name,
                    RecipientAccount.provider_account_id == event.object_id,
                )
            )
            if account is None:
                raise NotFound("recipient account not found")
            account.status = (
                RecipientStatus.ACTIVE
                if event.type is EventType.RECIPIENT_ACTIVE
                else RecipientStatus.REJECTED
            )
