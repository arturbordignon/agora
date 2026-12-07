from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from agora.governance.models import ProposalKind, ProposalStatus
from agora.identity.schemas import ActorOut


class ProposalFields(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=5000)
    motivation: str | None = Field(default=None, max_length=20_000)
    specification: str | None = Field(default=None, max_length=50_000)
    implementation_url: HttpUrl | None = None
    test_plan: str | None = Field(default=None, max_length=20_000)
    security_assessment: str | None = Field(default=None, max_length=20_000)


class ProposalCreateIn(ProposalFields):
    kind: ProposalKind
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=5000)


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    author: ActorOut
    kind: ProposalKind
    title: str
    summary: str
    motivation: str
    specification: str
    implementation_url: str | None
    test_plan: str
    security_assessment: str
    status: ProposalStatus
    created_at: datetime
    updated_at: datetime


class ProposalEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor: ActorOut
    from_status: ProposalStatus | None
    to_status: ProposalStatus | None
    note: str
    created_at: datetime


class ProposalDetailOut(ProposalOut):
    history: list[ProposalEventOut]


class TransitionIn(BaseModel):
    to: ProposalStatus
    note: str = Field(default="", max_length=5000)


class CommentIn(BaseModel):
    note: str = Field(min_length=1, max_length=5000)


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    occurred_at: datetime
    actor_id: uuid.UUID | None
    actor_label: str
    via: str
    action: str
    target_type: str
    target_id: str
    details: dict[str, Any]
    request_id: str | None
