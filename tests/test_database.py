"""Tests for the SQLite layer — upsert idempotency is the core behaviour."""

import sqlite3
from dataclasses import replace

import pytest

from fxsync.database import (
    get_last_sync,
    get_latest_snapshot,
    upsert_snapshot,
)
from fxsync.models import DataNotFoundError


def test_upsert_then_read_back(db_path, sample_snapshot):
    written = upsert_snapshot(db_path, sample_snapshot, source="test")
    assert written == len(sample_snapshot.rates)

    loaded = get_latest_snapshot(db_path)
    assert loaded.rate_date == sample_snapshot.rate_date
    assert loaded.base == "EUR"
    assert loaded.rates == pytest.approx(sample_snapshot.rates)


def test_upsert_is_idempotent(db_path, sample_snapshot):
    """Running the same sync twice must not create duplicate rows."""
    upsert_snapshot(db_path, sample_snapshot, source="test")
    upsert_snapshot(db_path, sample_snapshot, source="test")

    with sqlite3.connect(db_path) as conn:
        (count,) = conn.execute("SELECT COUNT(*) FROM rates").fetchone()
    assert count == len(sample_snapshot.rates)


def test_upsert_updates_rate_in_place(db_path, sample_snapshot):
    """A re-sync with a corrected rate should overwrite, not duplicate."""
    upsert_snapshot(db_path, sample_snapshot, source="test")
    corrected = replace(
        sample_snapshot, rates={**sample_snapshot.rates, "USD": 1.1111}
    )
    upsert_snapshot(db_path, corrected, source="test")

    loaded = get_latest_snapshot(db_path)
    assert loaded.rates["USD"] == pytest.approx(1.1111)


def test_latest_snapshot_picks_newest_date(db_path, sample_snapshot):
    old = replace(sample_snapshot, rate_date="2026-07-02")
    upsert_snapshot(db_path, old, source="test")
    upsert_snapshot(db_path, sample_snapshot, source="test")

    assert get_latest_snapshot(db_path).rate_date == "2026-07-03"


def test_empty_db_raises_data_not_found(db_path):
    with pytest.raises(DataNotFoundError, match="sync"):
        get_latest_snapshot(db_path)


def test_uninitialized_db_raises_data_not_found(tmp_path):
    """A DB file with no tables at all must give the friendly error too,
    not a raw sqlite3.OperationalError (regression test)."""
    fresh = tmp_path / "never_initialized.db"
    with pytest.raises(DataNotFoundError, match="sync"):
        get_latest_snapshot(fresh)
    assert get_last_sync(fresh) is None


def test_sync_log_records_run(db_path, sample_snapshot):
    assert get_last_sync(db_path) is None
    upsert_snapshot(db_path, sample_snapshot, source="test-source")
    last = get_last_sync(db_path)
    assert last is not None
    assert last["source"] == "test-source"
    assert last["rate_date"] == sample_snapshot.rate_date
