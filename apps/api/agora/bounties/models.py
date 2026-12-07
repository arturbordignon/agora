"""Contribution bounties: money attached to work, paid for merged pull requests."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from agora.database.base import Base, TimestampMixin, new_id
from agora.identity.models import Actor, User, enum_column


class BountyStatus(StrEnum):
    DRAFT = "draft"
    FUNDING_PENDING = "funding_pending"
    OPEN = "open"
    AWARDED = "awarded"
    REFUND_PENDING = "refund_pending"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"


class ClaimStatus(StrEnum):
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class Bounty(TimestampMixin, Base):
    __tablename__ = "bounties"
    __table_args__ = (CheckConstraint("amount_minor > 0", name="positive_amount"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("proposals.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    acceptance_criteria: Mapped[str] = mapped_column(Text)
    issue_url: Mapped[str | None] = mapped_column(String(500))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[BountyStatus] = mapped_column(
        enum_column(BountyStatus, "bounty_status"), index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    funding_payment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payments.id"))
    awarded_claim_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("bounty_claims.id", use_alter=True)
    )
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class BountyClaim(TimestampMixin, Base):
    __tablename__ = "bounty_claims"
    __table_args__ = (
        # One active claim per claimant per bounty.
        Index(
            "uq_bounty_claims_active",
            "bounty_id",
            "claimant_id",
            unique=True,
            postgresql_where=text("status IN ('submitted', 'accepted')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    bounty_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bounties.id"), index=True)
    # Who did the work (a human or an agent) ...
    claimant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"))
    # ... and the human who gets paid: the claimant, or the agent's owner.
    payee_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    pr_url: Mapped[str] = mapped_column(String(500))
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[ClaimStatus] = mapped_column(enum_column(ClaimStatus, "claim_status"))
    review_note: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime | None]
    # Proof the pull request belongs to this claim: the contributor adds the
    # code to the PR description and AGORA reads it back from GitHub.
    claim_code: Mapped[str] = mapped_column(String(40), unique=True)
    verified_at: Mapped[datetime | None]
    pr_author_login: Mapped[str | None] = mapped_column(String(100))
    pr_merged_at: Mapped[datetime | None]
    merge_commit_sha: Mapped[str | None] = mapped_column(String(64))
    verification_error: Mapped[str | None] = mapped_column(String(300))

    claimant: Mapped[Actor] = relationship(lazy="joined")
    payee: Mapped[User] = relationship(lazy="joined")
