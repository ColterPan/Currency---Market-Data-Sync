"""HTTP client for the Frankfurter FX rates API (https://frankfurter.dev).

Frankfurter republishes the European Central Bank's daily reference rates:
free, no API key, ~30 major currencies. Rates are published on business
days only — on weekends "latest" returns Friday's rates, which is why the
dashboard reports data freshness instead of pretending rates are realtime.

This is the ONLY module that knows about Frankfurter's JSON shape. It
returns a neutral `RateSnapshot`, so switching providers (or adding a
commodities source later) means adding/replacing one module.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import requests

from .models import ApiError, RateSnapshot

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.frankfurter.dev/v1"


class FrankfurterClient:
    """Fetches the latest daily rates, with timeouts and simple retries."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 10.0,
        retries: int = 3,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.retries = max(1, retries)

    def fetch_latest(self, base_currency: str = "EUR") -> RateSnapshot:
        """Fetch the most recent published rates quoted against `base_currency`.

        Raises ApiError (never a raw requests exception) so callers have a
        single, typed failure mode to handle.
        """
        url = f"{self.base_url}/latest"
        params = {"base": base_currency}
        payload = self._get_json(url, params)

        # Validate the response shape before trusting it. A malformed body
        # should fail loudly here, not as a KeyError deep in the sync job.
        try:
            rate_date: str = payload["date"]
            base: str = payload["base"]
            rates: dict[str, float] = {
                code: float(value) for code, value in payload["rates"].items()
            }
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ApiError(f"Unexpected response shape from {url}: {exc}") from exc

        # The API omits the base currency from `rates` (EUR->EUR is trivially 1).
        # We store it explicitly so conversions and dropdowns include the base.
        rates[base] = 1.0

        snapshot = RateSnapshot(
            rate_date=rate_date,
            base=base,
            rates=rates,
            fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        logger.info(
            "Fetched %d rates for %s (base %s)", len(rates), rate_date, base
        )
        return snapshot

    def _get_json(self, url: str, params: dict[str, str]) -> dict:
        """GET with retries and exponential backoff; returns parsed JSON."""
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                response = requests.get(url, params=params, timeout=self.timeout)
                response.raise_for_status()
                return response.json()
            except requests.exceptions.JSONDecodeError as exc:
                # A 200 with a garbage body won't improve on retry — give up now.
                raise ApiError(f"Response from {url} was not valid JSON") from exc
            except requests.RequestException as exc:
                # Covers timeouts, connection failures, and HTTP 4xx/5xx.
                last_error = exc
                logger.warning(
                    "Attempt %d/%d failed for %s: %s",
                    attempt, self.retries, url, exc,
                )
                if attempt < self.retries:
                    time.sleep(2 ** (attempt - 1))  # 1s, 2s, 4s, ...
        raise ApiError(
            f"Failed to reach {url} after {self.retries} attempts: {last_error}"
        ) from last_error
