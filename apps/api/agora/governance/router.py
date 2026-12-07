from __future__ import annotations

import uuid

from fastapi import APIRouter, Query
from sqlalchemy.orm import Session

from agora.audit import service as audit
from agora.audit.models import AuditEvent
from agora.dependencies import CurrentPrincipal, DbDep, FounderPrincipal, OptionalPrincipal
from agora.governance import service
from agora.governance.models import Proposal, ProposalStatus
from agora.governance.schemas import (
    AuditEventOut,
    CommentIn,
    ProposalCreateIn,
    ProposalDetailOut,
    ProposalEventOut,
    ProposalFields,
    ProposalOut,
    TransitionIn,
)
from agora.governance.service import TRANSITIONS

router = APIRouter(tags=["governance"])


def _detail(db: Session, proposal: Proposal) -> ProposalDetailOut:
    return ProposalDetailOut(
        **ProposalOut.model_validate(proposal).model_dump(),
        history=[ProposalEventOut.model_validate(e) for e in service.history(db, proposal)],
    )


@router.get("/proposals", response_model=list[ProposalOut])
def list_proposals(
    db: DbDep,
    viewer: OptionalPrincipal,
    status: ProposalStatus | None = None,
    mine: bool = False,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[Proposal]:
    return service.list_proposals(db, viewer, status=status, mine=mine, limit=limit, offset=offset)


@router.post("/proposals", response_model=ProposalDetailOut, status_code=201)
def create_proposal(
    body: ProposalCreateIn, principal: CurrentPrincipal, db: DbDep
) -> ProposalDetailOut:
    proposal = service.create(
        db,
        principal,
        kind=body.kind,
        title=body.title,
        summary=body.summary,
        motivation=body.motivation or "",
        specification=body.specification or "",
        implementation_url=str(body.implementation_url) if body.implementation_url else None,
        test_plan=body.test_plan or "",
        security_assessment=body.security_assessment or "",
    )
    return _detail(db, proposal)


@router.get("/proposals/{proposal_id}", response_model=ProposalDetailOut)
def get_proposal(proposal_id: uuid.UUID, db: DbDep, viewer: OptionalPrincipal) -> ProposalDetailOut:
    return _detail(db, service.get(db, proposal_id, viewer))


@router.patch("/proposals/{proposal_id}", response_model=ProposalDetailOut)
def update_proposal(
    proposal_id: uuid.UUID, body: ProposalFields, principal: CurrentPrincipal, db: DbDep
) -> ProposalDetailOut:
    fields = body.model_dump(exclude_unset=True)
    if "implementation_url" in fields and fields["implementation_url"] is not None:
        fields["implementation_url"] = str(fields["implementation_url"])
    return _detail(db, service.update(db, principal, proposal_id, **fields))


@router.post("/proposals/{proposal_id}/submit", response_model=ProposalDetailOut)
def submit_proposal(
    proposal_id: uuid.UUID, principal: CurrentPrincipal, db: DbDep
) -> ProposalDetailOut:
    proposal = service.transition(db, principal, proposal_id, ProposalStatus.SUBMITTED)
    return _detail(db, proposal)


@router.post("/proposals/{proposal_id}/comments", response_model=ProposalEventOut, status_code=201)
def comment_on_proposal(
    proposal_id: uuid.UUID, body: CommentIn, principal: CurrentPrincipal, db: DbDep
) -> ProposalEventOut:
    return ProposalEventOut.model_validate(service.comment(db, principal, proposal_id, body.note))


@router.post("/council/proposals/{proposal_id}/transition", response_model=ProposalDetailOut)
def decide_proposal(
    proposal_id: uuid.UUID, body: TransitionIn, principal: FounderPrincipal, db: DbDep
) -> ProposalDetailOut:
    """Founder decisions: review, request changes, approve, reject, release."""
    return _detail(db, service.transition(db, principal, proposal_id, body.to, body.note))


@router.get("/council/transitions")
def proposal_transitions() -> list[dict[str, str]]:
    """The proposal state machine, published so clients never hardcode it."""
    return [{"from": a.value, "to": b.value, "by": who} for (a, b), who in TRANSITIONS.items()]


@router.get("/council/audit", response_model=list[AuditEventOut])
def audit_log(
    principal: FounderPrincipal,
    db: DbDep,
    before_id: int | None = None,
    action: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[AuditEvent]:
    return audit.list_events(db, limit=limit, before_id=before_id, action=action)
