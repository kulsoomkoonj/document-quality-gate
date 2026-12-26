from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.config import get_settings
from app.db import get_session
from app.deps import client_ip, get_current_user, require_csrf
from app.models import RefreshToken, User
from app.rate_limit import limiter
from app.schemas import LoginRequest, UserOut
from app.security import (
    clear_auth_cookies,
    create_access_token,
    hash_token,
    new_refresh_token,
    set_auth_cookies,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _issue_session(session: Session, response: Response, user: User, request: Request) -> None:
    settings = get_settings()
    access = create_access_token(user.id, user.username, user.role, settings)
    refresh = new_refresh_token()
    record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(refresh),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=settings.jwt_refresh_ttl_seconds),
        user_agent=(request.headers.get("user-agent") or "")[:255],
        ip_address=client_ip(request),
    )
    session.add(record)
    session.commit()
    set_auth_cookies(response, access, refresh, settings)


@router.post("/login", response_model=UserOut)
@limiter.limit(lambda: get_settings().login_rate_limit)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
    _: None = Depends(require_csrf),
) -> User:
    user = session.query(User).filter(User.username == payload.username).one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        record_audit(
            session,
            action="auth.login_failed",
            resource_type="user",
            resource_id=payload.username,
            details={"username": payload.username},
            ip_address=client_ip(request),
        )
        session.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    _issue_session(session, response, user, request)
    record_audit(
        session,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        actor_id=user.id,
        ip_address=client_ip(request),
    )
    session.commit()
    return user


@router.post("/refresh", response_model=UserOut)
def refresh(
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
    _: None = Depends(require_csrf),
) -> User:
    settings = get_settings()
    raw = request.cookies.get(settings.refresh_cookie_name)
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token")
    token_hash = hash_token(raw)
    stored = session.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).one_or_none()
    now = datetime.now(timezone.utc)
    if stored is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    if stored.revoked_at is not None:
        session.query(RefreshToken).filter(
            RefreshToken.user_id == stored.user_id, RefreshToken.revoked_at.is_(None)
        ).update({"revoked_at": now})
        session.commit()
        clear_auth_cookies(response, settings)
        record_audit(
            session,
            action="auth.refresh_reuse",
            resource_type="user",
            resource_id=str(stored.user_id),
            actor_id=stored.user_id,
            ip_address=client_ip(request),
        )
        session.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected")
    expires_at = stored.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        stored.revoked_at = now
        session.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")
    user = session.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    new_raw = new_refresh_token()
    replacement = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(new_raw),
        expires_at=now + timedelta(seconds=settings.jwt_refresh_ttl_seconds),
        user_agent=(request.headers.get("user-agent") or "")[:255],
        ip_address=client_ip(request),
    )
    session.add(replacement)
    session.flush()
    stored.revoked_at = now
    stored.replaced_by_id = replacement.id
    session.commit()
    access = create_access_token(user.id, user.username, user.role, settings)
    set_auth_cookies(response, access, new_raw, settings)
    record_audit(
        session,
        action="auth.refresh",
        resource_type="user",
        resource_id=str(user.id),
        actor_id=user.id,
        ip_address=client_ip(request),
    )
    session.commit()
    return user


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
    _: None = Depends(require_csrf),
) -> dict[str, str]:
    settings = get_settings()
    raw = request.cookies.get(settings.refresh_cookie_name)
    actor_id = None
    if raw:
        stored = session.query(RefreshToken).filter(RefreshToken.token_hash == hash_token(raw)).one_or_none()
        if stored is not None and stored.revoked_at is None:
            stored.revoked_at = datetime.now(timezone.utc)
            actor_id = stored.user_id
    record_audit(
        session,
        action="auth.logout",
        resource_type="user",
        resource_id=str(actor_id) if actor_id else None,
        actor_id=actor_id,
        ip_address=client_ip(request),
    )
    session.commit()
    clear_auth_cookies(response, settings)
    return {"status": "ok"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user
