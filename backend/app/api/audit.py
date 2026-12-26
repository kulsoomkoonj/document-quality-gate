from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_session
from app.deps import require_roles
from app.models import AuditEvent, User
from app.schemas import AuditEventOut

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("", response_model=list[AuditEventOut])
def list_audit(
    limit: int = Query(100, ge=1, le=500),
    session: Session = Depends(get_session),
    _: User = Depends(require_roles("reviewer", "admin")),
) -> list[AuditEventOut]:
    events = session.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit).all()
    actor_ids = {event.actor_id for event in events if event.actor_id}
    users = {}
    if actor_ids:
        users = {user.id: user.username for user in session.query(User).filter(User.id.in_(actor_ids)).all()}
    return [
        AuditEventOut(
            id=event.id,
            actor_id=event.actor_id,
            actor_username=users.get(event.actor_id) if event.actor_id else None,
            action=event.action,
            resource_type=event.resource_type,
            resource_id=event.resource_id,
            details=event.details,
            ip_address=event.ip_address,
            created_at=event.created_at,
        )
        for event in events
    ]
