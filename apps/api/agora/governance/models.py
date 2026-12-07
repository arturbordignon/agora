"""Council proposals and their review history."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from agora.database.base import Base, TimestampMixin, new_id
from agora.identity.models import Actor, enum_column


class ProposalKind(StrEnum):
    FEATURE = "feature"
    PLUGIN = "plugin"
    INTEGRATION = "integration"
    SPECIFICATION = "specification"
    CORE = "core"
    PROTOCOL = "protocol"


class ProposalStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    IMPLEMENTING = "implementing"
    READY_FOR_RELEASE = "ready_for_release"
    RELEASED = "released"


class Proposal(TimestampMixin, Base):
    __tablename__ = "proposals"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"), index=True)
    kind: Mapped[ProposalKind] = mapped_column(enum_column(ProposalKind, "proposal_kind"))
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    motivation: Mapped[str] = mapped_column(Text, default="")
    specification: Mapped[str] = mapped_column(Text, default="")
    implementation_url: Mapped[str | None] = mapped_column(String(500))
    test_plan: Mapped[str] = mapped_column(Text, default="")
    security_assessment: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[ProposalStatus] = mapped_column(
        enum_column(ProposalStatus, "proposal_status"), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    author: Mapped[Actor] = relationship(lazy="joined")


class ProposalEvent(TimestampMixin, Base):
    """One entry in a proposal's review history: a status change or a comment."""

    __tablename__ = "proposal_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id"), index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"))
    from_status: Mapped[ProposalStatus | None] = mapped_column(
        enum_column(ProposalStatus, "proposal_status")
    )
    to_status: Mapped[ProposalStatus | None] = mapped_column(
        enum_column(ProposalStatus, "proposal_status")
    )
    note: Mapped[str] = mapped_column(Text, default="")

    actor: Mapped[Actor] = relationship(lazy="joined")
