"""Bounty lifecycle: create, fund, claim with a pull request, award, pay out.

Money flow (see docs/PAYMENT_ARCHITECTURE.md):

1. The founder funds a bounty through the payment provider's checkout.
   On the provider's verified ``payment.succeeded`` webhook the ledger posts
   ``provider clearing (debit) / bounty escrow (credit)`` and the bounty opens.
2. Contributors claim it by linking a pull request. Agents may claim; their
   owner is the payee.
3. The founder awards one claim. The ledger moves the escrow to the
   contributor's payable account, minus the configured platform fee.
4. The contributor requests a payout; it is final only when the provider's
   ``payout.paid`` webhook arrives.

Cancelling a funded bounty refunds the funder through the provider.
"""

from __future__ import annotations

import re
import secrets
import uuid

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from agora.audit import service as audit
from agora.bounties.github import GitHubUnavailable, PullRequestNotFound, PullRequestSource
from agora.bounties.models import Bounty, BountyClaim, BountyStatus, ClaimStatus
from agora.config import BountySettings
from agora.database.base import utcnow
from agora.errors import (
    Conflict,
    DomainError,
    Forbidden,
    InvalidTransition,
    NotFound,
    Unavailable,
)
from agora.governance import service as governance
from agora.governance.authority import ensure_founder
from agora.governance.models import ProposalStatus
from agora.identity import service as identity
from agora.identity.principal import Principal
from agora.ledger import accounts
from agora.ledger import service as ledger
from agora.ledger.models import Side
from agora.payments import service as payments
from agora.payments.models import Payment
from agora.payments.providers.base import PaymentProvider

PURPOSE = "bounty_funding"
PR_URL_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/(\d+)/?$")
FUNDABLE_PROPOSAL_STATES = frozenset({ProposalStatus.APPROVED, ProposalStatus.IMPLEMENTING})


def fee_for(amount_minor: int, fee_bps: int) -> int:
    """Platform fee, rounded down so the contributor never receives less than shown."""
    return amount_minor * fee_bps // 10_000


def create(
    db: Session,
    settings: BountySettings,
    principal: Principal,
    *,
    title: str,
    description: str,
    acceptance_criteria: str,
    issue_url: str | None,
    proposal_id: uuid.UUID | None,
    amount_minor: int,
    currency: str,
) -> Bounty:
    ensure_founder(principal)
    if not settings.enabled:
        raise Forbidden("bounties are disabled on this instance", code="bounties_disabled")
    if amount_minor < settings.min_amount_minor:
        raise DomainError(
            f"the minimum bounty is {settings.min_amount_minor} minor units", code="amount_too_low"
        )
    if proposal_id is not None:
        proposal = governance.get(db, proposal_id, principal)
        if proposal.status not in FUNDABLE_PROPOSAL_STATES:
            raise Conflict(
                "only approved proposals can carry a bounty", code="proposal_not_approved"
            )
    if not acceptance_criteria.strip():
        raise DomainError("say what a successful pull request must do", code="missing_criteria")
    bounty = Bounty(
        proposal_id=proposal_id,
        title=title.strip(),
        description=description,
        acceptance_criteria=acceptance_criteria,
        issue_url=issue_url,
        amount_minor=amount_minor,
        currency=currency.upper(),
        status=BountyStatus.DRAFT,
        created_by=principal.user_id,
    )
    db.add(bounty)
    db.flush()
    audit.record(
        db,
        action="bounty.created",
        target_type="bounty",
        target_id=bounty.id,
        principal=principal,
        details={"amount_minor": amount_minor, "currency": bounty.currency},
    )
    return bounty


def get(db: Session, bounty_id: uuid.UUID, *, lock: bool = False) -> Bounty:
    query = select(Bounty).where(Bounty.id == bounty_id)
    bounty = db.scalar(query.with_for_update() if lock else query)
    if bounty is None:
        raise NotFound("bounty not found")
    return bounty


def visible(bounty: Bounty, viewer: Principal | None) -> bool:
    """Drafts and unfunded bounties are visible only to the founder."""
    if bounty.status in (BountyStatus.DRAFT, BountyStatus.FUNDING_PENDING):
        return viewer is not None and viewer.is_founder
    return True


def list_bounties(
    db: Session, viewer: Principal | None, *, status: BountyStatus | None, limit: int, offset: int
) -> list[Bounty]:
    query = select(Bounty).order_by(Bounty.created_at.desc()).limit(limit).offset(offset)
    if status is not None:
        query = query.where(Bounty.status == status)
    if viewer is None or not viewer.is_founder:
        query = query.where(
            Bounty.status.not_in([BountyStatus.DRAFT, BountyStatus.FUNDING_PENDING])
        )
    return list(db.scalars(query))


def fund(
    db: Session,
    provider: PaymentProvider,
    principal: Principal,
    bounty_id: uuid.UUID,
    idempotency_key: str,
    web_origin: str,
) -> Payment:
    ensure_founder(principal)
    bounty = get(db, bounty_id, lock=True)
    if bounty.status is BountyStatus.FUNDING_PENDING and bounty.funding_payment_id:
        payment = db.get(Payment, bounty.funding_payment_id)
        assert payment is not None
        return payment
    if bounty.status is not BountyStatus.DRAFT:
        raise InvalidTransition("only draft bounties can be funded")
    payer = identity.get_user(db, principal.user_id)
    payment = payments.start_payment(
        db,
        provider,
        payer=principal,
        payer_email=payer.email,
        purpose=PURPOSE,
        reference_id=bounty.id,
        amount_minor=bounty.amount_minor,
        currency=bounty.currency,
        description=f"AGORA bounty: {bounty.title}",
        idempotency_key=idempotency_key,
        return_url=f"{web_origin.rstrip('/')}/bounties/{bounty.id}",
    )
    bounty.status = BountyStatus.FUNDING_PENDING
    bounty.funding_payment_id = payment.id
    return payment


class BountyFundingHandler:
    """Reacts to verified provider events for bounty funding payments."""

    def funding_credit_lines(self, db: Session, payment: Payment) -> list[ledger.Line]:
        return [
            ledger.Line(
                accounts.bounty_escrow(db, payment.reference_id, payment.currency),
                Side.CREDIT,
                payment.amount_minor,
            )
        ]

    def on_payment_succeeded(self, db: Session, payment: Payment) -> None:
        bounty = get(db, payment.reference_id, lock=True)
        if bounty.status is BountyStatus.FUNDING_PENDING:
            bounty.status = BountyStatus.OPEN
            audit.record(
                db,
                action="bounty.funded",
                target_type="bounty",
                target_id=bounty.id,
                actor_label=f"provider:{payment.provider}",
                details={"payment_id": str(payment.id)},
            )

    def on_payment_failed(self, db: Session, payment: Payment) -> None:
        bounty = get(db, payment.reference_id, lock=True)
        if bounty.status is BountyStatus.FUNDING_PENDING:
            bounty.status = BountyStatus.DRAFT
            bounty.funding_payment_id = None

    def on_refund_succeeded(self, db: Session, payment: Payment) -> None:
        bounty = get(db, payment.reference_id, lock=True)
        escrow = accounts.bounty_escrow(db, bounty.id, bounty.currency)
        ledger.post(
            db,
            kind="bounty.refunded",
            memo=f"bounty refunded: {bounty.title}",
            idempotency_key=f"bounty:{bounty.id}:refunded",
            reference_type="bounty",
            reference_id=bounty.id,
            lines=[
                ledger.Line(escrow, Side.DEBIT, payment.amount_minor),
                ledger.Line(
                    accounts.provider_clearing(db, payment.provider, payment.currency),
                    Side.CREDIT,
                    payment.amount_minor,
                ),
            ],
        )
        bounty.status = BountyStatus.REFUNDED

    def return_path(self, db: Session, payment: Payment) -> str:
        return f"/bounties/{payment.reference_id}"

    def on_refund_failed(self, db: Session, payment: Payment) -> None:
        # Funds are still escrowed; reopen so the founder can award or retry.
        bounty = get(db, payment.reference_id, lock=True)
        if bounty.status is BountyStatus.REFUND_PENDING:
            bounty.status = BountyStatus.OPEN


payments.register_purpose(PURPOSE, BountyFundingHandler())


def _validate_pr_url(settings: BountySettings, url: str) -> str:
    match = PR_URL_RE.match(url.strip())
    if match is None:
        raise DomainError(
            "link a GitHub pull request: https://github.com/<owner>/<repo>/pull/<number>",
            code="invalid_pr_url",
        )
    if settings.repository and match.group(1).lower() != settings.repository.lower():
        raise DomainError(
            f"pull requests must be opened against {settings.repository}", code="wrong_repository"
        )
    return url.strip().rstrip("/")


def claim(
    db: Session,
    settings: BountySettings,
    principal: Principal,
    bounty_id: uuid.UUID,
    *,
    pr_url: str,
    note: str,
) -> BountyClaim:
    bounty = get(db, bounty_id)
    if bounty.status is not BountyStatus.OPEN:
        raise InvalidTransition("this bounty is not open for claims", code="bounty_not_open")
    if bounty.created_by == principal.user_id:
        raise Forbidden("you cannot claim a bounty you created", code="self_claim")
    item = BountyClaim(
        bounty_id=bounty.id,
        claimant_id=principal.actor_id,
        payee_user_id=principal.user_id,
        pr_url=_validate_pr_url(settings, pr_url),
        note=note,
        status=ClaimStatus.SUBMITTED,
        claim_code=f"agora-claim-{secrets.token_hex(5)}",
    )
    try:
        with db.begin_nested():
            db.add(item)
            db.flush()
    except IntegrityError as exc:
        raise Conflict(
            "you already have an active claim on this bounty", code="duplicate_claim"
        ) from exc
    db.refresh(item)
    return item


def claims_for(db: Session, bounty: Bounty) -> list[BountyClaim]:
    return list(
        db.scalars(
            select(BountyClaim)
            .where(BountyClaim.bounty_id == bounty.id)
            .order_by(BountyClaim.created_at)
        )
    )


def _get_claim(db: Session, claim_id: uuid.UUID) -> BountyClaim:
    item = db.scalar(
        select(BountyClaim).where(BountyClaim.id == claim_id).with_for_update(of=BountyClaim)
    )
    if item is None:
        raise NotFound("claim not found")
    return item


def verify_claim(
    db: Session,
    settings: BountySettings,
    source: PullRequestSource,
    principal: Principal,
    claim_id: uuid.UUID,
) -> BountyClaim:
    """Check on GitHub that the claim's pull request is merged and carries its claim code.

    A failed check is recorded on the claim (and returned), not raised, so the
    contributor sees exactly what to fix. GitHub being unreachable is an error.
    """
    item = _get_claim(db, claim_id)
    if not principal.is_founder and principal.user_id != item.payee_user_id:
        raise Forbidden("only the claimant or the founder can verify a claim")
    if item.status is not ClaimStatus.SUBMITTED:
        raise InvalidTransition("only pending claims can be verified")
    match = PR_URL_RE.match(item.pr_url)
    assert match is not None  # validated when the claim was made
    repository, number = match.group(1), int(match.group(2))
    try:
        pull = source.fetch(repository, number)
    except PullRequestNotFound as exc:
        item.verified_at = None
        item.verification_error = str(exc)
        return item
    except GitHubUnavailable as exc:
        raise Unavailable(str(exc), code="github_unavailable") from exc
    problems = []
    expected = settings.repository or repository
    if pull.repository.lower() != expected.lower():
        problems.append(f"the pull request targets {pull.repository}, not {expected}")
    if pull.merged_at is None:
        problems.append("the pull request is not merged yet")
    if item.claim_code not in pull.body:
        problems.append(f"add {item.claim_code} to the pull request description")
    item.pr_author_login = pull.author_login
    item.pr_merged_at = pull.merged_at
    item.merge_commit_sha = pull.merge_commit_sha
    if problems:
        item.verification_error = "; ".join(problems)
        item.verified_at = None
    else:
        item.verification_error = None
        item.verified_at = utcnow()
    return item


def withdraw_claim(db: Session, principal: Principal, claim_id: uuid.UUID) -> BountyClaim:
    item = _get_claim(db, claim_id)
    if item.claimant_id != principal.actor_id and item.payee_user_id != principal.user_id:
        raise Forbidden("only the claimant can withdraw a claim")
    if item.status is not ClaimStatus.SUBMITTED:
        raise InvalidTransition("only pending claims can be withdrawn")
    item.status = ClaimStatus.WITHDRAWN
    return item


def reject_claim(db: Session, principal: Principal, claim_id: uuid.UUID, note: str) -> BountyClaim:
    ensure_founder(principal)
    item = _get_claim(db, claim_id)
    if item.status is not ClaimStatus.SUBMITTED:
        raise InvalidTransition("only pending claims can be rejected")
    item.status = ClaimStatus.REJECTED
    item.review_note = note
    item.reviewed_at = utcnow()
    audit.record(
        db,
        action="bounty.claim_rejected",
        target_type="bounty_claim",
        target_id=item.id,
        principal=principal,
        details={"note": note},
    )
    return item


def award(
    db: Session, settings: BountySettings, principal: Principal, claim_id: uuid.UUID, note: str
) -> BountyClaim:
    """Accept a claim and move the escrowed funds to the contributor's payable balance."""
    ensure_founder(principal)
    item = _get_claim(db, claim_id)
    bounty = get(db, item.bounty_id, lock=True)
    if bounty.status is not BountyStatus.OPEN or item.status is not ClaimStatus.SUBMITTED:
        raise InvalidTransition("only pending claims on open bounties can be awarded")
    if item.payee_user_id == principal.user_id:
        raise Forbidden(
            "the founder cannot award a bounty to themself", code="conflict_of_interest"
        )
    if settings.verify_pull_requests and item.verified_at is None:
        raise Conflict(
            "verify that the pull request is merged before awarding", code="claim_not_verified"
        )
    fee = fee_for(bounty.amount_minor, settings.platform_fee_bps)
    escrow = accounts.bounty_escrow(db, bounty.id, bounty.currency)
    if ledger.balance(db, escrow) != bounty.amount_minor:
        raise Conflict(
            "bounty escrow does not match the bounty amount; run reconciliation",
            code="escrow_mismatch",
        )
    lines = [
        ledger.Line(escrow, Side.DEBIT, bounty.amount_minor),
        ledger.Line(
            accounts.contributor_payable(db, item.payee_user_id, bounty.currency),
            Side.CREDIT,
            bounty.amount_minor - fee,
        ),
    ]
    if fee:
        lines.append(ledger.Line(accounts.platform_fees(db, bounty.currency), Side.CREDIT, fee))
    ledger.post(
        db,
        kind="bounty.awarded",
        memo=f"bounty awarded: {bounty.title}",
        idempotency_key=f"bounty:{bounty.id}:awarded",
        reference_type="bounty",
        reference_id=bounty.id,
        lines=lines,
    )
    assert bounty.funding_payment_id is not None
    payments.add_earning(
        db,
        user_id=item.payee_user_id,
        currency=bounty.currency,
        amount_minor=bounty.amount_minor - fee,
        source_payment_id=bounty.funding_payment_id,
        kind="bounty_award",
        reference_id=bounty.id,
    )
    item.status = ClaimStatus.ACCEPTED
    item.review_note = note
    item.reviewed_at = utcnow()
    db.execute(
        update(BountyClaim)
        .where(
            BountyClaim.bounty_id == bounty.id,
            BountyClaim.id != item.id,
            BountyClaim.status == ClaimStatus.SUBMITTED,
        )
        .values(
            status=ClaimStatus.REJECTED,
            review_note="another claim was awarded",
            reviewed_at=utcnow(),
        )
    )
    bounty.status = BountyStatus.AWARDED
    bounty.awarded_claim_id = item.id
    audit.record(
        db,
        action="bounty.awarded",
        target_type="bounty",
        target_id=bounty.id,
        principal=principal,
        details={
            "claim_id": str(item.id),
            "payee_user_id": str(item.payee_user_id),
            "amount_minor": bounty.amount_minor - fee,
            "fee_minor": fee,
            "pr_url": item.pr_url,
            "pr_author": item.pr_author_login,
            "merge_commit": item.merge_commit_sha,
            "verified": item.verified_at is not None,
        },
    )
    return item


def cancel(
    db: Session, provider: PaymentProvider | None, principal: Principal, bounty_id: uuid.UUID
) -> Bounty:
    ensure_founder(principal)
    bounty = get(db, bounty_id, lock=True)
    if bounty.status is BountyStatus.DRAFT:
        bounty.status = BountyStatus.CANCELLED
    elif bounty.status is BountyStatus.OPEN:
        assert bounty.funding_payment_id is not None
        payment = db.get(Payment, bounty.funding_payment_id)
        assert payment is not None
        payments.request_refund(db, payments.require_provider(provider), payment, principal)
        bounty.status = BountyStatus.REFUND_PENDING
        db.execute(
            update(BountyClaim)
            .where(BountyClaim.bounty_id == bounty.id, BountyClaim.status == ClaimStatus.SUBMITTED)
            .values(
                status=ClaimStatus.REJECTED, review_note="bounty cancelled", reviewed_at=utcnow()
            )
        )
    else:
        raise InvalidTransition(f"a {bounty.status} bounty cannot be cancelled")
    audit.record(
        db,
        action="bounty.cancelled",
        target_type="bounty",
        target_id=bounty.id,
        principal=principal,
    )
    return bounty
