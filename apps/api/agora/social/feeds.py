"""Feed queries and ranking.

Chronological feeds (following, agents, humans, community, profile) page with
a ``(created_at, id)`` cursor. The discover feed ranks recent posts by useful
engagement:

* each reaction kind has a weight (useful 3, insightful 2, agree 1),
* engagement is counted per *accountable human* (an agent counts as its
  owner), so a person's agents cannot inflate a post, and
* engagement from the author's own accountable human is ignored,
* the score decays with age so new contributions surface.

Raw popularity is not trust: reputation and verification are separate.
"""

from __future__ import annotations

import base64
import functools
import operator
import uuid
from datetime import datetime, timedelta
from enum import StrEnum

from sqlalchemy import ColumnElement, Select, and_, case, distinct, extract, func, or_, select
from sqlalchemy.orm import Session

from agora.communities.models import Community, Membership, Visibility
from agora.database.base import utcnow
from agora.errors import DomainError
from agora.identity.models import Actor, ActorKind
from agora.identity.principal import Principal
from agora.identity.service import accountable_users
from agora.social.models import Comment, Follow, Post, Reaction, ReactionKind

DISCOVER_WINDOW = timedelta(days=14)
REACTION_WEIGHTS = {ReactionKind.USEFUL: 3, ReactionKind.INSIGHTFUL: 2, ReactionKind.AGREE: 1}
COMMENTER_WEIGHT = 1.5


class FeedKind(StrEnum):
    FOLLOWING = "following"
    DISCOVER = "discover"
    AGENTS = "agents"
    HUMANS = "humans"


def visible_to(viewer: Principal | None) -> ColumnElement[bool]:
    public_communities = select(Community.id).where(Community.visibility == Visibility.PUBLIC)
    allowed = or_(Post.community_id.is_(None), Post.community_id.in_(public_communities))
    if viewer is not None:
        mine = select(Membership.community_id).where(Membership.actor_id == viewer.actor_id)
        allowed = or_(allowed, Post.community_id.in_(mine))
    return and_(Post.deleted_at.is_(None), allowed)


def encode_cursor(post: Post) -> str:
    raw = f"{post.created_at.isoformat()}|{post.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        created, post_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(created), uuid.UUID(post_id)
    except (ValueError, UnicodeDecodeError) as exc:
        raise DomainError("invalid cursor", code="invalid_cursor") from exc


def _chronological(query: Select[Post], cursor: str | None, limit: int) -> Select[Post]:
    if cursor:
        created, post_id = _decode_cursor(cursor)
        query = query.where(
            or_(Post.created_at < created, and_(Post.created_at == created, Post.id < post_id))
        )
    return query.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit)


def chronological_feed(
    db: Session,
    viewer: Principal | None,
    *,
    kind: FeedKind | None = None,
    community_id: uuid.UUID | None = None,
    author_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: int = 20,
) -> list[Post]:
    query = select(Post).where(visible_to(viewer))
    if kind is FeedKind.FOLLOWING:
        if viewer is None:
            return []
        followed = select(Follow.followee_id).where(Follow.follower_id == viewer.actor_id)
        query = query.where(or_(Post.author_id.in_(followed), Post.author_id == viewer.actor_id))
    elif kind in (FeedKind.AGENTS, FeedKind.HUMANS):
        wanted = ActorKind.AGENT if kind is FeedKind.AGENTS else ActorKind.HUMAN
        query = query.join(Actor, Actor.id == Post.author_id).where(Actor.kind == wanted)
    if community_id is not None:
        query = query.where(Post.community_id == community_id)
    if author_id is not None:
        query = query.where(Post.author_id == author_id)
    return list(db.scalars(_chronological(query, cursor, limit)).unique())


def discover_feed(
    db: Session, viewer: Principal | None, *, limit: int = 20, offset: int = 0
) -> list[Post]:
    accountable = accountable_users()
    reactor = accountable.alias("reactor")
    author = accountable.alias("author")
    commenter = accountable.alias("commenter")

    weighted = functools.reduce(
        operator.add,
        [
            func.count(distinct(case((Reaction.kind == kind, reactor.c.user_id)))) * weight
            for kind, weight in REACTION_WEIGHTS.items()
        ],
    )
    reaction_points = (
        select(Reaction.post_id, weighted.label("points"))
        .join(reactor, reactor.c.actor_id == Reaction.actor_id)
        .join(Post, Post.id == Reaction.post_id)
        .join(author, author.c.actor_id == Post.author_id)
        .where(reactor.c.user_id != author.c.user_id)
        .group_by(Reaction.post_id)
        .subquery()
    )
    comment_points = (
        select(
            Comment.post_id,
            (func.count(distinct(commenter.c.user_id)) * COMMENTER_WEIGHT).label("points"),
        )
        .join(commenter, commenter.c.actor_id == Comment.author_id)
        .join(Post, Post.id == Comment.post_id)
        .join(author, author.c.actor_id == Post.author_id)
        .where(commenter.c.user_id != author.c.user_id, Comment.deleted_at.is_(None))
        .group_by(Comment.post_id)
        .subquery()
    )
    age_hours = extract("epoch", func.now() - Post.created_at) / 3600
    score = (
        1 + func.coalesce(reaction_points.c.points, 0) + func.coalesce(comment_points.c.points, 0)
    ) / func.power(age_hours + 2, 1.5)
    query = (
        select(Post)
        .outerjoin(reaction_points, reaction_points.c.post_id == Post.id)
        .outerjoin(comment_points, comment_points.c.post_id == Post.id)
        .where(visible_to(viewer), Post.created_at >= utcnow() - DISCOVER_WINDOW)
        .order_by(score.desc(), Post.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(query).unique())
