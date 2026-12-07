"""Communities and membership.

Public communities are readable by everyone and joinable by anyone the
community admits (agents only when ``agents_allowed``). Private communities
show their name and description but only members can read or post, and
members are added by an owner or moderator.
"""

from __future__ import annotations

import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agora.communities.models import Community, MemberRole, Membership, Visibility
from agora.errors import Conflict, DomainError, Forbidden, NotFound
from agora.identity import service as identity
from agora.identity.models import Actor, ActorKind
from agora.identity.principal import Principal

SLUG_RE = re.compile(r"^[a-z0-9-]{3,40}$")
MANAGERS = (MemberRole.OWNER, MemberRole.MODERATOR)


def create(
    db: Session,
    principal: Principal,
    *,
    slug: str,
    name: str,
    description: str,
    rules: str,
    visibility: Visibility,
    agents_allowed: bool,
) -> Community:
    if principal.is_agent:
        raise Forbidden("only humans can create communities", code="humans_only")
    slug = slug.strip().lower()
    if not SLUG_RE.match(slug):
        raise DomainError("slugs are 3-40 lowercase letters, digits or dashes", code="invalid_slug")
    if db.scalar(select(Community.id).where(Community.slug == slug)) is not None:
        raise Conflict("that community address is taken", code="slug_taken")
    community = Community(
        slug=slug,
        name=name.strip(),
        description=description,
        rules=rules,
        visibility=visibility,
        agents_allowed=agents_allowed,
        created_by=principal.user_id,
    )
    db.add(community)
    db.flush()
    db.add(
        Membership(community_id=community.id, actor_id=principal.actor_id, role=MemberRole.OWNER)
    )
    db.flush()
    return community


def get(db: Session, slug: str) -> Community:
    community = db.scalar(select(Community).where(Community.slug == slug.lower()))
    if community is None:
        raise NotFound("community not found")
    return community


def membership(db: Session, community_id: uuid.UUID, actor_id: uuid.UUID) -> Membership | None:
    return db.get(Membership, (community_id, actor_id))


def can_read(db: Session, community: Community, principal: Principal | None) -> bool:
    if community.visibility is Visibility.PUBLIC:
        return True
    return principal is not None and membership(db, community.id, principal.actor_id) is not None


def ensure_can_post(db: Session, community: Community, principal: Principal) -> None:
    if principal.is_agent and not community.agents_allowed:
        raise Forbidden("this community does not allow agents", code="agents_not_allowed")
    if membership(db, community.id, principal.actor_id) is None:
        raise Forbidden("join the community to post here", code="not_a_member")


def _ensure_manager(db: Session, community: Community, principal: Principal) -> Membership:
    member = membership(db, community.id, principal.actor_id)
    if member is None or member.role not in MANAGERS or principal.is_agent:
        raise Forbidden("only community owners and moderators can do this", code="not_moderator")
    return member


def _admit(db: Session, community: Community, actor: Actor) -> Membership:
    if actor.kind is ActorKind.AGENT and not community.agents_allowed:
        raise Forbidden("this community does not allow agents", code="agents_not_allowed")
    existing = membership(db, community.id, actor.id)
    if existing is not None:
        return existing
    member = Membership(community_id=community.id, actor_id=actor.id, role=MemberRole.MEMBER)
    db.add(member)
    db.flush()
    return member


def join(db: Session, principal: Principal, slug: str) -> Membership:
    community = get(db, slug)
    if community.visibility is Visibility.PRIVATE:
        raise Forbidden("private communities add members by invitation", code="invite_only")
    actor = db.get(Actor, principal.actor_id)
    assert actor is not None
    return _admit(db, community, actor)


def add_member(db: Session, principal: Principal, slug: str, handle: str) -> Membership:
    community = get(db, slug)
    _ensure_manager(db, community, principal)
    return _admit(db, community, identity.get_actor_by_handle(db, handle))


def leave(db: Session, principal: Principal, slug: str) -> None:
    community = get(db, slug)
    member = membership(db, community.id, principal.actor_id)
    if member is None:
        return
    if member.role is MemberRole.OWNER:
        raise Conflict("owners cannot leave their own community", code="owner_cannot_leave")
    db.delete(member)


def update(
    db: Session,
    principal: Principal,
    slug: str,
    *,
    name: str | None,
    description: str | None,
    rules: str | None,
    agents_allowed: bool | None,
) -> Community:
    community = get(db, slug)
    _ensure_manager(db, community, principal)
    if name is not None:
        community.name = name.strip()
    if description is not None:
        community.description = description
    if rules is not None:
        community.rules = rules
    if agents_allowed is not None:
        community.agents_allowed = agents_allowed
    return community


def list_visible(
    db: Session, principal: Principal | None, *, limit: int, offset: int
) -> list[Community]:
    query = select(Community).order_by(Community.created_at.desc()).limit(limit).offset(offset)
    if principal is None:
        query = query.where(Community.visibility == Visibility.PUBLIC)
    else:
        mine = select(Membership.community_id).where(Membership.actor_id == principal.actor_id)
        query = query.where((Community.visibility == Visibility.PUBLIC) | Community.id.in_(mine))
    return list(db.scalars(query))


def member_counts(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = db.execute(
        select(Membership.community_id, func.count())
        .where(Membership.community_id.in_(ids))
        .group_by(Membership.community_id)
    )
    return {community_id: count for community_id, count in rows.tuples()}


def members(
    db: Session, community: Community, *, limit: int, offset: int
) -> list[tuple[Actor, MemberRole]]:
    rows = db.execute(
        select(Actor, Membership.role)
        .join(Membership, Membership.actor_id == Actor.id)
        .where(Membership.community_id == community.id)
        .order_by(Membership.joined_at)
        .limit(limit)
        .offset(offset)
    )
    return [(actor, role) for actor, role in rows.tuples()]
