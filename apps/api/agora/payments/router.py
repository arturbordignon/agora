from __future__ import annotations

import uuid
from collections.abc import Mapping

from fastapi import APIRouter, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agora.dependencies import CurrentHuman, DbDep, ProviderDep, SettingsDep
from agora.errors import DomainError, Forbidden, NotFound
from agora.identity import service as identity
from agora.ledger.models import LedgerAccount, LedgerLine, Side
from agora.payments import service
from agora.payments.models import Payment, PaymentStatus, Payout, PayoutStatus
from agora.payments.providers.base import EventType, PaymentProvider, WebhookVerificationError
from agora.payments.providers.sandbox import SandboxProvider
from agora.payments.schemas import (
    CurrencyEarnings,
    EarningsOut,
    PayoutIn,
    PayoutOut,
    RecipientOut,
    SandboxCheckoutOut,
    SandboxOutcomeIn,
    WebhookAck,
)

router = APIRouter(tags=["payments"])


@router.post("/webhooks/{provider_name}", response_model=WebhookAck)
async def receive_webhook(provider_name: str, request: Request) -> WebhookAck:
    """Provider webhooks. Authenticated by signature, not by session."""
    provider: PaymentProvider | None = request.app.state.payment_provider
    if provider is None or provider.name != provider_name:
        raise NotFound("unknown payment provider")
    body = await request.body()
    try:
        with request.app.state.db.transaction() as db:
            processed = service.process_webhook(db, provider, request.headers, body)
    except WebhookVerificationError as exc:
        raise DomainError(str(exc), code="invalid_signature") from exc
    return WebhookAck(received=True, duplicate=not processed)


@router.get("/me/earnings", response_model=EarningsOut)
def earnings(
    principal: CurrentHuman, db: DbDep, settings: SettingsDep, provider: ProviderDep
) -> EarningsOut:
    recipient = (
        service.recipient_account(db, provider.name, principal.user_id) if provider else None
    )
    rows = db.execute(
        select(
            LedgerAccount.currency,
            func.coalesce(
                func.sum(LedgerLine.amount_minor).filter(LedgerLine.side == Side.CREDIT), 0
            ),
            func.coalesce(
                func.sum(LedgerLine.amount_minor).filter(LedgerLine.side == Side.DEBIT), 0
            ),
        )
        .join(LedgerLine, LedgerLine.account_id == LedgerAccount.id)
        .where(
            LedgerAccount.owner_user_id == principal.user_id,
            LedgerAccount.code.startswith("contributor_payable:"),
        )
        .group_by(LedgerAccount.currency)
    )
    currencies = []
    for currency, credited, debited in rows:
        paid = int(
            db.scalar(
                select(func.coalesce(func.sum(Payout.amount_minor), 0)).where(
                    Payout.user_id == principal.user_id,
                    Payout.currency == currency,
                    Payout.status == PayoutStatus.PAID,
                )
            )
            or 0
        )
        active = recipient is not None and recipient.status.value == "active"
        available = service.available_for_payout(db, principal.user_id, currency)
        currencies.append(
            CurrencyEarnings(
                currency=currency,
                # Credits net of refunds: what was earned and not taken back.
                awarded_minor=int(credited) - (int(debited) - paid),
                paid_out_minor=paid,
                processing_minor=service.processing_payouts_total(db, principal.user_id, currency),
                owed_minor=int(credited) - int(debited),
                available_minor=available if active else 0,
            )
        )
    return EarningsOut(
        payments_mode=settings.payments.mode.value,
        recipient=RecipientOut.model_validate(recipient) if recipient else None,
        currencies=currencies,
    )


@router.post("/me/payout-account", response_model=RecipientOut)
def start_payout_account(principal: CurrentHuman, db: DbDep, provider: ProviderDep) -> RecipientOut:
    user = identity.get_user(db, principal.user_id)
    account = service.start_recipient_onboarding(
        db, service.require_provider(provider), principal, user.email
    )
    return RecipientOut.model_validate(account)


@router.get("/me/payouts", response_model=list[PayoutOut])
def my_payouts(principal: CurrentHuman, db: DbDep) -> list[Payout]:
    return list(
        db.scalars(
            select(Payout)
            .where(Payout.user_id == principal.user_id)
            .order_by(Payout.created_at.desc())
        )
    )


@router.post("/me/payouts", response_model=list[PayoutOut], status_code=201)
def request_payout(
    body: PayoutIn,
    principal: CurrentHuman,
    db: DbDep,
    provider: ProviderDep,
) -> list[Payout]:
    """Pay out everything available in a currency: one transfer per earning.

    Safe to retry: each transfer's idempotency key comes from the earning it pays.
    """
    return service.request_payout(
        db, service.require_provider(provider), principal, currency=body.currency.upper()
    )


# --- sandbox provider controls ------------------------------------------------
# These stand in for the provider's own pages. They exist only when the
# sandbox provider is configured and they emit signed webhooks that go
# through the normal verification path.


def _sandbox(provider: PaymentProvider | None) -> SandboxProvider:
    if not isinstance(provider, SandboxProvider):
        raise NotFound("the sandbox provider is not enabled")
    return provider


def _deliver(
    db: Session, provider: SandboxProvider, body: bytes, headers: Mapping[str, str]
) -> None:
    service.process_webhook(db, provider, headers, body)


@router.get("/sandbox/checkouts/{provider_payment_id}", response_model=SandboxCheckoutOut)
def sandbox_checkout(
    provider_payment_id: str, principal: CurrentHuman, db: DbDep, provider: ProviderDep
) -> SandboxCheckoutOut:
    sandbox = _sandbox(provider)
    payment = db.scalar(
        select(Payment).where(
            Payment.provider == sandbox.name, Payment.provider_payment_id == provider_payment_id
        )
    )
    if payment is None or payment.payer_user_id != principal.user_id:
        raise NotFound("checkout not found")
    return SandboxCheckoutOut(
        provider_payment_id=payment.provider_payment_id,
        purpose=payment.purpose,
        reference_id=payment.reference_id,
        amount_minor=payment.amount_minor,
        currency=payment.currency,
        status=payment.status,
        return_path=service.return_path_for(db, payment),
    )


@router.post("/sandbox/checkouts/{provider_payment_id}/complete", status_code=204)
def sandbox_complete_checkout(
    provider_payment_id: str,
    body: SandboxOutcomeIn,
    principal: CurrentHuman,
    db: DbDep,
    provider: ProviderDep,
) -> None:
    sandbox = _sandbox(provider)
    payment = db.scalar(
        select(Payment).where(
            Payment.provider == sandbox.name, Payment.provider_payment_id == provider_payment_id
        )
    )
    if payment is None or payment.payer_user_id != principal.user_id:
        raise NotFound("checkout not found")
    event = EventType.PAYMENT_SUCCEEDED if body.outcome == "succeeded" else EventType.PAYMENT_FAILED
    _deliver(
        db,
        sandbox,
        *sandbox.build_event(
            event,
            payment.provider_payment_id,
            amount_minor=payment.amount_minor,
            currency=payment.currency,
        ),
    )


@router.post("/sandbox/refunds/{payment_id}/complete", status_code=204)
def sandbox_complete_refund(
    payment_id: uuid.UUID,
    body: SandboxOutcomeIn,
    principal: CurrentHuman,
    db: DbDep,
    provider: ProviderDep,
) -> None:
    sandbox = _sandbox(provider)
    payment = db.get(Payment, payment_id)
    if payment is None or payment.payer_user_id != principal.user_id:
        raise NotFound("payment not found")
    if payment.status is not PaymentStatus.REFUND_PENDING or payment.provider_refund_id is None:
        raise DomainError("no refund is pending for this payment", code="no_pending_refund")
    event = EventType.REFUND_SUCCEEDED if body.outcome == "succeeded" else EventType.REFUND_FAILED
    _deliver(db, sandbox, *sandbox.build_event(event, payment.provider_refund_id))


@router.post("/sandbox/payouts/{payout_id}/complete", status_code=204)
def sandbox_complete_payout(
    payout_id: uuid.UUID,
    body: SandboxOutcomeIn,
    principal: CurrentHuman,
    db: DbDep,
    provider: ProviderDep,
) -> None:
    sandbox = _sandbox(provider)
    payout = db.get(Payout, payout_id)
    if payout is None or payout.user_id != principal.user_id:
        raise NotFound("payout not found")
    event = EventType.PAYOUT_PAID if body.outcome == "succeeded" else EventType.PAYOUT_FAILED
    _deliver(
        db,
        sandbox,
        *sandbox.build_event(
            event,
            payout.provider_payout_id,
            amount_minor=payout.amount_minor,
            currency=payout.currency,
            reason=None if body.outcome == "succeeded" else "sandbox failure",
        ),
    )


@router.post("/sandbox/payout-account/complete", status_code=204)
def sandbox_complete_onboarding(
    body: SandboxOutcomeIn, principal: CurrentHuman, db: DbDep, provider: ProviderDep
) -> None:
    sandbox = _sandbox(provider)
    account = service.recipient_account(db, sandbox.name, principal.user_id)
    if account is None:
        raise Forbidden("start payout account setup first")
    event = (
        EventType.RECIPIENT_ACTIVE if body.outcome == "succeeded" else EventType.RECIPIENT_REJECTED
    )
    _deliver(db, sandbox, *sandbox.build_event(event, account.provider_account_id))
