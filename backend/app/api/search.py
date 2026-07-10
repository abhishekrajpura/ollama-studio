"""Global search endpoint across chats, messages, documents, and OCR text."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.schemas.models import SearchResults
from app.services import search_service

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=SearchResults)
def global_search(q: str = "", db: Session = Depends(get_db)) -> SearchResults:
    return search_service.search(db, q)
