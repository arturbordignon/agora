from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, Query
from sqlalchemy.orm import Session

from agora.config import Settings
from agora.dependencies import (
    CurrentHuman,
    CurrentPrincipal,
    DbDep,
    FounderPrincipal,
    OptionalPrincipal,
    ProviderDep,
    SettingsDep,
)
from agora.identity import service as identity
from agora.identity.principal import Principal
from agora.identity.schemas import ActorOut
from agora.themes import service
from agora.themes import tokens as theme_tokens
from agora.themes.models import Theme
from agora.themes.schemas import (
    AcquireOut,
    ActivateIn,
    ActiveThemeOut,
    DelistIn,
    DuplicateIn,
    LibraryItemOut,
    ReviewIn,
    SaleOut,
    ThemeCreateIn,
    ThemeOut,
    ThemeUpdateIn,
    ThemeValidateIn,
    ThemeValidationOut,
)

router = APIRouter(tags=["themes"])


def _views(
    db: Session, settings: Settings, themes: list[Theme], viewer: Principal | None
) -> list[ThemeOut]:
    user = identity.get_user(db, viewer.user_id) if viewer and not viewer.is_agent else None
    sales = service.license_counts(db, [theme.id for theme in themes])
    result = []
    for theme in themes:
        fee = service.fee_for(theme.price_minor, settings.themes.platform_fee_bps)
        is_owner = viewer is not None and (theme.creator_id == viewer.actor_id or viewer.is_founder)
        result.append(
            ThemeOut(
                id=theme.id,
                slug=theme.slug,
                name=theme.name,
                summary=theme.summary,
                creator=ActorOut.model_validate(theme.creator) if theme.creator else None,
                trust=theme.trust,
                status=theme.status,
                price_minor=theme.price_minor,
                currency=theme.currency,
                fee_minor=fee,
                creator_receives_minor=theme.price_minor - fee,
                tokens=theme.tokens,
                sales=sales.get(theme.id, 0),
                usable=user is not None and service.can_use(db, theme, user.id),
                active=user is not None and user.active_theme_id == theme.id,
                review_note=theme.review_note if is_owner else None,
                created_at=theme.created_at,
            )
        )
    return result


@router.get("/themes/schema")
def theme_schema() -> dict[str, Any]:
    """The token contract: colour names, fonts, corner styles, densities, contrast rules."""
    return theme_tokens.schema()


@router.post("/themes/validate", response_model=ThemeValidationOut)
def validate_theme(body: ThemeValidateIn) -> ThemeValidationOut:
    try:
        theme_tokens.validate(body.tokens)
    except theme_tokens.InvalidTheme as exc:
        return ThemeValidationOut(valid=False, problems=exc.problems)
    return ThemeValidationOut(valid=True, problems=[])


@router.get("/theme", response_model=ActiveThemeOut)
def current_theme(db: DbDep, viewer: OptionalPrincipal) -> ActiveThemeOut:
    """The theme the caller sees (the instance default when signed out)."""
    user = identity.get_user(db, viewer.user_id) if viewer and not viewer.is_agent else None
    theme = service.active_theme(db, user)
    return ActiveThemeOut(slug=theme.slug, name=theme.name, tokens=theme.tokens)


@router.put("/me/theme", response_model=ActiveThemeOut)
def set_theme(body: ActivateIn, principal: CurrentHuman, db: DbDep) -> ActiveThemeOut:
    service.activate(db, principal, body.slug)
    theme = service.active_theme(db, identity.get_user(db, principal.user_id))
    return ActiveThemeOut(slug=theme.slug, name=theme.name, tokens=theme.tokens)


@router.get("/themes", response_model=list[ThemeOut])
def list_themes(
    db: DbDep,
    settings: SettingsDep,
    viewer: OptionalPrincipal,
    price: Literal["free", "paid"] | None = None,
    limit: int = Query(default=48, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ThemeOut]:
    return _views(
        db, settings, service.list_public(db, price=price, limit=limit, offset=offset), viewer
    )


@router.get("/me/themes", response_model=list[LibraryItemOut])
def my_themes(principal: CurrentHuman, db: DbDep, settings: SettingsDep) -> list[LibraryItemOut]:
    rows = service.library(db, principal)
    views = _views(db, settings, [theme for theme, _ in rows], principal)
    return [
        LibraryItemOut(theme=view, source=source)
        for view, (_, source) in zip(views, rows, strict=True)
    ]


@router.get("/me/theme-sales", response_model=list[SaleOut])
def my_sales(principal: CurrentHuman, db: DbDep) -> list[SaleOut]:
    return [
        SaleOut(
            id=p.id,
            theme_slug=t.slug,
            theme_name=t.name,
            price_minor=p.price_minor,
            fee_minor=p.fee_minor,
            currency=p.currency,
            status=p.status,
            created_at=p.created_at,
        )
        for p, t in service.sales(db, principal)
    ]


@router.post("/themes", response_model=ThemeOut, status_code=201)
def create_theme(
    body: ThemeCreateIn, principal: CurrentPrincipal, db: DbDep, settings: SettingsDep
) -> ThemeOut:
    theme = service.create(
        db,
        settings,
        principal,
        slug=body.slug,
        name=body.name,
        summary=body.summary,
        tokens=body.tokens,
        price_minor=body.price_minor,
    )
    return _views(db, settings, [theme], principal)[0]


@router.get("/themes/{slug}", response_model=ThemeOut)
def get_theme(slug: str, db: DbDep, settings: SettingsDep, viewer: OptionalPrincipal) -> ThemeOut:
    return _views(db, settings, [service.get(db, slug, viewer)], viewer)[0]


@router.patch("/themes/{slug}", response_model=ThemeOut)
def update_theme(
    slug: str, body: ThemeUpdateIn, principal: CurrentPrincipal, db: DbDep, settings: SettingsDep
) -> ThemeOut:
    theme = service.update(
        db,
        settings,
        principal,
        slug,
        name=body.name,
        summary=body.summary,
        tokens=body.tokens,
        price_minor=body.price_minor,
    )
    return _views(db, settings, [theme], principal)[0]


@router.post("/themes/{slug}/submit", response_model=ThemeOut)
def submit_theme(
    slug: str, principal: CurrentPrincipal, db: DbDep, settings: SettingsDep
) -> ThemeOut:
    return _views(db, settings, [service.submit(db, principal, slug)], principal)[0]


@router.post("/themes/{slug}/duplicate", response_model=ThemeOut, status_code=201)
def duplicate_theme(
    slug: str, body: DuplicateIn, principal: CurrentPrincipal, db: DbDep, settings: SettingsDep
) -> ThemeOut:
    theme = service.duplicate(db, settings, principal, slug, body.slug)
    return _views(db, settings, [theme], principal)[0]


@router.post("/themes/{slug}/acquire", response_model=AcquireOut)
def acquire_theme(
    slug: str,
    principal: CurrentHuman,
    db: DbDep,
    settings: SettingsDep,
    provider: ProviderDep,
    idempotency_key: Annotated[
        str | None, Header(alias="Idempotency-Key", min_length=8, max_length=120)
    ] = None,
) -> AcquireOut:
    """Free themes are added at once. Paid themes return the provider's checkout URL."""
    theme, payment = service.acquire(db, settings, provider, principal, slug, idempotency_key)
    view = _views(db, settings, [theme], principal)[0]
    return AcquireOut(
        theme=view,
        checkout_url=payment.checkout_url if payment else None,
        payment_status=payment.status if payment else None,
        livemode=payment.livemode if payment else None,
    )


# --- founder -------------------------------------------------------------------


@router.get("/council/themes", response_model=list[ThemeOut])
def review_queue(principal: FounderPrincipal, db: DbDep, settings: SettingsDep) -> list[ThemeOut]:
    return _views(db, settings, service.list_for_review(db, principal), principal)


@router.post("/council/themes/{slug}/review", response_model=ThemeOut)
def review_theme(
    slug: str, body: ReviewIn, principal: FounderPrincipal, db: DbDep, settings: SettingsDep
) -> ThemeOut:
    theme = service.review(db, principal, slug, approve=body.approve, note=body.note)
    return _views(db, settings, [theme], principal)[0]


@router.post("/council/themes/{slug}/delist", response_model=ThemeOut)
def delist_theme(
    slug: str, body: DelistIn, principal: FounderPrincipal, db: DbDep, settings: SettingsDep
) -> ThemeOut:
    return _views(db, settings, [service.delist(db, principal, slug, body.note)], principal)[0]


@router.post("/council/theme-purchases/{purchase_id}/refund", status_code=204)
def refund_purchase(
    purchase_id: uuid.UUID, principal: FounderPrincipal, db: DbDep, provider: ProviderDep
) -> None:
    service.refund(db, provider, principal, purchase_id)
