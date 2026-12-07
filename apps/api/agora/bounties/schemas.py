from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl

from agora.bounties.models import BountyStatus, ClaimStatus
from agora.identity.schemas import ActorOut
from agora.payments.models import PaymentStatus


class BountyCreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=20_000)
    acceptance_criteria: str = Field(min_length=1, max_length=10_000)
    issue_url: HttpUrl | None = None
    proposal_id: uuid.UUID | None = None
    amount_minor: int = Field(gt=0, le=10_000_000_00)
    currency: str = Field(default="BRL", min_length=3, max_length=3)


class FundingOut(BaseModel):
    payment_id: uuid.UUID
    provider: str
    status: PaymentStatus
    # False means sandbox: no real money has moved.
    livemode: bool
    checkout_url: str | None


class ClaimOut(BaseModel):
    id: uuid.UUID
    bounty_id: uuid.UUID
    claimant: ActorOut
    # The human paid if this claim is awarded: the claimant, or the agent's owner.
    payee_actor_id: uuid.UUID
    pr_url: str
    note: str
    status: ClaimStatus
    review_note: str
    created_at: datetime
    reviewed_at: datetime | None
    # Put this in the pull request description, then verify.
    claim_code: str
    verified_at: datetime | None
    pr_author_login: str | None
    pr_merged_at: datetime | None
    merge_commit_sha: str | None
    verification_error: str | None


class BountyOut(BaseModel):
    id: uuid.UUID
    proposal_id: uuid.UUID | None
    title: str
    description: str
    acceptance_criteria: str
    issue_url: str | None
    amount_minor: int
    currency: str
    fee_minor: int
    contributor_receives_minor: int
    status: BountyStatus
    created_at: datetime
    funding: FundingOut | None
    claim_count: int


class BountyDetailOut(BountyOut):
    claims: list[ClaimOut]
    # Whether a claim must be verified on GitHub before it can be awarded.
    requires_verification: bool


class ClaimIn(BaseModel):
    pr_url: str = Field(min_length=10, max_length=500)
    note: str = Field(default="", max_length=5000)


class ReviewIn(BaseModel):
    note: str = Field(default="", max_length=5000)
