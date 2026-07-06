"""SQLite persistence layer.

Deliberately uses the standard-library `sqlite3` module with parameterized
queries instead of an ORM — the goal is to show the actual SQL, especially
the UPSERT (`INSERT ... ON CONFLICT ... DO UPDATE`) that makes the daily
sync idempotent: running it twice for the same day updates rows in place
instead of creating duplicates.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .models import DataNotFoundError, RateSnapshot

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS rates (
    rate_date  TEXT NOT NULL,             -- date the rate applies to (YYYY-MM-DD)
    base       TEXT NOT NULL,             -- currency the rate is quoted against
    currency   TEXT NOT NULL,             -- currency being priced
    rate       REAL NOT NULL,             -- units of `currency` per 1 unit of `base`
    fetched_at TEXT NOT NULL,             -- UTC ISO timestamp of retrieval
    PRIMARY KEY (rate_date, base, currency)
);

CREATE TABLE IF NOT EXISTS sync_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ran_at     TEXT NOT NULL,             -- UTC ISO timestamp of the sync run
    source     TEXT NOT NULL,             -- where the data came from (api / sample file)
    rate_date  TEXT NOT NULL,
    row_count  INTEGER NOT NULL,
    status     TEXT NOT NULL              -- 'success' or 'failure'
);
"""

_UPSERT = """
INSERT INTO rates (rate_date, base, currency, rate, fetched_at)
VALUES (?, ?, ?, ?, ?)
ON CONFLICT (rate_date, base, currency)
DO UPDATE SET rate = excluded.rate, fetched_at = excluded.fetched_at
"""


@contextmanager
def _connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(db_path: Path) -> None:
    """Create tables if they don't exist. Safe to call on every run."""
    with _connect(db_path) as conn:
        conn.executescript(_SCHEMA)
    logger.debug("Schema ensured at %s", db_path)


def upsert_snapshot(db_path: Path, snapshot: RateSnapshot, source: str) -> int:
    """Write a day's rates into the database, updating rows that already exist.

    Returns the number of currency rows written. Also records the run in
    `sync_log`, which powers the freshness indicator on the dashboard.
    """
    rows = [
        (snapshot.rate_date, snapshot.base, currency, rate, snapshot.fetched_at)
        for currency, rate in sorted(snapshot.rates.items())
    ]
    with _connect(db_path) as conn:
        conn.executemany(_UPSERT, rows)
        conn.execute(
            "INSERT INTO sync_log (ran_at, source, rate_date, row_count, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (snapshot.fetched_at, source, snapshot.rate_date, len(rows), "success"),
        )
    logger.info(
        "Upserted %d rates for %s (base %s) from %s",
        len(rows), snapshot.rate_date, snapshot.base, source,
    )
    return len(rows)


def get_latest_snapshot(db_path: Path) -> RateSnapshot:
    """Return the most recent day's rates, reassembled as a RateSnapshot.

    Raises DataNotFoundError if the database is empty — callers turn this
    into a friendly "run sync first" message rather than a traceback.
    """
    _NO_DATA = DataNotFoundError(
        "No rates in the database yet. Run `python -m fxsync sync` "
        "(or `demo` for offline sample data) first."
    )
    with _connect(db_path) as conn:
        try:
            row = conn.execute("SELECT MAX(rate_date) FROM rates").fetchone()
        except sqlite3.OperationalError as exc:
            # The database file exists but was never initialized — treat it
            # the same as "no data yet", not as a crash.
            raise _NO_DATA from exc
        latest_date = row[0] if row else None
        if latest_date is None:
            raise _NO_DATA

        cursor = conn.execute(
            "SELECT base, currency, rate, fetched_at FROM rates "
            "WHERE rate_date = ? ORDER BY currency",
            (latest_date,),
        )
        rates: dict[str, float] = {}
        base = ""
        fetched_at = ""
        for base, currency, rate, fetched_at in cursor:
            rates[currency] = rate

    return RateSnapshot(
        rate_date=latest_date, base=base, rates=rates, fetched_at=fetched_at
    )


def get_last_sync(db_path: Path) -> dict[str, str] | None:
    """Return metadata about the most recent successful sync, or None."""
    with _connect(db_path) as conn:
        try:
            row = conn.execute(
                "SELECT ran_at, source, rate_date, row_count FROM sync_log "
                "WHERE status = 'success' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        except sqlite3.OperationalError:
            return None  # uninitialized database — no syncs have happened
    if row is None:
        return None
    return {
        "ran_at": row[0],
        "source": row[1],
        "rate_date": row[2],
        "row_count": str(row[3]),
    }
