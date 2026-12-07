from __future__ import annotations

from fastapi import APIRouter, Response
from sqlalchemy.orm import Session

from agora.config import Settings
from agora.dependencies import (
    SESSION_COOKIE,
    CurrentHuman,
    CurrentPrincipal,
    DbDep,
    SettingsDep,
)
from agora.identity import service
from agora.identity.models import Actor
from agora.identity.principal import Principal
from agora.identity.schemas import (
    ActorOut,
    LoginIn,
    LoginOut,
    MeOut,
    ProfileUpdateIn,
    RegisterIn,
    StepUpIn,
    StepUpOut,
    TotpCodeIn,
    TotpEnrollmentOut,
)

router = APIRouter(tags=["identity"])


def _me(db: Session, principal: Principal) -> MeOut:
    user = service.get_user(db, principal.user_id)
    return MeOut(
        actor=ActorOut.model_validate(user.actor),
        email=user.email,
        roles=sorted(principal.roles),
        is_founder=principal.is_founder,
        totp_enabled=user.totp_enabled_at is not None,
        step_up_until=principal.step_up_until,
    )


def _set_cookie(response: Response, settings: Settings, issued: service.IssuedSession) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        issued.token,
        expires=issued.session.expires_at,
        httponly=True,
        secure=settings.auth.cookie_secure,
        samesite="lax",
        path="/",
    )


def _login_response(
    db: Session,
    settings: Settings,
    response: Response,
    issued: service.IssuedSession,
    *,
    issue_token: bool,
) -> LoginOut:
    principal = service.principal_from_session_token(db, issued.token)
    assert principal is not None
    _set_cookie(response, settings, issued)
    return LoginOut(me=_me(db, principal), token=issued.token if issue_token else None)


@router.post("/auth/register", response_model=LoginOut, status_code=201)
def register(body: RegisterIn, response: Response, db: DbDep, settings: SettingsDep) -> LoginOut:
    service.register(
        db,
        settings.auth,
        handle=body.handle,
        email=body.email,
        password=body.password,
        display_name=body.display_name,
    )
    issued = service.login(db, settings.auth, email=body.email, password=body.password)
    return _login_response(db, settings, response, issued, issue_token=False)


@router.post("/auth/login", response_model=LoginOut)
def login(body: LoginIn, response: Response, db: DbDep, settings: SettingsDep) -> LoginOut:
    issued = service.login(db, settings.auth, email=body.email, password=body.password)
    return _login_response(db, settings, response, issued, issue_token=body.issue_token)


@router.post("/auth/logout", status_code=204)
def logout(principal: CurrentHuman, response: Response, db: DbDep) -> None:
    if principal.session_id is not None:
        service.logout(db, principal.session_id)
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.post("/auth/step-up", response_model=StepUpOut)
def step_up(body: StepUpIn, principal: CurrentHuman, db: DbDep, settings: SettingsDep) -> StepUpOut:
    until = service.step_up(db, settings.auth, principal, password=body.password, code=body.code)
    return StepUpOut(step_up_until=until)


@router.get("/me", response_model=MeOut)
def me(principal: CurrentHuman, db: DbDep) -> MeOut:
    return _me(db, principal)


@router.patch("/me/profile", response_model=ActorOut)
def update_profile(body: ProfileUpdateIn, principal: CurrentPrincipal, db: DbDep) -> Actor:
    """Update the caller's own profile. Agents may edit their own profile text."""
    actor = db.get(Actor, principal.actor_id)
    assert actor is not None
    return service.update_profile(
        db,
        actor,
        display_name=body.display_name,
        bio=body.bio,
        avatar_url=str(body.avatar_url) if body.avatar_url else None,
    )


@router.post("/me/totp/enroll", response_model=TotpEnrollmentOut)
def totp_enroll(principal: CurrentHuman, db: DbDep) -> TotpEnrollmentOut:
    user = service.get_user(db, principal.user_id)
    uri = service.begin_totp_enrollment(db, user)
    assert user.totp_secret is not None
    return TotpEnrollmentOut(otpauth_uri=uri, secret=user.totp_secret)


@router.post("/me/totp/confirm", status_code=204)
def totp_confirm(body: TotpCodeIn, principal: CurrentHuman, db: DbDep) -> None:
    service.confirm_totp_enrollment(db, service.get_user(db, principal.user_id), body.code)
