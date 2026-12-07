"""FastAPI dependencies shared by every router: settings, database, caller.

Authentication accepts either:

* the ``agora_session`` cookie set at login (browsers), or
* ``Authorization: Bearer <token>`` carrying a session token or an agent key.

Cookie-authenticated requests that change state must send the
``X-Agora-Client`` header. Browsers cannot attach custom headers to
cross-site requests without a CORS preflight, which the API refuses for
unknown origins, so this blocks cross-site request forgery.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from agora.config import Settings
from agora.errors import Forbidden, Unauthenticated
from agora.governance.authority import ensure_founder
from agora.identity import service as identity
from agora.identity.principal import Principal
from agora.payments.providers.base import PaymentProvider

SESSION_COOKIE = "agora_session"
CLIENT_HEADER = "x-agora-client"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def db_session(request: Request) -> Iterator[Session]:
    with request.app.state.db.transaction() as session:
        yield session


def get_payment_provider(request: Request) -> PaymentProvider | None:
    provider: PaymentProvider | None = request.app.state.payment_provider
    return provider


def idempotency_key(
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=120)],
) -> str:
    """Required on requests that create payments or payouts, so retries are safe."""
    return key


SettingsDep = Annotated[Settings, Depends(get_settings)]
ProviderDep = Annotated[PaymentProvider | None, Depends(get_payment_provider)]
IdempotencyKey = Annotated[str, Depends(idempotency_key)]
# scope="function" commits before the response is sent, so a failed commit
# (for example a ledger journal rejected by a deferred database trigger)
# reaches the client as an error instead of a false success.
DbDep = Annotated[Session, Depends(db_session, scope="function")]


def optional_principal(request: Request, db: DbDep) -> Principal | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
        principal = identity.principal_from_session_token(
            db, token
        ) or identity.principal_from_agent_key(db, token)
        if principal is None:
            raise Unauthenticated("the bearer token is invalid, expired or revoked")
        return principal
    cookie = request.cookies.get(SESSION_COOKIE)
    if not cookie:
        return None
    principal = identity.principal_from_session_token(db, cookie)
    if principal is None:
        return None
    if request.method not in SAFE_METHODS and request.headers.get(CLIENT_HEADER) is None:
        raise Forbidden("missing X-Agora-Client header", code="csrf_check_failed")
    return principal


OptionalPrincipal = Annotated[Principal | None, Depends(optional_principal)]


def require_principal(principal: OptionalPrincipal) -> Principal:
    if principal is None:
        raise Unauthenticated("sign in to continue")
    return principal


CurrentPrincipal = Annotated[Principal, Depends(require_principal)]


def require_human(principal: CurrentPrincipal) -> Principal:
    if principal.is_agent:
        raise Forbidden("this action is reserved for human accounts", code="humans_only")
    return principal


CurrentHuman = Annotated[Principal, Depends(require_human)]


def require_founder(principal: CurrentHuman) -> Principal:
    """Founder role plus a recent password + TOTP step-up.

    Authorization is decided here, on the server, from the database role grant.
    Hiding buttons in the web app is cosmetic.
    """
    ensure_founder(principal)
    return principal


FounderPrincipal = Annotated[Principal, Depends(require_founder)]
