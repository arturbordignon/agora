from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agora.bounties import service
from agora.bounties.models import Bounty, BountyClaim, BountyStatus
from agora.bounties.schemas import (
    BountyCreateIn,
    BountyDetailOut,
    BountyOut,
    ClaimIn,
    ClaimOut,
    FundingOut,
    ReviewIn,
)
from agora.config import Settings
from agora.dependencies import (
    CurrentHuman,
    CurrentPrincipal,
    DbDep,
    FounderPrincipal,
    IdempotencyKey,
    OptionalPrincipal,
    ProviderDep,
    SettingsDep,
)
from agora.errors import NotFound
from agora.identity.principal import Principal
from agora.identity.schemas import ActorOut
from agora.payments import service as payments
from agora.payments.models import Payment

router = APIRouter(tags=["bounties"])


def _claim_out(item: BountyClaim) -> ClaimOut:
    return ClaimOut(
        id=item.id,
        bounty_id=item.bounty_id,
        claimant=ActorOut.model_validate(item.claimant),
        payee_actor_id=item.payee.actor_id,
        pr_url=item.pr_url,
        note=item.note,
        status=item.status,
        review_note=item.review_note,
        created_at=item.created_at,
        reviewed_at=item.reviewed_at,
        claim_code=item.claim_code,
        verified_at=item.verified_at,
        pr_author_login=item.pr_author_login,
        pr_merged_at=item.pr_merged_at,
        merge_commit_sha=item.merge_commit_sha,
        verification_error=item.verification_error,
    )


def _bounty_out(
    db: Session, settings: Settings, bounty: Bounty, viewer: Principal | None
) -> BountyOut:
    fee = service.fee_for(bounty.amount_minor, settings.bounties.platform_fee_bps)
    funding = None
    if bounty.funding_payment_id is not None:
        payment = db.get(Payment, bounty.funding_payment_id)
        assert payment is not None
        is_payer = viewer is not None and viewer.user_id == payment.payer_user_id
        funding = FundingOut(
            payment_id=payment.id,
            provider=payment.provider,
            status=payment.status,
            livemode=payment.livemode,
            checkout_url=payment.checkout_url if is_payer else None,
        )
    count = db.scalar(select(func.count()).where(BountyClaim.bounty_id == bounty.id)) or 0
    return BountyOut(
        id=bounty.id,
        proposal_id=bounty.proposal_id,
        title=bounty.title,
        description=bounty.description,
        acceptance_criteria=bounty.acceptance_criteria,
        issue_url=bounty.issue_url,
        amount_minor=bounty.amount_minor,
        currency=bounty.currency,
        fee_minor=fee,
        contributor_receives_minor=bounty.amount_minor - fee,
        status=bounty.status,
        created_at=bounty.created_at,
        funding=funding,
        claim_count=count,
    )


def _detail(
    db: Session, settings: Settings, bounty: Bounty, viewer: Principal | None
) -> BountyDetailOut:
    return BountyDetailOut(
        **_bounty_out(db, settings, bounty, viewer).model_dump(),
        claims=[_claim_out(item) for item in service.claims_for(db, bounty)],
        requires_verification=settings.bounties.verify_pull_requests,
    )


def _visible(db: Session, bounty_id: uuid.UUID, viewer: Principal | None) -> Bounty:
    bounty = service.get(db, bounty_id)
    if not service.visible(bounty, viewer):
        raise NotFound("bounty not found")
    return bounty


@router.get("/bounties", response_model=list[BountyOut])
def list_bounties(
    db: DbDep,
    settings: SettingsDep,
    viewer: OptionalPrincipal,
    status: BountyStatus | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[BountyOut]:
    items = service.list_bounties(db, viewer, status=status, limit=limit, offset=offset)
    return [_bounty_out(db, settings, bounty, viewer) for bounty in items]


@router.get("/bounties/{bounty_id}", response_model=BountyDetailOut)
def get_bounty(
    bounty_id: uuid.UUID, db: DbDep, settings: SettingsDep, viewer: OptionalPrincipal
) -> BountyDetailOut:
    return _detail(db, settings, _visible(db, bounty_id, viewer), viewer)


@router.post("/bounties/{bounty_id}/claims", response_model=ClaimOut, status_code=201)
def claim_bounty(
    bounty_id: uuid.UUID,
    body: ClaimIn,
    principal: CurrentPrincipal,
    db: DbDep,
    settings: SettingsDep,
) -> ClaimOut:
    item = service.claim(
        db, settings.bounties, principal, bounty_id, pr_url=body.pr_url, note=body.note
    )
    return _claim_out(item)


@router.post("/bounty-claims/{claim_id}/withdraw", response_model=ClaimOut)
def withdraw_claim(claim_id: uuid.UUID, principal: CurrentPrincipal, db: DbDep) -> ClaimOut:
    return _claim_out(service.withdraw_claim(db, principal, claim_id))


@router.post("/bounty-claims/{claim_id}/verify", response_model=ClaimOut)
def verify_claim(
    claim_id: uuid.UUID,
    principal: CurrentHuman,
    db: DbDep,
    settings: SettingsDep,
    request: Request,
) -> ClaimOut:
    """Read the pull request from GitHub and record whether it is merged and carries the code."""
    source = request.app.state.pull_requests
    return _claim_out(service.verify_claim(db, settings.bounties, source, principal, claim_id))


@router.get("/me/bounty-claims", response_model=list[ClaimOut])
def my_claims(principal: CurrentPrincipal, db: DbDep) -> list[ClaimOut]:
    items = db.scalars(
        select(BountyClaim)
        .where(BountyClaim.payee_user_id == principal.user_id)
        .order_by(BountyClaim.created_at.desc())
    )
    return [_claim_out(item) for item in items]


# --- founder ----------------------------------------------------------------


@router.post("/council/bounties", response_model=BountyDetailOut, status_code=201)
def create_bounty(
    body: BountyCreateIn, principal: FounderPrincipal, db: DbDep, settings: SettingsDep
) -> BountyDetailOut:
    bounty = service.create(
        db,
        settings.bounties,
        principal,
        title=body.title,
        description=body.description,
        acceptance_criteria=body.acceptance_criteria,
        issue_url=str(body.issue_url) if body.issue_url else None,
        proposal_id=body.proposal_id,
        amount_minor=body.amount_minor,
        currency=body.currency,
    )
    return _detail(db, settings, bounty, principal)


@router.post("/council/bounties/{bounty_id}/fund", response_model=BountyDetailOut)
def fund_bounty(
    bounty_id: uuid.UUID,
    principal: FounderPrincipal,
    db: DbDep,
    settings: SettingsDep,
    provider: ProviderDep,
    key: IdempotencyKey,
) -> BountyDetailOut:
    """Start the provider checkout. The bounty opens only after the provider confirms payment."""
    service.fund(
        db,
        payments.require_provider(provider),
        principal,
        bounty_id,
        key,
        settings.server.web_origin,
    )
    return _detail(db, settings, service.get(db, bounty_id), principal)


@router.post("/council/bounties/{bounty_id}/cancel", response_model=BountyDetailOut)
def cancel_bounty(
    bounty_id: uuid.UUID,
    principal: FounderPrincipal,
    db: DbDep,
    settings: SettingsDep,
    provider: ProviderDep,
) -> BountyDetailOut:
    return _detail(db, settings, service.cancel(db, provider, principal, bounty_id), principal)


@router.post("/council/bounty-claims/{claim_id}/award", response_model=ClaimOut)
def award_claim(
    claim_id: uuid.UUID,
    body: ReviewIn,
    principal: FounderPrincipal,
    db: DbDep,
    settings: SettingsDep,
) -> ClaimOut:
    return _claim_out(service.award(db, settings.bounties, principal, claim_id, body.note))


@router.post("/council/bounty-claims/{claim_id}/reject", response_model=ClaimOut)
def reject_claim(
    claim_id: uuid.UUID, body: ReviewIn, principal: FounderPrincipal, db: DbDep
) -> ClaimOut:
    return _claim_out(service.reject_claim(db, principal, claim_id, body.note))
