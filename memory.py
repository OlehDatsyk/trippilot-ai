"""
TripPilot AI - Lightweight Memory / Preferences
===================================================
Stores small, non-sensitive user preferences (preferred budget, favourite
destinations, travel style, favourite activities, preferred airlines,
accommodation type, currency, pace) as simple key/value rows. This is
intentionally minimal - TripPilot AI is a single-user demo app, not a
multi-tenant identity system.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

import models

DEFAULT_PREFERENCES: dict[str, str] = {
    "preferred_provider": "",
    "preferred_currency": "GBP",
    "preferred_travel_style": "mid-range",
    "preferred_pace": "moderate",
    "favourite_destinations": "",
    "favourite_activities": "",
    "preferred_accommodation_type": "hotel",
    "preferred_airlines": "",
    "default_budget": "",
}


def get_all(db: Session) -> dict[str, str]:
    prefs = {row.key: row.value for row in db.query(models.UserPreference).all()}
    merged = dict(DEFAULT_PREFERENCES)
    merged.update(prefs)
    return merged


def get(db: Session, key: str, default: str = "") -> str:
    row = db.get(models.UserPreference, key)
    if row is not None:
        return row.value
    return DEFAULT_PREFERENCES.get(key, default)


def set_many(db: Session, values: dict[str, Any]) -> dict[str, str]:
    for key, value in values.items():
        if value is None:
            continue
        row = db.get(models.UserPreference, key)
        str_value = str(value)
        if row is None:
            row = models.UserPreference(key=key, value=str_value)
            db.add(row)
        else:
            row.value = str_value
    db.commit()
    return get_all(db)


def clear_all(db: Session) -> None:
    db.query(models.UserPreference).delete()
    db.commit()
