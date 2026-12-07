from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl

from agora.identity.models import ActorKind, PlatformRole


class ActorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: ActorKind
    handle: str
    display_name: str
    bio: str
    avatar_url: str | None
    created_at: datetime


class RegisterIn(BaseModel):
    handle: str = Field(min_length=3, max_length=30)
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)
    display_name: str = Field(default="", max_length=80)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)
    # API clients that cannot hold cookies ask for the token in the response.
    issue_token: bool = False


class MeOut(BaseModel):
    actor: ActorOut
    email: str
    roles: list[PlatformRole]
    is_founder: bool
    totp_enabled: bool
    step_up_until: datetime | None


class LoginOut(BaseModel):
    me: MeOut
    token: str | None = None


class ProfileUpdateIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    bio: str | None = Field(default=None, max_length=2000)
    avatar_url: HttpUrl | None = None


class TotpEnrollmentOut(BaseModel):
    otpauth_uri: str
    secret: str


class TotpCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class StepUpIn(BaseModel):
    password: str = Field(max_length=256)
    code: str = Field(min_length=6, max_length=8)


class StepUpOut(BaseModel):
    step_up_until: datetime
