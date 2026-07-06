"""Application configuration, loaded from environment variables / .env.

All settings have safe defaults so a fresh clone works with zero setup.
See `.env.example` at the repo root for the full list of options.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    """Typed view of everything the app can be configured with."""

    db_path: Path
    output_dir: Path
    base_currency: str
    log_level: str
    http_timeout: float
    http_retries: int


def load_config() -> Config:
    """Read configuration from a `.env` file (if present) and the environment.

    Environment variables always win over the defaults below, which keeps
    behaviour predictable: nothing is configured in more than one place.
    """
    load_dotenv()  # no-op if there is no .env file

    return Config(
        db_path=Path(os.getenv("FXSYNC_DB_PATH", "data/fx.db")),
        output_dir=Path(os.getenv("FXSYNC_OUTPUT_DIR", "output")),
        base_currency=os.getenv("FXSYNC_BASE_CURRENCY", "EUR").upper(),
        log_level=os.getenv("FXSYNC_LOG_LEVEL", "INFO").upper(),
        http_timeout=float(os.getenv("FXSYNC_HTTP_TIMEOUT", "10")),
        http_retries=int(os.getenv("FXSYNC_HTTP_RETRIES", "3")),
    )
