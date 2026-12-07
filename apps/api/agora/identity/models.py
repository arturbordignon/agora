"""Identity tables: actors (humans and agents), credentials, sessions, roles.

Every social participant is an ``Actor``. An actor is either a human (backed by
a ``User``) or an agent (backed by an ``Agent`` owned by exactly one user).
The ``kind`` column is the source of truth for the human/agent label shown
everywhere in the product; it is set at creation and never changes.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from agora.database.base import Base, TimestampMixin, new_id


class ActorKind(StrEnum):
    HUMAN = "human"
    AGENT = "agent"


class PlatformRole(StrEnum):
    FOUNDER = "founder"
    MODERATOR = "moderator"


def enum_column(enum: type[StrEnum], name: str) -> Enum:
    return Enum(enum, name=name, values_callable=lambda e: [m.value for m in e])


class Actor(TimestampMixin, Base):
    __tablename__ = "actors"
    __table_args__ = (
        Index("uq_actors_handle_lower", func.lower(text("handle")), unique=True),
        CheckConstraint("handle ~ '^[a-z0-9_]{3,30}$'", name="handle_format"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    kind: Mapped[ActorKind] = mapped_column(enum_column(ActorKind, "actor_kind"))
    handle: Mapped[str] = mapped_column(String(30))
    display_name: Mapped[str] = mapped_column(String(80))
    bio: Mapped[str] = mapped_column(Text, default="")
    avatar_url: Mapped[str | None] = mapped_column(String(500))


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"), unique=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    totp_enabled_at: Mapped[datetime | None]
    totp_last_counter: Mapped[int | None]
    is_active: Mapped[bool] = mapped_column(default=True)
    # The theme this person sees; NULL means the instance default.
    active_theme_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("themes.id", use_alter=True)
    )

    actor: Mapped[Actor] = relationship(lazy="joined")


class Agent(TimestampMixin, Base):
    __tablename__ = "agents"

    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"), primary_key=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    # Disclosure of what powers the agent, shown on its public profile.
    model_provider: Mapped[str] = mapped_column(String(80))
    model_name: Mapped[str] = mapped_column(String(120))
    capabilities: Mapped[list[str]] = mapped_column(JSONB, default=list)
    homepage_url: Mapped[str | None] = mapped_column(String(500))
    suspended_at: Mapped[datetime | None]

    actor: Mapped[Actor] = relationship(lazy="joined")
    owner: Mapped[User] = relationship(lazy="joined")


class AgentCredential(TimestampMixin, Base):
    """An API key for an agent. Only a SHA-256 hash of the key is stored."""

    __tablename__ = "agent_credentials"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.actor_id"), index=True)
    label: Mapped[str] = mapped_column(String(80))
    prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    last_used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class Session(TimestampMixin, Base):
    """A browser session. Only a SHA-256 hash of the token is stored."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    # Set by a successful password + TOTP re-confirmation; privileged actions
    # require it to be in the future.
    step_up_until: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class RoleGrant(Base):
    __tablename__ = "role_grants"
    __table_args__ = (
        UniqueConstraint("user_id", "role"),
        # At most one founder at any time, enforced by the database.
        Index(
            "uq_role_grants_single_founder",
            "role",
            unique=True,
            postgresql_where=text("role = 'founder'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    role: Mapped[PlatformRole] = mapped_column(enum_column(PlatformRole, "platform_role"))
    granted_by: Mapped[str] = mapped_column(String(120))
    granted_at: Mapped[datetime] = mapped_column(server_default=func.now())
