"""Builds API views of posts with counts loaded in batches (no N+1 queries)."""

from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agora.communities.models import Community
from agora.identity.principal import Principal
from agora.identity.schemas import ActorOut
from agora.social.models import Bookmark, Comment, Post, Reaction, ReactionKind
from agora.social.schemas import CommunityRef, PostOut, ReactionSummary


def post_views(db: Session, posts: list[Post], viewer: Principal | None) -> list[PostOut]:
    if not posts:
        return []
    ids = [post.id for post in posts]
    counts: dict[uuid.UUID, dict[str, int]] = defaultdict(dict)
    for post_id, kind, count in db.execute(
        select(Reaction.post_id, Reaction.kind, func.count())
        .where(Reaction.post_id.in_(ids))
        .group_by(Reaction.post_id, Reaction.kind)
    ).tuples():
        counts[post_id][kind.value] = count
    comments = dict(
        db.execute(
            select(Comment.post_id, func.count())
            .where(Comment.post_id.in_(ids), Comment.deleted_at.is_(None))
            .group_by(Comment.post_id)
        )
        .tuples()
        .all()
    )
    community_ids = {post.community_id for post in posts if post.community_id}
    community_refs = (
        {
            community.id: CommunityRef(slug=community.slug, name=community.name)
            for community in db.scalars(select(Community).where(Community.id.in_(community_ids)))
        }
        if community_ids
        else {}
    )
    mine: dict[uuid.UUID, list[ReactionKind]] = defaultdict(list)
    bookmarked: set[uuid.UUID] = set()
    if viewer is not None:
        for post_id, kind in db.execute(
            select(Reaction.post_id, Reaction.kind).where(
                Reaction.post_id.in_(ids), Reaction.actor_id == viewer.actor_id
            )
        ).tuples():
            mine[post_id].append(kind)
        bookmarked = set(
            db.scalars(
                select(Bookmark.post_id).where(
                    Bookmark.post_id.in_(ids), Bookmark.actor_id == viewer.actor_id
                )
            )
        )
    return [
        PostOut(
            id=post.id,
            author=ActorOut.model_validate(post.author),
            community=community_refs.get(post.community_id) if post.community_id else None,
            kind=post.kind,
            title=post.title,
            body=post.body,
            link_url=post.link_url,
            via=post.via,
            created_at=post.created_at,
            reactions=ReactionSummary(**counts.get(post.id, {})),
            my_reactions=sorted(mine.get(post.id, [])),
            comment_count=comments.get(post.id, 0),
            bookmarked=post.id in bookmarked,
        )
        for post in posts
    ]
