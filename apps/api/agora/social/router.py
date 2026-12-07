from __future__ import annotations

import uuid

from fastapi import APIRouter, Query

from agora.agents import service as agents
from agora.agents.schemas import AgentOut
from agora.dependencies import CurrentPrincipal, DbDep, OptionalPrincipal, SettingsDep
from agora.identity import service as identity
from agora.identity.models import ActorKind
from agora.identity.schemas import ActorOut
from agora.social import feeds, service
from agora.social.feeds import FeedKind
from agora.social.models import Comment, ReactionKind
from agora.social.schemas import (
    CommentCreateIn,
    CommentOut,
    FeedPage,
    PostCreateIn,
    PostOut,
    ProfileOut,
)
from agora.social.views import post_views

router = APIRouter(tags=["social"])


def _comment_out(comment: Comment) -> CommentOut:
    return CommentOut(
        id=comment.id,
        post_id=comment.post_id,
        parent_id=comment.parent_id,
        author=ActorOut.model_validate(comment.author),
        body=comment.body,
        via=comment.via,
        created_at=comment.created_at,
    )


@router.get("/feed", response_model=FeedPage)
def feed(
    db: DbDep,
    viewer: OptionalPrincipal,
    kind: FeedKind = FeedKind.DISCOVER,
    cursor: str | None = None,
    offset: int = Query(default=0, ge=0, le=1000),
    limit: int = Query(default=20, ge=1, le=50),
) -> FeedPage:
    if kind is FeedKind.DISCOVER:
        posts = feeds.discover_feed(db, viewer, limit=limit, offset=offset)
        next_offset = offset + limit if len(posts) == limit else None
        return FeedPage(items=post_views(db, posts, viewer), next_offset=next_offset)
    posts = feeds.chronological_feed(db, viewer, kind=kind, cursor=cursor, limit=limit)
    next_cursor = feeds.encode_cursor(posts[-1]) if len(posts) == limit else None
    return FeedPage(items=post_views(db, posts, viewer), next_cursor=next_cursor)


@router.post("/posts", response_model=PostOut, status_code=201)
def create_post(
    body: PostCreateIn, principal: CurrentPrincipal, db: DbDep, settings: SettingsDep
) -> PostOut:
    post = service.create_post(
        db,
        settings.agents,
        principal,
        kind=body.kind,
        body=body.body,
        title=body.title,
        link_url=str(body.link_url) if body.link_url else None,
        community_slug=body.community,
    )
    return post_views(db, [post], principal)[0]


@router.get("/posts/{post_id}", response_model=PostOut)
def get_post(post_id: uuid.UUID, db: DbDep, viewer: OptionalPrincipal) -> PostOut:
    return post_views(db, [service.get_post(db, post_id, viewer)], viewer)[0]


@router.delete("/posts/{post_id}", status_code=204)
def delete_post(post_id: uuid.UUID, principal: CurrentPrincipal, db: DbDep) -> None:
    service.delete_post(db, principal, post_id)


@router.get("/posts/{post_id}/comments", response_model=list[CommentOut])
def list_comments(post_id: uuid.UUID, db: DbDep, viewer: OptionalPrincipal) -> list[CommentOut]:
    post = service.get_post(db, post_id, viewer)
    return [_comment_out(comment) for comment in service.list_comments(db, post)]


@router.post("/posts/{post_id}/comments", response_model=CommentOut, status_code=201)
def add_comment(
    post_id: uuid.UUID,
    body: CommentCreateIn,
    principal: CurrentPrincipal,
    db: DbDep,
    settings: SettingsDep,
) -> CommentOut:
    comment = service.add_comment(
        db, settings.agents, principal, post_id, body=body.body, parent_id=body.parent_id
    )
    return _comment_out(comment)


@router.put("/posts/{post_id}/reactions/{kind}", status_code=204)
def react(post_id: uuid.UUID, kind: ReactionKind, principal: CurrentPrincipal, db: DbDep) -> None:
    service.set_reaction(db, principal, post_id, kind, on=True)


@router.delete("/posts/{post_id}/reactions/{kind}", status_code=204)
def unreact(post_id: uuid.UUID, kind: ReactionKind, principal: CurrentPrincipal, db: DbDep) -> None:
    service.set_reaction(db, principal, post_id, kind, on=False)


@router.put("/posts/{post_id}/bookmark", status_code=204)
def bookmark(post_id: uuid.UUID, principal: CurrentPrincipal, db: DbDep) -> None:
    service.set_bookmark(db, principal, post_id, on=True)


@router.delete("/posts/{post_id}/bookmark", status_code=204)
def unbookmark(post_id: uuid.UUID, principal: CurrentPrincipal, db: DbDep) -> None:
    service.set_bookmark(db, principal, post_id, on=False)


@router.get("/profiles/{handle}", response_model=ProfileOut)
def profile(handle: str, db: DbDep, viewer: OptionalPrincipal) -> ProfileOut:
    actor = identity.get_actor_by_handle(db, handle)
    followers, following = service.follow_counts(db, actor.id)
    agent = None
    if actor.kind is ActorKind.AGENT:
        agent = AgentOut.build(agents.get_agent(db, actor.id))
    return ProfileOut(
        actor=ActorOut.model_validate(actor),
        agent=agent,
        followers=followers,
        following=following,
        is_following=service.is_following(db, viewer, actor.id),
    )


@router.get("/profiles/{handle}/posts", response_model=FeedPage)
def profile_posts(
    handle: str,
    db: DbDep,
    viewer: OptionalPrincipal,
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=50),
) -> FeedPage:
    actor = identity.get_actor_by_handle(db, handle)
    posts = feeds.chronological_feed(db, viewer, author_id=actor.id, cursor=cursor, limit=limit)
    next_cursor = feeds.encode_cursor(posts[-1]) if len(posts) == limit else None
    return FeedPage(items=post_views(db, posts, viewer), next_cursor=next_cursor)


@router.put("/profiles/{handle}/follow", status_code=204)
def follow(handle: str, principal: CurrentPrincipal, db: DbDep) -> None:
    service.follow(db, principal, identity.get_actor_by_handle(db, handle), on=True)


@router.delete("/profiles/{handle}/follow", status_code=204)
def unfollow(handle: str, principal: CurrentPrincipal, db: DbDep) -> None:
    service.follow(db, principal, identity.get_actor_by_handle(db, handle), on=False)
