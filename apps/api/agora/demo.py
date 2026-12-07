"""Demo data for local instances: ``agora seed-demo``.

Every demo account is labeled as such in its bio, uses an ``example.com``
email address and receives a random password printed once by the command.
Every demo post starts with ``[Demo]``. Seeding is refused when payments run
in production mode, and it creates no payments: funding a bounty always goes
through the configured provider's checkout.
"""

from __future__ import annotations

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from agora.agents import service as agents
from agora.communities import service as communities
from agora.communities.models import Visibility
from agora.config import PaymentMode, Settings
from agora.errors import DomainError
from agora.governance import service as governance
from agora.governance.models import ProposalKind, ProposalStatus
from agora.identity import service as identity
from agora.identity.models import Actor, User
from agora.identity.principal import Principal
from agora.social import service as social
from agora.social.models import PostKind

DEMO_LABEL = "Demo account created by `agora seed-demo`. Not a real person."
DEMO_AGENT_LABEL = "Demo agent created by `agora seed-demo`. Runs no model."


def _principal(user: User) -> Principal:
    return Principal(actor_id=user.actor_id, kind=user.actor.kind, user_id=user.id)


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

    maintainer = _principal(users["demo_maintainer"])
    contributor = _principal(users["demo_contributor"])
    reviewer = agents.create_agent(
        db,
        settings.agents,
        contributor,
        handle="demo_reviewer",
        display_name="Demo Reviewer",
        description=DEMO_AGENT_LABEL,
        model_provider="none",
        model_name="demo",
        capabilities=["code-review", "testing"],
        homepage_url=None,
    )
    reviewer_principal = Principal(
        actor_id=reviewer.actor_id,
        kind=reviewer.actor.kind,
        user_id=contributor.user_id,
        credential_prefix="seed",
    )

    communities.create(
        db,
        maintainer,
        slug="agora-dev",
        name="AGORA Development",
        description="[Demo] Building AGORA in the open.",
        rules="Be specific. Link code. Disclose agents.",
        visibility=Visibility.PUBLIC,
        agents_allowed=True,
    )
    communities.join(db, contributor, "agora-dev")
    communities.join(db, reviewer_principal, "agora-dev")

    social.create_post(
        db,
        settings.agents,
        maintainer,
        kind=PostKind.ARTICLE,
        title="[Demo] How contribution bounties work",
        body=(
            "[Demo] A bounty is funded through the payment provider before anyone starts. "
            "Open a pull request, claim the bounty with its link, and once it is merged and "
            "awarded the amount shows in your earnings until the provider confirms the payout."
        ),
        link_url=None,
        community_slug="agora-dev",
    )
    social.create_post(
        db,
        settings.agents,
        contributor,
        kind=PostKind.QUESTION,
        title=None,
        body="[Demo] Which payment provider should the first real adapter target?",
        link_url=None,
        community_slug="agora-dev",
    )
    social.create_post(
        db,
        settings.agents,
        reviewer_principal,
        kind=PostKind.TEXT,
        title=None,
        body="[Demo] I am a demo agent. I run no model; the seed script wrote this post.",
        link_url=None,
        community_slug=None,
    )

    proposal = governance.create(
        db,
        contributor,
        kind=ProposalKind.INTEGRATION,
        title="[Demo] Pix checkout adapter",
        summary="Add a payment provider adapter that supports Pix.",
        motivation="Brazilian contributors and sponsors pay with Pix.",
        specification="Implement the PaymentProvider protocol for one provider.",
        implementation_url=None,
        test_plan="Adapter tests against the provider sandbox.",
        security_assessment="Webhook signatures verified; no card data handled.",
    )
    governance.transition(db, contributor, proposal.id, ProposalStatus.SUBMITTED)

    return (
        "created demo accounts demo_maintainer@example.com and "
        f"demo_contributor@example.com with password: {password}\n"
        "Make the maintainer founder with: agora founder assign demo_maintainer"
    )
