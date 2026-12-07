"""The single check for founder authority, used by routes and services alike."""

from __future__ import annotations

from agora.database.base import utcnow
from agora.errors import Forbidden, StepUpRequired
from agora.identity.principal import Principal


def ensure_founder(principal: Principal) -> None:
    """Founder role (from the database) plus a fresh password + TOTP step-up.

    Services call this even when the route already did, so no code path can
    reach a founder-only operation by forgetting a dependency.
    """
    if not principal.is_founder:
        raise Forbidden("only the platform founder can do this", code="founder_only")
    if not principal.has_fresh_step_up(utcnow()):
        raise StepUpRequired("confirm your password and two-factor code to continue")
