"""The daily sync job: fetch rates -> upsert into SQLite -> log a summary.

Also provides the offline `demo` mode, which seeds the database from a
bundled sample file so the whole app can be exercised with no network.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from .api_client import FrankfurterClient
from .config import Config
from .database import init_schema, upsert_snapshot
from .models import ApiError, RateSnapshot

logger = logging.getLogger(__name__)

# Repo root is two levels above this file (src/fxsync/sync.py -> repo root).
_REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_RATES_FILE = _REPO_ROOT / "sample_data" / "sample_rates.json"


def run_sync(config: Config) -> int:
    """Pull the latest rates from the API and store them. Returns rows written.

    Raises ApiError if the API is unreachable — the CLI turns that into a
    logged error and a nonzero exit code so schedulers notice failures.
    """
    init_schema(config.db_path)
    client = FrankfurterClient(
        timeout=config.http_timeout, retries=config.http_retries
    )
    snapshot = client.fetch_latest(config.base_currency)
    return upsert_snapshot(config.db_path, snapshot, source="frankfurter-api")


def run_demo(config: Config) -> int:
    """Seed the database from the bundled sample file (no network needed)."""
    init_schema(config.db_path)
    snapshot = load_sample_snapshot(SAMPLE_RATES_FILE)
    rows = upsert_snapshot(config.db_path, snapshot, source="sample-file")
    logger.info(
        "Demo data loaded. Try `python -m fxsync serve` to see the dashboard."
    )
    return rows


def load_sample_snapshot(path: Path) -> RateSnapshot:
    """Parse a Frankfurter-shaped JSON file into a RateSnapshot.

    `fetched_at` is set to now so the dashboard's freshness badge shows
    green after loading the demo data.
    """
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        rates = {code: float(v) for code, v in payload["rates"].items()}
        rates[payload["base"]] = 1.0  # same normalization as the API client
        return RateSnapshot(
            rate_date=payload["date"],
            base=payload["base"],
            rates=rates,
            fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
    except FileNotFoundError as exc:
        raise ApiError(f"Sample data file not found: {path}") from exc
    except (KeyError, ValueError, TypeError) as exc:
        raise ApiError(f"Sample data file {path} is malformed: {exc}") from exc
