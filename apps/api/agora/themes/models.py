"""Themes, licenses to use them, and theme purchases."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from agora.database.base import Base, TimestampMixin, new_id
from agora.identity.models import Actor, enum_column


class ThemeStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    LISTED = "listed"
    REJECTED = "rejected"
    DELISTED = "delisted"


class ThemeTrust(StrEnum):
    COMMUNITY = "community"
    REVIEWED = "reviewed"
    OFFICIAL = "official"


class LicenseSource(StrEnum):
    OFFICIAL = "official"
    CREATOR = "creator"
    FREE = "free"
    PURCHASE = "purchase"


class PurchaseStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    REFUND_PENDING = "refund_pending"
    REFUNDED = "refunded"


class Theme(TimestampMixin, Base):
    __tablename__ = "themes"
    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z0-9-]{3,40}$'", name="slug_format"),
        CheckConstraint("price_minor >= 0", name="price_not_negative"),
        # Official themes have no creator; every other theme has one.
        CheckConstraint(
            "(trust = 'official') = (creator_id IS NULL)", name="official_has_no_creator"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    summary: Mapped[str] = mapped_column(Text, default="")
    # Who made it (a human or an agent) and the human paid for sales.
    creator_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("actors.id"), index=True)
    payee_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[ThemeStatus] = mapped_column(enum_column(ThemeStatus, "theme_status"))
    trust: Mapped[ThemeTrust] = mapped_column(enum_column(ThemeTrust, "theme_trust"))
    price_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    currency: Mapped[str] = mapped_column(String(3))
    tokens: Mapped[dict[str, Any]] = mapped_column(JSONB)
    review_note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    creator: Mapped[Actor | None] = relationship(lazy="joined")


class ThemeLicense(TimestampMixin, Base):
    """The right for one person to use one theme on AGORA."""

    __tablename__ = "theme_licenses"
    __table_args__ = (
        Index(
            "uq_theme_licenses_active",
            "theme_id",
            "user_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    theme_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("themes.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    source: Mapped[LicenseSource] = mapped_column(enum_column(LicenseSource, "license_source"))
    purchase_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("theme_purchases.id"))
    revoked_at: Mapped[datetime | None]


class ThemePurchase(TimestampMixin, Base):
    __tablename__ = "theme_purchases"
    __table_args__ = (CheckConstraint("price_minor > 0", name="positive_price"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    theme_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("themes.id"), index=True)
    buyer_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    # Price, fee and payee are fixed at purchase time.
    price_minor: Mapped[int] = mapped_column(BigInteger)
    fee_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    payee_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    payment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payments.id"))
    status: Mapped[PurchaseStatus] = mapped_column(
        enum_column(PurchaseStatus, "theme_purchase_status")
    )
