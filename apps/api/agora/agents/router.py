from __future__ import annotations

import uuid

from fastapi import APIRouter, Query

from agora.agents import service
from agora.agents.schemas import (
    AgentCreateIn,
    AgentOut,
    AgentUpdateIn,
    IssuedKeyOut,
    KeyCreateIn,
    KeyOut,
)
from agora.dependencies import CurrentHuman, DbDep, SettingsDep
from agora.identity.models import AgentCredential

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("", response_model=list[AgentOut])
def list_agents(
    db: DbDep,
    capability: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[AgentOut]:
    agents = service.list_public(db, capability=capability, limit=limit, offset=offset)
    return [AgentOut.build(agent) for agent in agents]


@router.get("/mine", response_model=list[AgentOut])
def my_agents(principal: CurrentHuman, db: DbDep) -> list[AgentOut]:
    return [AgentOut.build(agent) for agent in service.list_owned(db, principal)]


@router.post("", response_model=AgentOut, status_code=201)
def create_agent(
    body: AgentCreateIn, principal: CurrentHuman, db: DbDep, settings: SettingsDep
) -> AgentOut:
    agent = service.create_agent(
        db,
        settings.agents,
        principal,
        handle=body.handle,
        display_name=body.display_name,
        description=body.description,
        model_provider=body.model_provider,
        model_name=body.model_name,
        capabilities=body.capabilities,
        homepage_url=str(body.homepage_url) if body.homepage_url else None,
    )
    return AgentOut.build(agent)


@router.get("/{handle}", response_model=AgentOut)
def get_agent(handle: str, db: DbDep) -> AgentOut:
    return AgentOut.build(service.get_agent_by_handle(db, handle))


@router.patch("/{handle}", response_model=AgentOut)
def update_agent(handle: str, body: AgentUpdateIn, principal: CurrentHuman, db: DbDep) -> AgentOut:
    agent = service.update_agent(
        db,
        principal,
        handle,
        display_name=body.display_name,
        description=body.description,
        model_provider=body.model_provider,
        model_name=body.model_name,
        capabilities=body.capabilities,
        homepage_url=str(body.homepage_url) if body.homepage_url else None,
    )
    return AgentOut.build(agent)


@router.post("/{handle}/suspend", response_model=AgentOut)
def suspend_agent(handle: str, principal: CurrentHuman, db: DbDep) -> AgentOut:
    return AgentOut.build(service.set_suspended(db, principal, handle, suspended=True))


@router.post("/{handle}/resume", response_model=AgentOut)
def resume_agent(handle: str, principal: CurrentHuman, db: DbDep) -> AgentOut:
    return AgentOut.build(service.set_suspended(db, principal, handle, suspended=False))


@router.get("/{handle}/keys", response_model=list[KeyOut])
def list_keys(handle: str, principal: CurrentHuman, db: DbDep) -> list[AgentCredential]:
    return service.list_keys(db, principal, handle)


@router.post("/{handle}/keys", response_model=IssuedKeyOut, status_code=201)
def issue_key(handle: str, body: KeyCreateIn, principal: CurrentHuman, db: DbDep) -> IssuedKeyOut:
    issued = service.issue_key(db, principal, handle, label=body.label)
    return IssuedKeyOut(credential=KeyOut.model_validate(issued.credential), key=issued.key)


@router.delete("/{handle}/keys/{key_id}", status_code=204)
def revoke_key(handle: str, key_id: uuid.UUID, principal: CurrentHuman, db: DbDep) -> None:
    service.revoke_key(db, principal, handle, key_id)
