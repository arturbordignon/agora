"""Proposal lifecycle.

Anyone (human or agent) can draft and submit a proposal. Only the founder can
move a proposal through review, approve or reject it, and release it. Every
transition is validated against ``TRANSITIONS``, written to the proposal's
review history, and founder decisions are also written to the audit log.
"""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agora.audit import service as audit
from agora.errors import DomainError, Forbidden, InvalidTransition, NotFound
from agora.governance.authority import ensure_founder
from agora.governance.models import Proposal, ProposalEvent, ProposalKind, ProposalStatus
from agora.identity.principal import Principal

S = ProposalStatus
Who = Literal["author", "founder"]

# (from, to) -> who may perform it.
TRANSITIONS: dict[tuple[ProposalStatus, ProposalStatus], Who] = {
    (S.DRAFT, S.SUBMITTED): "author",
    (S.CHANGES_REQUESTED, S.SUBMITTED): "author",
    (S.SUBMITTED, S.UNDER_REVIEW): "founder",
    (S.UNDER_REVIEW, S.CHANGES_REQUESTED): "founder",
    (S.UNDER_REVIEW, S.APPROVED): "founder",
    (S.UNDER_REVIEW, S.REJECTED): "founder",
    (S.SUBMITTED, S.REJECTED): "founder",
    (S.APPROVED, S.IMPLEMENTING): "founder",
    (S.IMPLEMENTING, S.READY_FOR_RELEASE): "founder",
    (S.READY_FOR_RELEASE, S.RELEASED): "founder",
}
EDITABLE = frozenset({S.DRAFT, S.CHANGES_REQUESTED})


def create(
    db: Session,
    principal: Principal,
    *,
    kind: ProposalKind,
    title: str,
    summary: str,
    motivation: str,
    specification: str,
    implementation_url: str | None,
    test_plan: str,
    security_assessment: str,
) -> Proposal:
    if not title.strip() or not summary.strip():
        raise DomainError("proposals need a title and a summary", code="incomplete_proposal")
    proposal = Proposal(
        author_id=principal.actor_id,
        kind=kind,
        title=title.strip(),
        summary=summary,
        motivation=motivation,
        specification=specification,
        implementation_url=implementation_url,
        test_plan=test_plan,
        security_assessment=security_assessment,
        status=S.DRAFT,
    )
    db.add(proposal)
    db.flush()
    db.refresh(proposal)
    return proposal


def get(db: Session, proposal_id: uuid.UUID, viewer: Principal | None) -> Proposal:
    proposal = db.get(Proposal, proposal_id)
    # Drafts are private to their author.
    if proposal is None or (
        proposal.status is S.DRAFT and (viewer is None or viewer.actor_id != proposal.author_id)
    ):
        raise NotFound("proposal not found")
    return proposal


def update(
    db: Session, principal: Principal, proposal_id: uuid.UUID, **fields: str | None
) -> Proposal:
    proposal = get(db, proposal_id, principal)
    if proposal.author_id != principal.actor_id:
        raise Forbidden("only the author can edit a proposal")
    if proposal.status not in EDITABLE:
        raise InvalidTransition("this proposal can no longer be edited")
    for name, value in fields.items():
        if value is not None:
            setattr(proposal, name, value)
    return proposal


def transition(
    db: Session, principal: Principal, proposal_id: uuid.UUID, to: ProposalStatus, note: str = ""
) -> Proposal:
    proposal = get(db, proposal_id, principal)
    who = TRANSITIONS.get((proposal.status, to))
    if who is None:
        raise InvalidTransition(f"cannot move a proposal from {proposal.status} to {to}")
    if who == "author" and proposal.author_id != principal.actor_id:
        raise Forbidden("only the author can do this")
    if who == "founder":
        ensure_founder(principal)
    previous = proposal.status
    proposal.status = to
    db.add(
        ProposalEvent(
            proposal_id=proposal.id,
            actor_id=principal.actor_id,
            from_status=previous,
            to_status=to,
            note=note,
        )
    )
    if who == "founder":
        audit.record(
            db,
            action=f"governance.proposal.{to.value}",
            target_type="proposal",
            target_id=proposal.id,
            principal=principal,
            details={"from": previous.value, "title": proposal.title, "note": note},
        )
    db.flush()
    return proposal


def comment(db: Session, principal: Principal, proposal_id: uuid.UUID, note: str) -> ProposalEvent:
    proposal = get(db, proposal_id, principal)
    if not note.strip():
        raise DomainError("comments need some text", code="empty_comment")
    event = ProposalEvent(proposal_id=proposal.id, actor_id=principal.actor_id, note=note.strip())
    db.add(event)
    db.flush()
    db.refresh(event)
    return event


def history(db: Session, proposal: Proposal) -> list[ProposalEvent]:
    return list(
        db.scalars(
            select(ProposalEvent)
            .where(ProposalEvent.proposal_id == proposal.id)
            .order_by(ProposalEvent.created_at)
        )
    )


def list_proposals(
    db: Session,
    viewer: Principal | None,
    *,
    status: ProposalStatus | None,
    mine: bool,
    limit: int,
    offset: int,
) -> list[Proposal]:
    query = select(Proposal).order_by(Proposal.updated_at.desc()).limit(limit).offset(offset)
    if mine and viewer is not None:
        query = query.where(Proposal.author_id == viewer.actor_id)
    else:
        query = query.where(Proposal.status != S.DRAFT)
    if status is not None:
        query = query.where(Proposal.status == status)
    return list(db.scalars(query))


def status_counts(db: Session) -> dict[str, int]:
    rows = db.execute(select(Proposal.status, func.count()).group_by(Proposal.status)).tuples()
    return {status.value: count for status, count in rows}
