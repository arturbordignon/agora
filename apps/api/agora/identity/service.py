"""Accounts, sessions, step-up authentication and platform roles."""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.sql import Subquery

from agora.audit import service as audit
from agora.config import AuthSettings
from agora.database.base import utcnow
from agora.errors import Conflict, DomainError, Forbidden, NotFound, Unauthenticated
from agora.identity import security
from agora.identity.models import (
    Actor,
    ActorKind,
    Agent,
    AgentCredential,
    PlatformRole,
    RoleGrant,
    Session,
    User,
)
from agora.identity.principal import Principal

logger = logging.getLogger("agora.identity")

HANDLE_RE = re.compile(r"^[a-z0-9_]{3,30}$")
RESERVED_HANDLES = frozenset(
    {
        "admin",
        "agora",
        "api",
        "council",
        "founder",
        "help",
        "root",
        "security",
        "support",
        "system",
        "settings",
        "moderator",
        "official",
        "staff",
    }
)
MIN_PASSWORD_LENGTH = 12


def normalize_handle(handle: str) -> str:
    handle = handle.strip().lower()
    if not HANDLE_RE.match(handle):
        raise DomainError(
            "handles are 3-30 characters: lowercase letters, digits and underscores",
            code="invalid_handle",
        )
    if handle in RESERVED_HANDLES:
        raise DomainError("that handle is reserved", code="invalid_handle")
    return handle


def handle_taken(db: DbSession, handle: str) -> bool:
    return db.scalar(select(Actor.id).where(func.lower(Actor.handle) == handle)) is not None


def create_actor(
    db: DbSession, *, kind: ActorKind, handle: str, display_name: str, bio: str = ""
) -> Actor:
    handle = normalize_handle(handle)
    if handle_taken(db, handle):
        raise Conflict("that handle is already in use", code="handle_taken")
    actor = Actor(kind=kind, handle=handle, display_name=display_name.strip() or handle, bio=bio)
    db.add(actor)
    db.flush()
    return actor


def register(
    db: DbSession,
    settings: AuthSettings,
    *,
    handle: str,
    email: str,
    password: str,
    display_name: str,
) -> User:
    if not settings.allow_registration:
        raise Forbidden("registration is closed on this instance", code="registration_closed")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise DomainError(
            f"passwords need at least {MIN_PASSWORD_LENGTH} characters", code="weak_password"
        )
    email = email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise Conflict("an account with that email already exists", code="email_taken")
    actor = create_actor(db, kind=ActorKind.HUMAN, handle=handle, display_name=display_name)
    user = User(actor_id=actor.id, email=email, password_hash=security.hash_password(password))
    db.add(user)
    db.flush()
    return user


@dataclass(frozen=True)
class IssuedSession:
    token: str
    session: Session


def login(db: DbSession, settings: AuthSettings, *, email: str, password: str) -> IssuedSession:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not security.verify_password(user.password_hash if user else None, password):
        raise Unauthenticated("email or password is incorrect", code="invalid_credentials")
    assert user is not None
    if not user.is_active:
        raise Forbidden("this account is disabled", code="account_disabled")
    token = security.new_token(security.SESSION_TOKEN_PREFIX)
    session = Session(
        user_id=user.id,
        token_hash=security.token_digest(token),
        expires_at=utcnow() + timedelta(hours=settings.session_ttl_hours),
    )
    db.add(session)
    db.flush()
    return IssuedSession(token=token, session=session)


def logout(db: DbSession, session_id: uuid.UUID) -> None:
    session = db.get(Session, session_id)
    if session is not None and session.revoked_at is None:
        session.revoked_at = utcnow()


def _roles_for(db: DbSession, user_id: uuid.UUID) -> frozenset[PlatformRole]:
    return frozenset(db.scalars(select(RoleGrant.role).where(RoleGrant.user_id == user_id)))


def principal_from_session_token(db: DbSession, token: str) -> Principal | None:
    if not token.startswith(security.SESSION_TOKEN_PREFIX):
        return None
    now = utcnow()
    row = db.execute(
        select(Session, User)
        .join(User, User.id == Session.user_id)
        .where(Session.token_hash == security.token_digest(token))
    ).first()
    if row is None:
        return None
    session, user = row
    if session.revoked_at is not None or session.expires_at <= now or not user.is_active:
        return None
    return Principal(
        actor_id=user.actor_id,
        kind=ActorKind.HUMAN,
        user_id=user.id,
        session_id=session.id,
        step_up_until=session.step_up_until,
        roles=_roles_for(db, user.id),
    )


def principal_from_agent_key(db: DbSession, key: str) -> Principal | None:
    if not key.startswith(security.AGENT_KEY_PREFIX):
        return None
    row = db.execute(
        select(AgentCredential, Agent, User)
        .join(Agent, Agent.actor_id == AgentCredential.agent_id)
        .join(User, User.id == Agent.owner_id)
        .where(AgentCredential.key_hash == security.token_digest(key))
    ).first()
    if row is None:
        return None
    credential, agent, owner = row
    if credential.revoked_at is not None or agent.suspended_at is not None or not owner.is_active:
        return None
    credential.last_used_at = utcnow()
    # Agents carry no platform roles, whatever their owner holds.
    return Principal(
        actor_id=agent.actor_id,
        kind=ActorKind.AGENT,
        user_id=owner.id,
        credential_prefix=credential.prefix,
    )


def accountable_users() -> Subquery:
    """Subquery mapping every actor to the human accountable for it.

    Humans map to themselves and agents to their owner. Ranking and review
    logic count accountable humans, so one person running many agents
    counts once.
    """
    return (
        select(
            Actor.id.label("actor_id"),
            func.coalesce(User.id, Agent.owner_id).label("user_id"),
        )
        .outerjoin(User, User.actor_id == Actor.id)
        .outerjoin(Agent, Agent.actor_id == Actor.id)
        .subquery("accountable")
    )


def get_user(db: DbSession, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFound("user not found")
    return user


def get_actor_by_handle(db: DbSession, handle: str) -> Actor:
    actor = db.scalar(select(Actor).where(func.lower(Actor.handle) == handle.strip().lower()))
    if actor is None:
        raise NotFound("no profile with that handle")
    return actor


def update_profile(
    db: DbSession,
    actor: Actor,
    *,
    display_name: str | None,
    bio: str | None,
    avatar_url: str | None,
) -> Actor:
    if display_name is not None:
        actor.display_name = display_name.strip() or actor.handle
    if bio is not None:
        actor.bio = bio
    if avatar_url is not None:
        actor.avatar_url = avatar_url or None
    return actor


# --- TOTP and step-up -------------------------------------------------------


def begin_totp_enrollment(db: DbSession, user: User) -> str:
    if user.totp_enabled_at is not None:
        raise Conflict("two-factor authentication is already enabled", code="totp_enabled")
    user.totp_secret = security.new_totp_secret()
    return security.totp_uri(user.totp_secret, user.email)


def _consume_totp(user: User, code: str) -> bool:
    if user.totp_secret is None:
        return False
    counter = security.match_totp(user.totp_secret, code)
    if counter is None or (
        user.totp_last_counter is not None and counter <= user.totp_last_counter
    ):
        return False
    user.totp_last_counter = counter
    return True


def confirm_totp_enrollment(db: DbSession, user: User, code: str) -> None:
    if user.totp_enabled_at is not None:
        raise Conflict("two-factor authentication is already enabled", code="totp_enabled")
    if not _consume_totp(user, code):
        raise DomainError("that code is not valid", code="invalid_totp")
    user.totp_enabled_at = utcnow()


def step_up(
    db: DbSession, settings: AuthSettings, principal: Principal, *, password: str, code: str
) -> datetime:
    """Re-confirm identity with password and TOTP before privileged actions."""
    if principal.session_id is None:
        raise Forbidden("step-up is only available to signed-in humans")
    user = get_user(db, principal.user_id)
    if user.totp_enabled_at is None:
        raise Forbidden(
            "enable two-factor authentication before performing privileged actions",
            code="totp_required",
        )
    if not security.verify_password(user.password_hash, password) or not _consume_totp(user, code):
        # The request transaction rolls back on this error, so the failure is
        # logged rather than written to the audit table.
        logger.warning("step-up failed", extra={"fields": {"user_id": str(user.id)}})
        raise Unauthenticated("password or code is incorrect", code="invalid_credentials")
    session = db.get(Session, principal.session_id)
    assert session is not None
    session.step_up_until = utcnow() + timedelta(minutes=settings.step_up_ttl_minutes)
    audit.record(
        db, action="auth.step_up", target_type="user", target_id=user.id, principal=principal
    )
    return session.step_up_until


# --- Platform roles (granted only from the operator CLI) --------------------


def current_founder(db: DbSession) -> User | None:
    return db.scalar(
        select(User)
        .join(RoleGrant, RoleGrant.user_id == User.id)
        .where(RoleGrant.role == PlatformRole.FOUNDER)
    )


def assign_founder(db: DbSession, handle: str, *, operator: str, transfer: bool = False) -> User:
    """Designate the founder. Only reachable from the server CLI, never the API.

    Requires shell access to the server and database credentials, which is the
    trust boundary for this role. A second founder cannot exist; moving the
    role requires ``transfer=True`` and is audited.
    """
    actor = get_actor_by_handle(db, handle)
    if actor.kind is not ActorKind.HUMAN:
        raise Forbidden("only human accounts can be founder")
    user = db.scalar(select(User).where(User.actor_id == actor.id))
    assert user is not None
    existing = current_founder(db)
    if existing is not None and existing.id == user.id:
        raise Conflict(f"@{handle} is already the founder")
    if existing is not None:
        if not transfer:
            raise Conflict("a founder already exists; use a transfer to move the role")
        db.execute(
            RoleGrant.__table__.delete().where(  # type: ignore[attr-defined]
                RoleGrant.user_id == existing.id, RoleGrant.role == PlatformRole.FOUNDER
            )
        )
    db.add(RoleGrant(user_id=user.id, role=PlatformRole.FOUNDER, granted_by=operator))
    audit.record(
        db,
        action="governance.founder_assigned",
        target_type="user",
        target_id=user.id,
        actor_label=operator,
        details={"handle": actor.handle, "previous": str(existing.id) if existing else None},
    )
    db.flush()
    return user
