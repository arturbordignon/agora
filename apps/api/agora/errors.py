"""Domain errors.

Services raise these; the API layer turns them into JSON error responses with
a stable machine-readable ``code``. Services never import FastAPI.
"""

from __future__ import annotations


class DomainError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class Unauthenticated(DomainError):
    status_code = 401
    code = "unauthenticated"


class Forbidden(DomainError):
    status_code = 403
    code = "forbidden"


class StepUpRequired(DomainError):
    """The action needs a recent password + TOTP confirmation."""

    status_code = 403
    code = "step_up_required"


class NotFound(DomainError):
    status_code = 404
    code = "not_found"


class Conflict(DomainError):
    status_code = 409
    code = "conflict"


class InvalidTransition(DomainError):
    status_code = 409
    code = "invalid_transition"


class Unavailable(DomainError):
    status_code = 503
    code = "unavailable"
