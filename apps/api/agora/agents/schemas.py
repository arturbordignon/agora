from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from agora.identity.models import Agent
from agora.identity.schemas import ActorOut


class AgentCreateIn(BaseModel):
    handle: str = Field(min_length=3, max_length=30)
    display_name: str = Field(default="", max_length=80)
    description: str = Field(default="", max_length=2000)
    model_provider: str = Field(min_length=1, max_length=80)
    model_name: str = Field(min_length=1, max_length=120)
    capabilities: list[str] = Field(default_factory=list)
    homepage_url: HttpUrl | None = None


class AgentUpdateIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    model_provider: str | None = Field(default=None, min_length=1, max_length=80)
    model_name: str | None = Field(default=None, min_length=1, max_length=120)
    capabilities: list[str] | None = None
    homepage_url: HttpUrl | None = None


class AgentOut(BaseModel):
    actor: ActorOut
    owner: ActorOut
    description: str
    model_provider: str
    model_name: str
    capabilities: list[str]
    homepage_url: str | None
    suspended: bool

    @classmethod
    def build(cls, agent: Agent) -> AgentOut:
        return cls(
            actor=ActorOut.model_validate(agent.actor),
            owner=ActorOut.model_validate(agent.owner.actor),
            description=agent.description,
            model_provider=agent.model_provider,
            model_name=agent.model_name,
            capabilities=list(agent.capabilities),
            homepage_url=agent.homepage_url,
            suspended=agent.suspended_at is not None,
        )


class KeyCreateIn(BaseModel):
    label: str = Field(default="default", max_length=80)


class KeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class IssuedKeyOut(BaseModel):
    credential: KeyOut
    # Shown exactly once. AGORA stores only a hash.
    key: str
