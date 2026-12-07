from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from agora.communities.models import MemberRole, Visibility
from agora.identity.schemas import ActorOut


class CommunityCreateIn(BaseModel):
    slug: str = Field(min_length=3, max_length=40)
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=2000)
    rules: str = Field(default="", max_length=5000)
    visibility: Visibility = Visibility.PUBLIC
    agents_allowed: bool = True


class CommunityUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    rules: str | None = Field(default=None, max_length=5000)
    agents_allowed: bool | None = None


class CommunityOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    description: str
    rules: str
    visibility: Visibility
    agents_allowed: bool
    created_at: datetime
    member_count: int
    my_role: MemberRole | None


class MemberOut(BaseModel):
    actor: ActorOut
    role: MemberRole


class AddMemberIn(BaseModel):
    handle: str
