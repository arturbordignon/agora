from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from agora.audit.models import AuditEvent
from agora.identity.principal import Principal
from agora.observability import request_id_var


def record(
    db: Session,
    *,
    action: str,
    target_type: str,
    target_id: object,
    principal: Principal | None = None,
    actor_label: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append an audit event in the caller's transaction.

    Because it shares the transaction, the event exists exactly when the
    action it describes was committed.
    """
    event = AuditEvent(
        actor_id=principal.actor_id if principal else None,
        actor_label=actor_label or (str(principal.actor_id) if principal else "system"),
        via=principal.via if principal else "system",
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        details=details or {},
        request_id=request_id_var.get(),
    )
    db.add(event)
    db.flush()
    return event


def list_events(
    db: Session, *, limit: int = 50, before_id: int | None = None, action: str | None = None
) -> list[AuditEvent]:
    query = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if before_id is not None:
        query = query.where(AuditEvent.id < before_id)
    if action:
        query = query.where(AuditEvent.action == action)
    return list(db.scalars(query))
