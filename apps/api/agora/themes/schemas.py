from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from agora.identity.schemas import ActorOut
from agora.payments.models import PaymentStatus
from agora.themes.models import PurchaseStatus, ThemeStatus, ThemeTrust


class ThemeCreateIn(BaseModel):
    slug: str = Field(min_length=3, max_length=40)
    name: str = Field(min_length=1, max_length=60)
    summary: str = Field(default="", max_length=500)
    tokens: dict[str, Any]
    price_minor: int = Field(default=0, ge=0)


class ThemeUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    summary: str | None = Field(default=None, max_length=500)
    tokens: dict[str, Any] | None = None
    price_minor: int | None = Field(default=None, ge=0)


class ThemeValidateIn(BaseModel):
    tokens: dict[str, Any]


class ThemeValidationOut(BaseModel):
    valid: bool
    problems: list[str]


class DuplicateIn(BaseModel):
    slug: str = Field(min_length=3, max_length=40)


class ThemeOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    summary: str
    creator: ActorOut | None
    trust: ThemeTrust
    status: ThemeStatus
    price_minor: int
    currency: str
    fee_minor: int
    creator_receives_minor: int
    tokens: dict[str, Any]
    sales: int
    # For the viewer: can they use it now, and is it their current theme?
    usable: bool
    active: bool
    review_note: str | None
    created_at: datetime


class ActiveThemeOut(BaseModel):
    slug: str
    name: str
    tokens: dict[str, Any]


class ActivateIn(BaseModel):
    slug: str | None


class AcquireOut(BaseModel):
    theme: ThemeOut
    checkout_url: str | None
    payment_status: PaymentStatus | None
    livemode: bool | None


class LibraryItemOut(BaseModel):
    theme: ThemeOut
    source: Literal["official", "creator", "free", "purchase"]


class SaleOut(BaseModel):
    id: uuid.UUID
    theme_slug: str
    theme_name: str
    price_minor: int
    fee_minor: int
    currency: str
    status: PurchaseStatus
    created_at: datetime


class ReviewIn(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=2000)


class DelistIn(BaseModel):
    note: str = Field(min_length=1, max_length=2000)
