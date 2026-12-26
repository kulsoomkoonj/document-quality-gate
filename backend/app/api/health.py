from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.db import get_session
from app.schemas import HealthOut

router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthOut)
def health(session: Session = Depends(get_session)) -> HealthOut:
    session.execute(text("SELECT 1"))
    return HealthOut(status="ok", database="ok", version=__version__)
