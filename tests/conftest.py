"""Shared pytest fixtures: a temp database and canned rate data.

No test here touches the network or the real data/ directory — everything
runs against a throwaway SQLite file under pytest's tmp_path.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from fxsync.config import Config
from fxsync.database import init_schema, upsert_snapshot
from fxsync.models import RateSnapshot


@pytest.fixture
def sample_snapshot() -> RateSnapshot:
    """A small, hand-checkable set of EUR-based rates."""
    return RateSnapshot(
        rate_date="2026-07-03",
        base="EUR",
        rates={"EUR": 1.0, "USD": 1.0742, "SGD": 1.3762, "JPY": 169.28},
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """An initialized but empty temp database."""
    path = tmp_path / "test.db"
    init_schema(path)
    return path


@pytest.fixture
def seeded_db(db_path: Path, sample_snapshot: RateSnapshot) -> Path:
    """A temp database preloaded with the sample snapshot."""
    upsert_snapshot(db_path, sample_snapshot, source="test")
    return db_path


@pytest.fixture
def test_config(db_path: Path, tmp_path: Path) -> Config:
    """A Config pointing every path at the temp directory."""
    return Config(
        db_path=db_path,
        output_dir=tmp_path / "output",
        base_currency="EUR",
        log_level="WARNING",
        http_timeout=5.0,
        http_retries=1,
    )
