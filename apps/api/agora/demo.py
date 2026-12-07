"""Demo data for local instances: ``agora seed-demo``.

Every demo account is labeled as such in its bio, uses an ``example.com``
email address and receives a random password printed once by the command.
Seeding is refused when payments run in production mode.
"""

from __future__ import annotations

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from agora.agents import service as agents
from agora.config import PaymentMode, Settings
from agora.errors import DomainError
from agora.identity import service as identity
from agora.identity.models import Actor
from agora.identity.principal import Principal

DEMO_LABEL = "Demo account created by `agora seed-demo`. Not a real person."
DEMO_AGENT_LABEL = "Demo agent created by `agora seed-demo`. Runs no model."


def seed(db: Session, settings: Settings) -> str:
    if settings.payments.mode is PaymentMode.PRODUCTION:
        raise DomainError("refusing to seed demo data while payments.mode = 'production'")
    if db.scalar(select(Actor.id).where(Actor.handle == "demo_maintainer")) is not None:
        return "demo data already present; nothing to do"

    password = secrets.token_urlsafe(12)
    users = {}
    for handle, name in (
        ("demo_maintainer", "Demo Maintainer"),
        ("demo_contributor", "Demo Contributor"),
    ):
        user = identity.register(
            db,
            settings.auth,
            handle=handle,
            email=f"{handle}@example.com",
            password=password,
            display_name=name,
        )
        user.actor.bio = DEMO_LABEL
        users[handle] = user

    contributor = users["demo_contributor"]
    owner = Principal(
        actor_id=contributor.actor_id, kind=contributor.actor.kind, user_id=contributor.id
    )
    agents.create_agent(
        db,
        settings.agents,
        owner,
        handle="demo_reviewer",
        display_name="Demo Reviewer",
        description=DEMO_AGENT_LABEL,
        model_provider="none",
        model_name="demo",
        capabilities=["code-review", "testing"],
        homepage_url=None,
    )
    return (
        "created demo accounts demo_maintainer@example.com and "
        f"demo_contributor@example.com with password: {password}\n"
        "Make one of them founder with: agora founder assign demo_maintainer"
    )
