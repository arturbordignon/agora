"""Payments, refunds, recipient onboarding, earnings, payouts and webhooks.

Business domains that take payments (bounties, themes, and marketplace orders
later) register a :class:`PurposeHandler`. This module never imports them, so
the payment flow stays independent of what is being paid for.

Money owed to a person is tracked as **earning lots**, one per funding
payment. Payouts are made lot by lot because a provider transfer has to name
the charge that funded it (Stripe makes this mandatory for Brazil).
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
from agora.errors import Conflict, DomainError, Unavailable
from agora.identity.principal import Principal
from agora.ledger import accounts
from agora.ledger import service as ledger
from agora.ledger.models import Side
from agora.payments.models import (
    EarningLot,
    LotStatus,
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
    ProviderError,
    ProviderEvent,
)

logger = logging.getLogger("agora.payments")

OWED_LOT_STATUSES = (LotStatus.AVAILABLE, LotStatus.PAYING, LotStatus.HELD)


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


_handlers: dict[str, PurposeHandler] = {}


def register_purpose(purpose: str, handler: PurposeHandler) -> None:
    _handlers[purpose] = handler


def return_path_for(db: Session, payment: Payment) -> str:
    return _handlers[payment.purpose].return_path(db, payment)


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
    return_url: str,
) -> Payment:
    """Create a hosted checkout, or return the payment already created for this key."""
    existing = db.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key))
    if existing is not None:
        if existing.reference_id != reference_id or existing.amount_minor != amount_minor:
            raise Conflict(
                "idempotency key reused for a different payment", code="idempotency_mismatch"
            )
        return existing
    separator = "&" if "?" in return_url else "?"
    try:
        session = provider.create_checkout(
            CheckoutRequest(
                reference=f"{purpose}:{reference_id}",
                amount_minor=amount_minor,
                currency=currency,
                description=description,
                payer_email=payer_email,
                idempotency_key=idempotency_key,
                success_url=f"{return_url}{separator}checkout=success",
                cancel_url=f"{return_url}{separator}checkout=cancelled",
            )
        )
    except ProviderError as exc:
        raise Unavailable(str(exc), code="provider_error") from exc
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
    try:
        payment.provider_refund_id = provider.refund(
            payment.provider_payment_id,
            payment.provider_charge_id,
            payment.amount_minor,
            f"agora-refund-{payment.id}",
        )
    except ProviderError as exc:
        raise Unavailable(str(exc), code="provider_error") from exc
    payment.status = PaymentStatus.REFUND_PENDING
    audit.record(
        db,
        action="payments.refund_requested",
        target_type="payment",
        target_id=payment.id,
        principal=principal,
    )
    return payment


def payment_by_provider_id(db: Session, provider: str, provider_payment_id: str) -> Payment | None:
    return db.scalar(
        select(Payment)
        .where(Payment.provider == provider, Payment.provider_payment_id == provider_payment_id)
        .with_for_update()
    )


# --- earnings ---------------------------------------------------------------


def add_earning(
    db: Session,
    *,
    user_id: uuid.UUID,
    currency: str,
    amount_minor: int,
    source_payment_id: uuid.UUID,
    kind: str,
    reference_id: uuid.UUID,
) -> EarningLot:
    """Record money owed from one funding payment. Call alongside the ledger credit."""
    lot = EarningLot(
        user_id=user_id,
        currency=currency,
        amount_minor=amount_minor,
        source_payment_id=source_payment_id,
        kind=kind,
        reference_id=reference_id,
        status=LotStatus.AVAILABLE,
    )
    db.add(lot)
    db.flush()
    return lot


def lots_for_payment(db: Session, payment_id: uuid.UUID) -> list[EarningLot]:
    return list(
        db.scalars(
            select(EarningLot).where(EarningLot.source_payment_id == payment_id).with_for_update()
        )
    )


def hold_lots(db: Session, payment_id: uuid.UUID) -> None:
    """Freeze the lots a payment funded while it is refunded. Refused once paid out."""
    lots = lots_for_payment(db, payment_id)
    if any(lot.status in (LotStatus.PAYING, LotStatus.PAID) for lot in lots):
        raise Conflict(
            "this money has already been paid out; refund it outside AGORA",
            code="refund_not_covered",
        )
    for lot in lots:
        if lot.status is LotStatus.AVAILABLE:
            lot.status = LotStatus.HELD


def release_lots(db: Session, payment_id: uuid.UUID) -> None:
    for lot in lots_for_payment(db, payment_id):
        if lot.status is LotStatus.HELD:
            lot.status = LotStatus.AVAILABLE


def cancel_lots(db: Session, payment_id: uuid.UUID) -> None:
    for lot in lots_for_payment(db, payment_id):
        if lot.status is LotStatus.HELD:
            lot.status = LotStatus.CANCELLED


def available_for_payout(db: Session, user_id: uuid.UUID, currency: str) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(EarningLot.amount_minor), 0)).where(
                EarningLot.user_id == user_id,
                EarningLot.currency == currency,
                EarningLot.status == LotStatus.AVAILABLE,
            )
        )
        or 0
    )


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
    """Create the payout account at the provider, or issue a fresh link to continue it."""
    existing = recipient_account(db, provider.name, principal.user_id)
    try:
        if existing is not None:
            if existing.status is RecipientStatus.PENDING:
                existing.onboarding_url = provider.onboarding_link(existing.provider_account_id)
            return existing
        onboarding = provider.onboard_recipient(str(principal.user_id), email)
    except ProviderError as exc:
        raise Unavailable(str(exc), code="provider_error") from exc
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


def request_payout(
    db: Session, provider: PaymentProvider, principal: Principal, *, currency: str
) -> list[Payout]:
    """Pay out every available lot in ``currency``, one provider transfer per lot.

    Each transfer's idempotency key is derived from the lot and its failed
    attempts, so retrying after a crash returns the same transfer instead of
    sending the money twice.
    """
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
    lots = list(
        db.scalars(
            select(EarningLot)
            .where(
                EarningLot.user_id == principal.user_id,
                EarningLot.currency == currency,
                EarningLot.status == LotStatus.AVAILABLE,
            )
            .order_by(EarningLot.created_at)
            .with_for_update()
        )
    )
    if not lots:
        raise Conflict("nothing is available for payout", code="nothing_to_pay_out")
    payouts = []
    for lot in lots:
        source = db.get(Payment, lot.source_payment_id)
        assert source is not None
        key = f"agora-lot-{lot.id}-{lot.failed_attempts}"
        try:
            result = provider.create_payout(
                account.provider_account_id,
                lot.amount_minor,
                currency,
                source.provider_charge_id,
                key,
            )
        except ProviderError as exc:
            raise Unavailable(str(exc), code="provider_error") from exc
        payout = Payout(
            user_id=principal.user_id,
            recipient_account_id=account.id,
            provider=provider.name,
            provider_payout_id=result.provider_payout_id,
            livemode=provider.livemode,
            amount_minor=lot.amount_minor,
            currency=currency,
            status=PayoutStatus.PROCESSING,
            idempotency_key=key,
            earning_lot_id=lot.id,
        )
        db.add(payout)
        db.flush()
        lot.status = LotStatus.PAYING
        audit.record(
            db,
            action="payments.payout_requested",
            target_type="payout",
            target_id=payout.id,
            principal=principal,
            details={"amount_minor": lot.amount_minor, "currency": currency, "lot_id": str(lot.id)},
        )
        if result.settled:
            _payout_paid(db, payout)
        payouts.append(payout)
    return payouts


def _payout_paid(db: Session, payout: Payout) -> None:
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
    if payout.earning_lot_id is not None:
        lot = db.get(EarningLot, payout.earning_lot_id)
        if lot is not None:
            lot.status = LotStatus.PAID


def _payout_failed(db: Session, payout: Payout, reason: str | None) -> None:
    payout.status = PayoutStatus.FAILED
    payout.failure_reason = reason or "reported failed by provider"
    if payout.earning_lot_id is not None:
        lot = db.get(EarningLot, payout.earning_lot_id)
        if lot is not None and lot.status is LotStatus.PAYING:
            lot.status = LotStatus.AVAILABLE
            lot.failed_attempts += 1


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


def _unknown(event: ProviderEvent) -> None:
    # Providers send events for objects AGORA did not create (other integrations,
    # dashboard actions). Acknowledge them so the provider stops retrying.
    logger.info(
        "webhook for an unknown object ignored",
        extra={"fields": {"event_id": event.event_id, "type": event.type.value}},
    )


def _captured(db: Session, provider: PaymentProvider, payment: Payment) -> None:
    handler = _handlers[payment.purpose]
    try:
        details = provider.capture_details(payment.provider_payment_id)
    except ProviderError as exc:
        # Raising rolls the webhook back so the provider retries it later.
        raise Unavailable(str(exc), code="provider_error") from exc
    payment.status = PaymentStatus.SUCCEEDED
    payment.provider_charge_id = details.charge_id
    payment.provider_fee_minor = details.fee_minor
    clearing = accounts.provider_clearing(db, payment.provider, payment.currency)
    ledger.post(
        db,
        kind="payment.captured",
        memo=f"{payment.purpose} payment captured",
        idempotency_key=f"payment:{payment.id}:captured",
        reference_type="payment",
        reference_id=payment.id,
        lines=[
            ledger.Line(clearing, Side.DEBIT, payment.amount_minor),
            *handler.funding_credit_lines(db, payment),
        ],
    )
    if details.fee_minor:
        ledger.post(
            db,
            kind="payment.provider_fee",
            memo="payment provider processing fee",
            idempotency_key=f"payment:{payment.id}:fee",
            reference_type="payment",
            reference_id=payment.id,
            lines=[
                ledger.Line(
                    accounts.provider_fees(db, payment.currency), Side.DEBIT, details.fee_minor
                ),
                ledger.Line(clearing, Side.CREDIT, details.fee_minor),
            ],
        )
    handler.on_payment_succeeded(db, payment)


def _apply(db: Session, provider: PaymentProvider, event: ProviderEvent) -> None:
    match event.type:
        case EventType.IGNORED:
            return
        case EventType.PAYMENT_SUCCEEDED | EventType.PAYMENT_FAILED:
            payment = payment_by_provider_id(db, provider.name, event.object_id)
            if payment is None:
                return _unknown(event)
            _check_amount(event, payment.amount_minor, payment.currency)
            if payment.status is not PaymentStatus.PENDING:
                return  # a late or out-of-order event: the payment already settled
            if event.type is EventType.PAYMENT_SUCCEEDED:
                _captured(db, provider, payment)
            else:
                payment.status = PaymentStatus.FAILED
                _handlers[payment.purpose].on_payment_failed(db, payment)
        case EventType.REFUND_SUCCEEDED | EventType.REFUND_FAILED:
            refunded = db.scalar(
                select(Payment)
                .where(
                    Payment.provider == provider.name, Payment.provider_refund_id == event.object_id
                )
                .with_for_update()
            )
            if refunded is None:
                return _unknown(event)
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
                return _unknown(event)
            _check_amount(event, payout.amount_minor, payout.currency)
            if payout.status is not PayoutStatus.PROCESSING:
                return
            if event.type is EventType.PAYOUT_PAID:
                _payout_paid(db, payout)
            else:
                _payout_failed(db, payout, event.reason)
        case EventType.RECIPIENT_ACTIVE | EventType.RECIPIENT_REJECTED:
            account = db.scalar(
                select(RecipientAccount).where(
                    RecipientAccount.provider == provider.name,
                    RecipientAccount.provider_account_id == event.object_id,
                )
            )
            if account is None:
                return _unknown(event)
            account.status = (
                RecipientStatus.ACTIVE
                if event.type is EventType.RECIPIENT_ACTIVE
                else RecipientStatus.REJECTED
            )
