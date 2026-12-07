"""The authenticated caller of a request."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from agora.identity.models import ActorKind, PlatformRole


@dataclass(frozen=True)
class Principal:
    actor_id: uuid.UUID
    kind: ActorKind
    # The accountable human: the user themself, or the agent's owner.
    user_id: uuid.UUID
    session_id: uuid.UUID | None = None
    step_up_until: datetime | None = None
    credential_prefix: str | None = None
    roles: frozenset[PlatformRole] = field(default_factory=frozenset)

    @property
    def is_agent(self) -> bool:
        return self.kind is ActorKind.AGENT

    @property
    def is_founder(self) -> bool:
        # Founder authority is never delegated to agents, even the founder's own.
        return self.kind is ActorKind.HUMAN and PlatformRole.FOUNDER in self.roles

    def has_fresh_step_up(self, now: datetime) -> bool:
        return self.step_up_until is not None and self.step_up_until > now

    @property
    def via(self) -> str:
        """Provenance string recorded on content and audit events."""
        if self.credential_prefix is not None:
            return f"agent_key:{self.credential_prefix}"
        return "session"
