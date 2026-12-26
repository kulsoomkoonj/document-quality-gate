from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.db import get_session
from app.deps import client_ip, require_csrf, require_min_role, require_roles
from app.models import ThresholdProfile, User
from app.schemas import ThresholdProfileOut, ThresholdProfileUpdate
from app.vision.thresholds import DEFAULT_THRESHOLDS, merge_thresholds

router = APIRouter(prefix="/api/threshold-profiles", tags=["thresholds"])

REQUIRED_METRICS = set(DEFAULT_THRESHOLDS)


@router.get("", response_model=list[ThresholdProfileOut])
def list_profiles(
    session: Session = Depends(get_session),
    _: User = Depends(require_min_role("operator")),
) -> list[ThresholdProfile]:
    return session.query(ThresholdProfile).order_by(ThresholdProfile.name, ThresholdProfile.version.desc()).all()


@router.put("/{profile_id}", response_model=ThresholdProfileOut)
def update_profile(
    profile_id: uuid.UUID,
    payload: ThresholdProfileUpdate,
    request: Request,
    session: Session = Depends(get_session),
    user: User = Depends(require_roles("admin")),
    _: None = Depends(require_csrf),
) -> ThresholdProfile:
    current = session.get(ThresholdProfile, profile_id)
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Threshold profile not found")
    incoming = payload.thresholds
    if not isinstance(incoming, dict) or not REQUIRED_METRICS.issubset(incoming):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"thresholds must include metrics: {sorted(REQUIRED_METRICS)}",
        )
    merged = merge_thresholds(incoming)
    session.query(ThresholdProfile).filter(ThresholdProfile.name == current.name).update({"is_active": False})
    next_version = (
        session.query(ThresholdProfile)
        .filter(ThresholdProfile.name == current.name)
        .order_by(ThresholdProfile.version.desc())
        .first()
    )
    version = (next_version.version if next_version else current.version) + 1
    created = ThresholdProfile(
        name=payload.name or current.name,
        version=version,
        is_active=True,
        thresholds=merged,
        created_by_id=user.id,
        updated_at=datetime.now(timezone.utc),
    )
    session.add(created)
    session.flush()
    record_audit(
        session,
        action="threshold.update",
        resource_type="threshold_profile",
        resource_id=str(created.id),
        actor_id=user.id,
        details={
            "previous_id": str(current.id),
            "previous_version": current.version,
            "new_version": created.version,
            "thresholds": merged,
        },
        ip_address=client_ip(request),
    )
    session.commit()
    session.refresh(created)
    return created
