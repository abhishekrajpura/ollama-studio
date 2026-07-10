"""Application settings endpoints (persisted in SQLite)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.schemas.models import AppSettings
from app.services import settings_service

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=AppSettings)
def get_settings(db: Session = Depends(get_db)) -> AppSettings:
    return settings_service.get_settings_row(db)


@router.put("", response_model=AppSettings)
def update_settings(body: AppSettings, db: Session = Depends(get_db)) -> AppSettings:
    return settings_service.save_settings(db, body)
