"""Shared data structures and error types.

Every other module speaks in terms of these classes, so the rest of the
codebase never depends on the shape of any particular API's JSON.
Swapping the rate provider only requires producing a `RateSnapshot`.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class FxSyncError(Exception):
    """Base class for all errors this application raises on purpose."""


class ApiError(FxSyncError):
    """The rate API could not be reached or returned an unusable response."""


class DataNotFoundError(FxSyncError):
    """The database has no rates yet (e.g. `sync` was never run)."""


class UnknownCurrencyError(FxSyncError):
    """A conversion was requested for a currency we have no rate for."""


@dataclass(frozen=True)
class RateSnapshot:
    """One day's worth of FX rates, all quoted against a single base currency.

    Attributes:
        rate_date:  The date the rates apply to, "YYYY-MM-DD" (as published
                    by the source — ECB rates are business days only).
        base:       ISO 4217 code the rates are quoted against, e.g. "EUR".
        rates:      Mapping of currency code -> units of that currency per
                    1 unit of base. Always includes the base itself at 1.0.
        fetched_at: UTC timestamp (ISO 8601) of when we retrieved the data.
                    This is what "freshness" is measured from.
    """

    rate_date: str
    base: str
    rates: dict[str, float] = field(default_factory=dict)
    fetched_at: str = ""
