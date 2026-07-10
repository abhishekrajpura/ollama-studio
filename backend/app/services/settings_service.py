"""
Persistence for application settings.

Settings live as a single JSON blob in the `settings` table (id='global').
Defaults come from the `AppSettings` schema so the app is usable immediately.
"""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from app.database.models import Setting
from app.schemas.models import AppSettings


def get_settings_row(db: Session) -> AppSettings:
    row = db.get(Setting, "global")
    if row is None or not row.data:
        return AppSettings()
    try:
        return AppSettings(**json.loads(row.data))
    except (json.JSONDecodeError, TypeError, ValueError):
        return AppSettings()


def save_settings(db: Session, settings: AppSettings) -> AppSettings:
    row = db.get(Setting, "global")
    payload = json.dumps(settings.model_dump())
    if row is None:
        row = Setting(id="global", data=payload)
        db.add(row)
    else:
        row.data = payload
    db.commit()
    return settings
