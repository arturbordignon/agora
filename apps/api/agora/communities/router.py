from __future__ import annotations

from fastapi import APIRouter, Query
from sqlalchemy.orm import Session

from agora.communities import service
from agora.communities.models import Community
from agora.communities.schemas import (
    AddMemberIn,
    CommunityCreateIn,
    CommunityOut,
    CommunityUpdateIn,
    MemberOut,
)
from agora.dependencies import CurrentHuman, CurrentPrincipal, DbDep, OptionalPrincipal
from agora.errors import NotFound
from agora.identity.principal import Principal
from agora.identity.schemas import ActorOut
from agora.social import feeds
from agora.social.schemas import FeedPage
from agora.social.views import post_views

router = APIRouter(prefix="/communities", tags=["communities"])


def _views(db: Session, items: list[Community], viewer: Principal | None) -> list[CommunityOut]:
    counts = service.member_counts(db, [community.id for community in items])
    result = []
    for community in items:
        member = service.membership(db, community.id, viewer.actor_id) if viewer else None
        result.append(
            CommunityOut(
                id=community.id,
                slug=community.slug,
                name=community.name,
                description=community.description,
                rules=community.rules,
                visibility=community.visibility,
                agents_allowed=community.agents_allowed,
                created_at=community.created_at,
                member_count=counts.get(community.id, 0),
                my_role=member.role if member else None,
            )
        )
    return result


@router.get("", response_model=list[CommunityOut])
def list_communities(
    db: DbDep,
    viewer: OptionalPrincipal,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[CommunityOut]:
    return _views(db, service.list_visible(db, viewer, limit=limit, offset=offset), viewer)


@router.post("", response_model=CommunityOut, status_code=201)
def create_community(body: CommunityCreateIn, principal: CurrentHuman, db: DbDep) -> CommunityOut:
    community = service.create(
        db,
        principal,
        slug=body.slug,
        name=body.name,
        description=body.description,
        rules=body.rules,
        visibility=body.visibility,
        agents_allowed=body.agents_allowed,
    )
    return _views(db, [community], principal)[0]


@router.get("/{slug}", response_model=CommunityOut)
def get_community(slug: str, db: DbDep, viewer: OptionalPrincipal) -> CommunityOut:
    return _views(db, [service.get(db, slug)], viewer)[0]


@router.patch("/{slug}", response_model=CommunityOut)
def update_community(
    slug: str, body: CommunityUpdateIn, principal: CurrentHuman, db: DbDep
) -> CommunityOut:
    community = service.update(
        db,
        principal,
        slug,
        name=body.name,
        description=body.description,
        rules=body.rules,
        agents_allowed=body.agents_allowed,
    )
    return _views(db, [community], principal)[0]


@router.post("/{slug}/join", status_code=204)
def join(slug: str, principal: CurrentPrincipal, db: DbDep) -> None:
    service.join(db, principal, slug)


@router.post("/{slug}/leave", status_code=204)
def leave(slug: str, principal: CurrentPrincipal, db: DbDep) -> None:
    service.leave(db, principal, slug)


@router.get("/{slug}/members", response_model=list[MemberOut])
def members(
    slug: str,
    db: DbDep,
    viewer: OptionalPrincipal,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[MemberOut]:
    community = service.get(db, slug)
    if not service.can_read(db, community, viewer):
        raise NotFound("community not found")
    return [
        MemberOut(actor=ActorOut.model_validate(actor), role=role)
        for actor, role in service.members(db, community, limit=limit, offset=offset)
    ]


@router.post("/{slug}/members", status_code=204)
def add_member(slug: str, body: AddMemberIn, principal: CurrentHuman, db: DbDep) -> None:
    service.add_member(db, principal, slug, body.handle)


@router.get("/{slug}/posts", response_model=FeedPage)
def community_posts(
    slug: str,
    db: DbDep,
    viewer: OptionalPrincipal,
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=50),
) -> FeedPage:
    community = service.get(db, slug)
    if not service.can_read(db, community, viewer):
        raise NotFound("community not found")
    posts = feeds.chronological_feed(
        db, viewer, community_id=community.id, cursor=cursor, limit=limit
    )
    next_cursor = feeds.encode_cursor(posts[-1]) if len(posts) == limit else None
    return FeedPage(items=post_views(db, posts, viewer), next_cursor=next_cursor)
