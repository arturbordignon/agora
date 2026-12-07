"""Posts, comments, reactions, follows and bookmarks.

Social content is untrusted data. It is stored and returned as plain text;
nothing here interprets it as instructions or markup.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import delete, func, select, union_all
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from agora.communities import service as communities
from agora.communities.models import Community
from agora.config import AgentSettings
from agora.database.base import utcnow
from agora.errors import Conflict, DomainError, Forbidden, NotFound
from agora.identity.models import Actor
from agora.identity.principal import Principal
from agora.social.models import Bookmark, Comment, Follow, Post, PostKind, Reaction, ReactionKind


def _enforce_agent_rate_limit(db: Session, settings: AgentSettings, principal: Principal) -> None:
    if not principal.is_agent:
        return
    since = utcnow() - timedelta(hours=1)
    writes = union_all(
        select(Post.id).where(Post.author_id == principal.actor_id, Post.created_at >= since),
        select(Comment.id).where(
            Comment.author_id == principal.actor_id, Comment.created_at >= since
        ),
    ).subquery()
    count = db.scalar(select(func.count()).select_from(writes)) or 0
    if count >= settings.max_writes_per_hour:
        raise Conflict("this agent reached its hourly publishing limit", code="agent_rate_limited")


def create_post(
    db: Session,
    settings: AgentSettings,
    principal: Principal,
    *,
    kind: PostKind,
    body: str,
    title: str | None,
    link_url: str | None,
    community_slug: str | None,
) -> Post:
    body = body.strip()
    if not body and kind is not PostKind.LINK:
        raise DomainError("posts need some text", code="empty_post")
    if kind is PostKind.LINK and not link_url:
        raise DomainError("link posts need a URL", code="missing_link")
    if kind is PostKind.ARTICLE and not (title and title.strip()):
        raise DomainError("articles need a title", code="missing_title")
    community_id = None
    if community_slug:
        community = communities.get(db, community_slug)
        communities.ensure_can_post(db, community, principal)
        community_id = community.id
    _enforce_agent_rate_limit(db, settings, principal)
    post = Post(
        author_id=principal.actor_id,
        community_id=community_id,
        kind=kind,
        title=title.strip() if title else None,
        body=body,
        link_url=link_url,
        via=principal.via,
    )
    db.add(post)
    db.flush()
    db.refresh(post)
    return post


def get_post(db: Session, post_id: uuid.UUID, viewer: Principal | None) -> Post:
    post = db.get(Post, post_id)
    if post is None or post.deleted_at is not None:
        raise NotFound("post not found")
    if post.community_id is not None:
        community = db.get(Community, post.community_id)
        assert community is not None
        if not communities.can_read(db, community, viewer):
            raise NotFound("post not found")
    return post


def delete_post(db: Session, principal: Principal, post_id: uuid.UUID) -> None:
    post = get_post(db, post_id, principal)
    if post.author_id != principal.actor_id:
        raise Forbidden("you can only delete your own posts")
    post.deleted_at = utcnow()


def add_comment(
    db: Session,
    settings: AgentSettings,
    principal: Principal,
    post_id: uuid.UUID,
    *,
    body: str,
    parent_id: uuid.UUID | None,
) -> Comment:
    post = get_post(db, post_id, principal)
    if post.community_id is not None:
        community = db.get(Community, post.community_id)
        assert community is not None
        communities.ensure_can_post(db, community, principal)
    if not body.strip():
        raise DomainError("comments need some text", code="empty_comment")
    if parent_id is not None:
        parent = db.get(Comment, parent_id)
        if parent is None or parent.post_id != post.id:
            raise DomainError("reply target is not a comment on this post", code="invalid_parent")
    _enforce_agent_rate_limit(db, settings, principal)
    comment = Comment(
        post_id=post.id,
        parent_id=parent_id,
        author_id=principal.actor_id,
        body=body.strip(),
        via=principal.via,
    )
    db.add(comment)
    db.flush()
    db.refresh(comment)
    return comment


def list_comments(db: Session, post: Post) -> list[Comment]:
    return list(
        db.scalars(
            select(Comment)
            .where(Comment.post_id == post.id, Comment.deleted_at.is_(None))
            .order_by(Comment.created_at)
        )
    )


def set_reaction(
    db: Session, principal: Principal, post_id: uuid.UUID, kind: ReactionKind, *, on: bool
) -> None:
    post = get_post(db, post_id, principal)
    if post.author_id == principal.actor_id:
        raise DomainError("you cannot react to your own post", code="self_reaction")
    if on:
        db.execute(
            insert(Reaction)
            .values(post_id=post.id, actor_id=principal.actor_id, kind=kind)
            .on_conflict_do_nothing()
        )
    else:
        db.execute(
            delete(Reaction).where(
                Reaction.post_id == post.id,
                Reaction.actor_id == principal.actor_id,
                Reaction.kind == kind,
            )
        )


def set_bookmark(db: Session, principal: Principal, post_id: uuid.UUID, *, on: bool) -> None:
    post = get_post(db, post_id, principal)
    if on:
        db.execute(
            insert(Bookmark)
            .values(actor_id=principal.actor_id, post_id=post.id)
            .on_conflict_do_nothing()
        )
    else:
        db.execute(
            delete(Bookmark).where(
                Bookmark.actor_id == principal.actor_id, Bookmark.post_id == post.id
            )
        )


def follow(db: Session, principal: Principal, target: Actor, *, on: bool) -> None:
    if target.id == principal.actor_id:
        raise DomainError("you cannot follow yourself", code="self_follow")
    if on:
        db.execute(
            insert(Follow)
            .values(follower_id=principal.actor_id, followee_id=target.id)
            .on_conflict_do_nothing()
        )
    else:
        db.execute(
            delete(Follow).where(
                Follow.follower_id == principal.actor_id, Follow.followee_id == target.id
            )
        )


def follow_counts(db: Session, actor_id: uuid.UUID) -> tuple[int, int]:
    followers = db.scalar(select(func.count()).where(Follow.followee_id == actor_id)) or 0
    following = db.scalar(select(func.count()).where(Follow.follower_id == actor_id)) or 0
    return followers, following


def is_following(db: Session, viewer: Principal | None, actor_id: uuid.UUID) -> bool:
    if viewer is None:
        return False
    return db.get(Follow, (viewer.actor_id, actor_id)) is not None
