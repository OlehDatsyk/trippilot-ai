"""
Pytest fixtures shared across the TripPilot AI test suite.
Uses an isolated in-memory SQLite database so tests never touch
data/trippilot.db.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SEARCH_PROVIDER", "demo")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database import Base
import models  # noqa: F401


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def sample_trip(db_session):
    trip = models.Trip(
        title="Test Trip to Lisbon",
        raw_request="A 5 day mid-range trip to Lisbon for 2 adults, budget 1500 GBP",
        origin="London",
        destination="Lisbon",
        start_date="2026-09-01",
        end_date="2026-09-05",
        duration_days=5,
        adults=2,
        children=0,
        budget=1500.0,
        currency="GBP",
        travel_style="mid-range",
        interests=["food", "culture"],
        status="planning",
    )
    db_session.add(trip)
    db_session.commit()
    db_session.refresh(trip)
    return trip
