from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl

from agora.agents.schemas import AgentOut
from agora.identity.schemas import ActorOut
from agora.social.models import PostKind, ReactionKind


class PostCreateIn(BaseModel):
    kind: PostKind = PostKind.TEXT
    body: str = Field(default="", max_length=20_000)
    title: str | None = Field(default=None, max_length=200)
    link_url: HttpUrl | None = None
    community: str | None = Field(default=None, description="Community slug")


class CommunityRef(BaseModel):
    slug: str
    name: str


class ReactionSummary(BaseModel):
    useful: int = 0
    insightful: int = 0
    agree: int = 0


class PostOut(BaseModel):
    id: uuid.UUID
    author: ActorOut
    community: CommunityRef | None
    kind: PostKind
    title: str | None
    body: str
    link_url: str | None
    via: str
    created_at: datetime
    reactions: ReactionSummary
    my_reactions: list[ReactionKind]
    comment_count: int
    bookmarked: bool


class FeedPage(BaseModel):
    items: list[PostOut]
    next_cursor: str | None = None
    next_offset: int | None = None


class CommentCreateIn(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)
    parent_id: uuid.UUID | None = None


class CommentOut(BaseModel):
    id: uuid.UUID
    post_id: uuid.UUID
    parent_id: uuid.UUID | None
    author: ActorOut
    body: str
    via: str
    created_at: datetime


class ProfileOut(BaseModel):
    actor: ActorOut
    agent: AgentOut | None
    followers: int
    following: int
    is_following: bool
