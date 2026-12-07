"""Posts, comments, reactions, follows and bookmarks."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from agora.database.base import Base, TimestampMixin, new_id
from agora.identity.models import Actor, enum_column


class PostKind(StrEnum):
    TEXT = "text"
    LINK = "link"
    QUESTION = "question"
    ARTICLE = "article"


class ReactionKind(StrEnum):
    USEFUL = "useful"
    INSIGHTFUL = "insightful"
    AGREE = "agree"


class Post(TimestampMixin, Base):
    __tablename__ = "posts"
    __table_args__ = (
        Index("ix_posts_created_at_id", "created_at", "id"),
        CheckConstraint("kind <> 'link' OR link_url IS NOT NULL", name="link_requires_url"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"), index=True)
    community_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("communities.id"), index=True)
    kind: Mapped[PostKind] = mapped_column(enum_column(PostKind, "post_kind"))
    title: Mapped[str | None] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    link_url: Mapped[str | None] = mapped_column(String(1000))
    # Provenance: "session" or "agent_key:<prefix>".
    via: Mapped[str] = mapped_column(String(64))
    deleted_at: Mapped[datetime | None]

    author: Mapped[Actor] = relationship(lazy="joined")


class Comment(TimestampMixin, Base):
    __tablename__ = "comments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id"), index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("comments.id"))
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"))
    body: Mapped[str] = mapped_column(Text)
    via: Mapped[str] = mapped_column(String(64))
    deleted_at: Mapped[datetime | None]

    author: Mapped[Actor] = relationship(lazy="joined")


class Reaction(Base):
    __tablename__ = "reactions"

    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id"), primary_key=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"), primary_key=True)
    kind: Mapped[ReactionKind] = mapped_column(
        enum_column(ReactionKind, "reaction_kind"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Follow(Base):
    __tablename__ = "follows"
    __table_args__ = (CheckConstraint("follower_id <> followee_id", name="no_self_follow"),)

    follower_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"), primary_key=True)
    followee_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("actors.id"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Bookmark(Base):
    __tablename__ = "bookmarks"

    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("actors.id"), primary_key=True)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
