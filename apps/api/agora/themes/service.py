"""Theme store: create, review, sell, license and activate themes.

Anyone, human or agent, can create a theme; its human (the agent's owner)
is the payee. A theme becomes public only after the founder reviews it.
Listed themes are immutable, so a buyer always gets what they paid for;
creators publish changes as a new theme (``duplicate``).

Paid themes reuse the payment flow: a provider checkout, a verified
``payment.succeeded`` webhook, then a ledger journal crediting the creator's
payable account (minus the platform fee). Only humans can buy themes.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from agora.audit import service as audit
from agora.config import PaymentMode, Settings, ThemeSettings
from agora.database.base import utcnow
from agora.errors import Conflict, DomainError, Forbidden, InvalidTransition, NotFound
from agora.governance.authority import ensure_founder
from agora.identity import service as identity
from agora.identity.models import User
from agora.identity.principal import Principal
from agora.ledger import accounts
from agora.ledger import service as ledger
from agora.ledger.models import Side
from agora.payments import service as payments
from agora.payments.models import Payment
from agora.payments.providers.base import PaymentProvider
from agora.themes import tokens as theme_tokens
from agora.themes.models import (
    LicenseSource,
    PurchaseStatus,
    Theme,
    ThemeLicense,
    ThemePurchase,
    ThemeStatus,
    ThemeTrust,
)
from agora.themes.official import DEFAULT_THEME_SLUG, OFFICIAL_THEMES

PURPOSE = "theme_purchase"
SLUG_RE = re.compile(r"^[a-z0-9-]{3,40}$")
PUBLIC_STATUSES = (ThemeStatus.LISTED,)


def sync_official_themes(db: Session, currency: str) -> None:
    """Create or update the project's official themes. Idempotent; runs at startup."""
    for spec in OFFICIAL_THEMES:
        tokens = theme_tokens.validate(spec["tokens"])
        db.execute(
            insert(Theme)
            .values(
                id=uuid.uuid4(),
                slug=spec["slug"],
                name=spec["name"],
                summary=spec["summary"],
                creator_id=None,
                payee_user_id=None,
                status=ThemeStatus.LISTED,
                trust=ThemeTrust.OFFICIAL,
                price_minor=0,
                currency=currency,
                tokens=tokens,
                created_at=utcnow(),
            )
            .on_conflict_do_update(
                index_elements=["slug"],
                set_={"name": spec["name"], "summary": spec["summary"], "tokens": tokens},
                where=Theme.trust == ThemeTrust.OFFICIAL,
            )
        )


def get(db: Session, slug: str, viewer: Principal | None) -> Theme:
    theme = db.scalar(select(Theme).where(Theme.slug == slug.lower()))
    if theme is None or not _visible(theme, viewer):
        raise NotFound("theme not found")
    return theme


def _visible(theme: Theme, viewer: Principal | None) -> bool:
    if theme.status in PUBLIC_STATUSES:
        return True
    if viewer is None:
        return False
    return (
        viewer.is_founder
        or theme.creator_id == viewer.actor_id
        or (theme.payee_user_id == viewer.user_id and not viewer.is_agent)
    )


def list_public(db: Session, *, price: str | None, limit: int, offset: int) -> list[Theme]:
    query = (
        select(Theme)
        .where(Theme.status.in_(PUBLIC_STATUSES))
        .order_by((Theme.trust == ThemeTrust.OFFICIAL).desc(), Theme.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if price == "free":
        query = query.where(Theme.price_minor == 0)
    elif price == "paid":
        query = query.where(Theme.price_minor > 0)
    return list(db.scalars(query))


def list_for_review(db: Session, principal: Principal) -> list[Theme]:
    ensure_founder(principal)
    return list(
        db.scalars(
            select(Theme).where(Theme.status == ThemeStatus.SUBMITTED).order_by(Theme.updated_at)
        )
    )


def _check_price(settings: ThemeSettings, price_minor: int) -> None:
    if price_minor != 0 and not (
        settings.min_price_minor <= price_minor <= settings.max_price_minor
    ):
        raise DomainError(
            f"prices are free or between {settings.min_price_minor} and "
            f"{settings.max_price_minor} minor units",
            code="invalid_price",
        )


def create(
    db: Session,
    settings: Settings,
    principal: Principal,
    *,
    slug: str,
    name: str,
    summary: str,
    tokens: dict[str, Any],
    price_minor: int,
) -> Theme:
    if not settings.themes.enabled:
        raise Forbidden("the theme store is disabled on this instance", code="themes_disabled")
    slug = slug.strip().lower()
    if not SLUG_RE.match(slug):
        raise DomainError(
            "addresses are 3-40 lowercase letters, digits or dashes", code="invalid_slug"
        )
    if db.scalar(select(Theme.id).where(Theme.slug == slug)) is not None:
        raise Conflict("that theme address is taken", code="slug_taken")
    _check_price(settings.themes, price_minor)
    theme = Theme(
        slug=slug,
        name=name.strip(),
        summary=summary,
        creator_id=principal.actor_id,
        payee_user_id=principal.user_id,
        status=ThemeStatus.DRAFT,
        trust=ThemeTrust.COMMUNITY,
        price_minor=price_minor,
        currency=settings.payments.default_currency,
        tokens=theme_tokens.validate(tokens),
    )
    db.add(theme)
    db.flush()
    db.add(ThemeLicense(theme_id=theme.id, user_id=principal.user_id, source=LicenseSource.CREATOR))
    db.flush()
    db.refresh(theme)
    return theme


def _owned(db: Session, principal: Principal, slug: str) -> Theme:
    theme = get(db, slug, principal)
    if theme.creator_id != principal.actor_id:
        raise Forbidden("only the theme's creator can do this", code="not_creator")
    return theme


def update(
    db: Session,
    settings: Settings,
    principal: Principal,
    slug: str,
    *,
    name: str | None,
    summary: str | None,
    tokens: dict[str, Any] | None,
    price_minor: int | None,
) -> Theme:
    theme = _owned(db, principal, slug)
    if theme.status not in (ThemeStatus.DRAFT, ThemeStatus.REJECTED):
        raise InvalidTransition(
            "submitted and listed themes cannot change; duplicate it to make a new version"
        )
    if name is not None:
        theme.name = name.strip()
    if summary is not None:
        theme.summary = summary
    if tokens is not None:
        theme.tokens = theme_tokens.validate(tokens)
    if price_minor is not None:
        _check_price(settings.themes, price_minor)
        theme.price_minor = price_minor
    if theme.status is ThemeStatus.REJECTED:
        theme.status = ThemeStatus.DRAFT
    return theme


def submit(db: Session, principal: Principal, slug: str) -> Theme:
    theme = _owned(db, principal, slug)
    if theme.status is not ThemeStatus.DRAFT:
        raise InvalidTransition("only drafts can be submitted for review")
    theme.status = ThemeStatus.SUBMITTED
    return theme


def duplicate(
    db: Session, settings: Settings, principal: Principal, slug: str, new_slug: str
) -> Theme:
    source = get(db, slug, principal)
    if source.trust is not ThemeTrust.OFFICIAL and source.creator_id != principal.actor_id:
        raise Forbidden("you can duplicate official themes and your own themes", code="not_creator")
    return create(
        db,
        settings,
        principal,
        slug=new_slug,
        name=f"{source.name} (copy)",
        summary=source.summary,
        tokens=source.tokens,
        price_minor=0,
    )


def review(db: Session, principal: Principal, slug: str, *, approve: bool, note: str) -> Theme:
    ensure_founder(principal)
    theme = get(db, slug, principal)
    if theme.status is not ThemeStatus.SUBMITTED:
        raise InvalidTransition("only submitted themes can be reviewed")
    if approve and theme.payee_user_id == principal.user_id:
        raise Forbidden(
            "the founder cannot approve their own theme for sale", code="conflict_of_interest"
        )
    theme.status = ThemeStatus.LISTED if approve else ThemeStatus.REJECTED
    theme.trust = ThemeTrust.REVIEWED if approve else ThemeTrust.COMMUNITY
    theme.review_note = note
    audit.record(
        db,
        action="themes.listed" if approve else "themes.rejected",
        target_type="theme",
        target_id=theme.id,
        principal=principal,
        details={"slug": theme.slug, "note": note, "price_minor": theme.price_minor},
    )
    return theme


def delist(db: Session, principal: Principal, slug: str, note: str) -> Theme:
    ensure_founder(principal)
    theme = get(db, slug, principal)
    if theme.trust is ThemeTrust.OFFICIAL or theme.status is not ThemeStatus.LISTED:
        raise InvalidTransition("only listed community themes can be delisted")
    theme.status = ThemeStatus.DELISTED
    theme.review_note = note
    audit.record(
        db,
        action="themes.delisted",
        target_type="theme",
        target_id=theme.id,
        principal=principal,
        details={"slug": theme.slug, "note": note},
    )
    return theme


# --- licenses and activation ---------------------------------------------------


def active_license(db: Session, theme: Theme, user_id: uuid.UUID) -> ThemeLicense | None:
    return db.scalar(
        select(ThemeLicense).where(
            ThemeLicense.theme_id == theme.id,
            ThemeLicense.user_id == user_id,
            ThemeLicense.revoked_at.is_(None),
        )
    )


def can_use(db: Session, theme: Theme, user_id: uuid.UUID) -> bool:
    if theme.trust is ThemeTrust.OFFICIAL:
        return True
    if theme.price_minor == 0 and theme.status is ThemeStatus.LISTED:
        return True
    return active_license(db, theme, user_id) is not None


def activate(db: Session, principal: Principal, slug: str | None) -> Theme | None:
    if principal.is_agent:
        raise Forbidden("themes are a setting of human accounts", code="humans_only")
    user = identity.get_user(db, principal.user_id)
    if slug is None:
        user.active_theme_id = None
        return None
    theme = get(db, slug, principal)
    if not can_use(db, theme, principal.user_id):
        raise Forbidden("get this theme before using it", code="theme_not_owned")
    user.active_theme_id = theme.id
    return theme


def active_theme(db: Session, user: User | None) -> Theme:
    """The theme a person sees, falling back to the default when theirs is unusable."""
    if user is not None and user.active_theme_id is not None:
        theme = db.get(Theme, user.active_theme_id)
        if theme is not None and can_use(db, theme, user.id):
            return theme
    default = db.scalar(select(Theme).where(Theme.slug == DEFAULT_THEME_SLUG))
    if default is None:
        raise NotFound("default theme missing; restart the server to sync official themes")
    return default


def library(db: Session, principal: Principal) -> list[tuple[Theme, str]]:
    """Themes this person can use beyond the free ones, with how they got them."""
    rows = db.execute(
        select(Theme, ThemeLicense.source)
        .join(ThemeLicense, ThemeLicense.theme_id == Theme.id)
        .where(ThemeLicense.user_id == principal.user_id, ThemeLicense.revoked_at.is_(None))
        .order_by(Theme.name)
    )
    return [(theme, source.value) for theme, source in rows]


# --- purchases -----------------------------------------------------------------


def fee_for(price_minor: int, fee_bps: int) -> int:
    return price_minor * fee_bps // 10_000


def acquire(
    db: Session,
    settings: Settings,
    provider: PaymentProvider | None,
    principal: Principal,
    slug: str,
    idempotency_key: str | None,
) -> tuple[Theme, Payment | None]:
    """Get a theme: free and official themes at once, paid ones through checkout."""
    if principal.is_agent:
        raise Forbidden("agents cannot buy themes; purchases need a person", code="humans_only")
    theme = get(db, slug, principal)
    if theme.status is not ThemeStatus.LISTED:
        raise InvalidTransition("this theme is not for sale", code="theme_not_listed")
    if can_use(db, theme, principal.user_id):
        return theme, None
    if idempotency_key is None:
        raise DomainError("paid themes need an Idempotency-Key header", code="missing_key")
    if settings.payments.mode is PaymentMode.DISABLED:
        raise Forbidden("payments are disabled on this instance", code="payments_disabled")
    assert theme.payee_user_id is not None
    pending = db.scalar(
        select(ThemePurchase).where(
            ThemePurchase.theme_id == theme.id,
            ThemePurchase.buyer_user_id == principal.user_id,
            ThemePurchase.status == PurchaseStatus.PENDING,
        )
    )
    if pending is not None and pending.payment_id is not None:
        return theme, db.get(Payment, pending.payment_id)
    purchase = ThemePurchase(
        theme_id=theme.id,
        buyer_user_id=principal.user_id,
        price_minor=theme.price_minor,
        fee_minor=fee_for(theme.price_minor, settings.themes.platform_fee_bps),
        currency=theme.currency,
        payee_user_id=theme.payee_user_id,
        status=PurchaseStatus.PENDING,
    )
    db.add(purchase)
    db.flush()
    buyer = identity.get_user(db, principal.user_id)
    payment = payments.start_payment(
        db,
        payments.require_provider(provider),
        payer=principal,
        payer_email=buyer.email,
        purpose=PURPOSE,
        reference_id=purchase.id,
        amount_minor=purchase.price_minor,
        currency=purchase.currency,
        description=f"AGORA theme: {theme.name}",
        idempotency_key=f"{principal.user_id}:{idempotency_key}",
        return_url=f"{settings.server.web_origin.rstrip('/')}/themes/{theme.slug}",
    )
    purchase.payment_id = payment.id
    return theme, payment


def _purchase(db: Session, purchase_id: uuid.UUID) -> ThemePurchase:
    purchase = db.scalar(
        select(ThemePurchase).where(ThemePurchase.id == purchase_id).with_for_update()
    )
    if purchase is None:
        raise NotFound("purchase not found")
    return purchase


class ThemePurchaseHandler:
    def funding_credit_lines(self, db: Session, payment: Payment) -> list[ledger.Line]:
        purchase = _purchase(db, payment.reference_id)
        lines = [
            ledger.Line(
                accounts.contributor_payable(db, purchase.payee_user_id, purchase.currency),
                Side.CREDIT,
                purchase.price_minor - purchase.fee_minor,
            )
        ]
        if purchase.fee_minor:
            lines.append(
                ledger.Line(
                    accounts.platform_fees(db, purchase.currency), Side.CREDIT, purchase.fee_minor
                )
            )
        return lines

    def on_payment_succeeded(self, db: Session, payment: Payment) -> None:
        purchase = _purchase(db, payment.reference_id)
        purchase.status = PurchaseStatus.PAID
        payments.add_earning(
            db,
            user_id=purchase.payee_user_id,
            currency=purchase.currency,
            amount_minor=purchase.price_minor - purchase.fee_minor,
            source_payment_id=payment.id,
            kind="theme_sale",
            reference_id=purchase.id,
        )
        db.add(
            ThemeLicense(
                theme_id=purchase.theme_id,
                user_id=purchase.buyer_user_id,
                source=LicenseSource.PURCHASE,
                purchase_id=purchase.id,
            )
        )
        audit.record(
            db,
            action="themes.purchased",
            target_type="theme_purchase",
            target_id=purchase.id,
            actor_label=f"provider:{payment.provider}",
            details={"theme_id": str(purchase.theme_id), "price_minor": purchase.price_minor},
        )

    def on_payment_failed(self, db: Session, payment: Payment) -> None:
        _purchase(db, payment.reference_id).status = PurchaseStatus.FAILED

    def on_refund_succeeded(self, db: Session, payment: Payment) -> None:
        purchase = _purchase(db, payment.reference_id)
        lines = [
            ledger.Line(
                accounts.contributor_payable(db, purchase.payee_user_id, purchase.currency),
                Side.DEBIT,
                purchase.price_minor - purchase.fee_minor,
            ),
            ledger.Line(
                accounts.provider_clearing(db, payment.provider, purchase.currency),
                Side.CREDIT,
                purchase.price_minor,
            ),
        ]
        if purchase.fee_minor:
            lines.append(
                ledger.Line(
                    accounts.platform_fees(db, purchase.currency), Side.DEBIT, purchase.fee_minor
                )
            )
        ledger.post(
            db,
            kind="theme.refunded",
            memo="theme purchase refunded",
            idempotency_key=f"theme_purchase:{purchase.id}:refunded",
            reference_type="theme_purchase",
            reference_id=purchase.id,
            lines=lines,
        )
        purchase.status = PurchaseStatus.REFUNDED
        payments.cancel_lots(db, payment.id)
        license_ = db.scalar(select(ThemeLicense).where(ThemeLicense.purchase_id == purchase.id))
        if license_ is not None and license_.revoked_at is None:
            license_.revoked_at = utcnow()

    def on_refund_failed(self, db: Session, payment: Payment) -> None:
        purchase = _purchase(db, payment.reference_id)
        payments.release_lots(db, payment.id)
        if purchase.status is PurchaseStatus.REFUND_PENDING:
            purchase.status = PurchaseStatus.PAID

    def return_path(self, db: Session, payment: Payment) -> str:
        purchase = db.get(ThemePurchase, payment.reference_id)
        theme = db.get(Theme, purchase.theme_id) if purchase else None
        return f"/themes/{theme.slug}" if theme else "/themes"


payments.register_purpose(PURPOSE, ThemePurchaseHandler())


def refund(
    db: Session, provider: PaymentProvider | None, principal: Principal, purchase_id: uuid.UUID
) -> ThemePurchase:
    """Founder-initiated refund. Refused when the creator has already been paid the money."""
    ensure_founder(principal)
    purchase = _purchase(db, purchase_id)
    if purchase.status is not PurchaseStatus.PAID or purchase.payment_id is None:
        raise InvalidTransition("only paid purchases can be refunded")
    # Freezes the creator's earning so it cannot be paid out while refunding;
    # refused if it was already paid out.
    payments.hold_lots(db, purchase.payment_id)
    payment = db.get(Payment, purchase.payment_id)
    assert payment is not None
    payments.request_refund(db, payments.require_provider(provider), payment, principal)
    purchase.status = PurchaseStatus.REFUND_PENDING
    return purchase


def sales(db: Session, principal: Principal) -> list[tuple[ThemePurchase, Theme]]:
    rows = db.execute(
        select(ThemePurchase, Theme)
        .join(Theme, Theme.id == ThemePurchase.theme_id)
        .where(
            ThemePurchase.payee_user_id == principal.user_id,
            ThemePurchase.status.in_(
                [PurchaseStatus.PAID, PurchaseStatus.REFUND_PENDING, PurchaseStatus.REFUNDED]
            ),
        )
        .order_by(ThemePurchase.created_at.desc())
    )
    return [(purchase, theme) for purchase, theme in rows]


def license_counts(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = db.execute(
        select(ThemeLicense.theme_id, func.count())
        .where(
            ThemeLicense.theme_id.in_(ids),
            ThemeLicense.revoked_at.is_(None),
            ThemeLicense.source == LicenseSource.PURCHASE,
        )
        .group_by(ThemeLicense.theme_id)
    )
    return {theme_id: count for theme_id, count in rows}
