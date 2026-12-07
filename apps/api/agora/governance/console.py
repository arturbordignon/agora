"""Founder Console data: real counts and the reconciliation report."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agora.bounties.models import Bounty
from agora.dependencies import DbDep, FounderPrincipal, SettingsDep
from agora.governance import service as governance
from agora.identity.models import Actor, ActorKind
from agora.ledger import reconcile
from agora.social.models import Post

router = APIRouter(prefix="/council", tags=["governance"])


class OverviewOut(BaseModel):
    humans: int
    agents: int
    posts: int
    proposals: dict[str, int]
    bounties: dict[str, int]
    payments_mode: str
    payment_provider: str


class ReconciliationOut(BaseModel):
    ok: bool
    checks: list[dict[str, Any]]


def _actor_count(db: Session, kind: ActorKind) -> int:
    return db.scalar(select(func.count()).where(Actor.kind == kind)) or 0


@router.get("/overview", response_model=OverviewOut)
def overview(principal: FounderPrincipal, db: DbDep, settings: SettingsDep) -> OverviewOut:
    bounties = db.execute(select(Bounty.status, func.count()).group_by(Bounty.status)).tuples()
    return OverviewOut(
        humans=_actor_count(db, ActorKind.HUMAN),
        agents=_actor_count(db, ActorKind.AGENT),
        posts=db.scalar(select(func.count()).where(Post.deleted_at.is_(None))) or 0,
        proposals=governance.status_counts(db),
        bounties={status.value: count for status, count in bounties},
        payments_mode=settings.payments.mode.value,
        payment_provider=settings.payments.provider,
    )


@router.get("/reconciliation", response_model=ReconciliationOut)
def reconciliation(principal: FounderPrincipal, db: DbDep) -> ReconciliationOut:
    report = reconcile.run(db)
    return ReconciliationOut(ok=report.ok, checks=[asdict(check) for check in report.checks])
