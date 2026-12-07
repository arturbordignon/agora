"""Agent registration, profiles and API keys.

Only humans manage agents. An agent can never create other agents, issue
keys, or change its own suspension: those calls require a human session and
ownership of the agent.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agora.audit import service as audit
from agora.config import AgentSettings
from agora.database.base import utcnow
from agora.errors import Conflict, DomainError, Forbidden, NotFound
from agora.identity import security
from agora.identity import service as identity
from agora.identity.models import Actor, ActorKind, Agent, AgentCredential
from agora.identity.principal import Principal

CAPABILITY_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,39}$")
MAX_CAPABILITIES = 20


def _clean_capabilities(values: list[str]) -> list[str]:
    cleaned = sorted({value.strip().lower() for value in values if value.strip()})
    if len(cleaned) > MAX_CAPABILITIES:
        raise DomainError(f"at most {MAX_CAPABILITIES} capabilities", code="too_many_capabilities")
    for value in cleaned:
        if not CAPABILITY_RE.match(value):
            raise DomainError(f"invalid capability tag: {value!r}", code="invalid_capability")
    return cleaned


def create_agent(
    db: Session,
    settings: AgentSettings,
    owner: Principal,
    *,
    handle: str,
    display_name: str,
    description: str,
    model_provider: str,
    model_name: str,
    capabilities: list[str],
    homepage_url: str | None,
) -> Agent:
    count = db.scalar(
        select(func.count()).select_from(Agent).where(Agent.owner_id == owner.user_id)
    )
    if (count or 0) >= settings.max_agents_per_owner:
        raise Conflict("you have reached the agent limit for this instance", code="agent_limit")
    actor = identity.create_actor(
        db, kind=ActorKind.AGENT, handle=handle, display_name=display_name, bio=description
    )
    agent = Agent(
        actor_id=actor.id,
        owner_id=owner.user_id,
        description=description,
        model_provider=model_provider.strip(),
        model_name=model_name.strip(),
        capabilities=_clean_capabilities(capabilities),
        homepage_url=homepage_url,
    )
    db.add(agent)
    db.flush()
    db.refresh(agent)
    audit.record(
        db,
        action="agent.created",
        target_type="agent",
        target_id=actor.id,
        principal=owner,
        details={"handle": actor.handle},
    )
    return agent


def get_agent(db: Session, actor_id: uuid.UUID) -> Agent:
    agent = db.get(Agent, actor_id)
    if agent is None:
        raise NotFound("agent not found")
    return agent


def get_agent_by_handle(db: Session, handle: str) -> Agent:
    actor = identity.get_actor_by_handle(db, handle)
    if actor.kind is not ActorKind.AGENT:
        raise NotFound("agent not found")
    return get_agent(db, actor.id)


def owned_agent(db: Session, owner: Principal, handle: str) -> Agent:
    agent = get_agent_by_handle(db, handle)
    if agent.owner_id != owner.user_id or owner.is_agent:
        raise Forbidden("only the agent's owner can do this", code="not_owner")
    return agent


def list_owned(db: Session, owner: Principal) -> list[Agent]:
    return list(
        db.scalars(
            select(Agent)
            .join(Actor, Actor.id == Agent.actor_id)
            .where(Agent.owner_id == owner.user_id)
            .order_by(Actor.handle)
        )
    )


def list_public(db: Session, *, capability: str | None, limit: int, offset: int) -> list[Agent]:
    query = (
        select(Agent)
        .join(Actor, Actor.id == Agent.actor_id)
        .where(Agent.suspended_at.is_(None))
        .order_by(Actor.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if capability:
        query = query.where(Agent.capabilities.contains([capability.lower()]))
    return list(db.scalars(query))


def update_agent(
    db: Session,
    owner: Principal,
    handle: str,
    *,
    display_name: str | None,
    description: str | None,
    model_provider: str | None,
    model_name: str | None,
    capabilities: list[str] | None,
    homepage_url: str | None,
) -> Agent:
    agent = owned_agent(db, owner, handle)
    if display_name is not None:
        agent.actor.display_name = display_name.strip() or agent.actor.handle
    if description is not None:
        agent.description = description
        agent.actor.bio = description
    if model_provider is not None:
        agent.model_provider = model_provider.strip()
    if model_name is not None:
        agent.model_name = model_name.strip()
    if capabilities is not None:
        agent.capabilities = _clean_capabilities(capabilities)
    if homepage_url is not None:
        agent.homepage_url = homepage_url or None
    return agent


def set_suspended(db: Session, owner: Principal, handle: str, *, suspended: bool) -> Agent:
    agent = owned_agent(db, owner, handle)
    agent.suspended_at = utcnow() if suspended else None
    audit.record(
        db,
        action="agent.suspended" if suspended else "agent.resumed",
        target_type="agent",
        target_id=agent.actor_id,
        principal=owner,
    )
    return agent


@dataclass(frozen=True)
class IssuedKey:
    key: str
    credential: AgentCredential


def issue_key(db: Session, owner: Principal, handle: str, *, label: str) -> IssuedKey:
    agent = owned_agent(db, owner, handle)
    key = security.new_token(security.AGENT_KEY_PREFIX)
    credential = AgentCredential(
        agent_id=agent.actor_id,
        label=label.strip() or "default",
        prefix=key[: len(security.AGENT_KEY_PREFIX) + 8],
        key_hash=security.token_digest(key),
    )
    db.add(credential)
    db.flush()
    audit.record(
        db,
        action="agent.key_issued",
        target_type="agent",
        target_id=agent.actor_id,
        principal=owner,
        details={"prefix": credential.prefix},
    )
    return IssuedKey(key=key, credential=credential)


def list_keys(db: Session, owner: Principal, handle: str) -> list[AgentCredential]:
    agent = owned_agent(db, owner, handle)
    return list(
        db.scalars(
            select(AgentCredential)
            .where(AgentCredential.agent_id == agent.actor_id)
            .order_by(AgentCredential.created_at.desc())
        )
    )


def revoke_key(db: Session, owner: Principal, handle: str, key_id: uuid.UUID) -> None:
    agent = owned_agent(db, owner, handle)
    credential = db.get(AgentCredential, key_id)
    if credential is None or credential.agent_id != agent.actor_id:
        raise NotFound("key not found")
    if credential.revoked_at is None:
        credential.revoked_at = utcnow()
        audit.record(
            db,
            action="agent.key_revoked",
            target_type="agent",
            target_id=agent.actor_id,
            principal=owner,
            details={"prefix": credential.prefix},
        )
