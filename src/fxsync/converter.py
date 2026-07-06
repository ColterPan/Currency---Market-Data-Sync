"""Pure cross-rate math. No I/O, no state — the easiest code here to test.

We store every rate against one base currency (EUR). Any-to-any conversion
falls out of two divisions instead of storing an N x N matrix of pairs:

    rate(A -> B) = rate(base -> B) / rate(base -> A)

Example with EUR base: USD->SGD = (EUR->SGD) / (EUR->USD).
"""

from __future__ import annotations

from .models import RateSnapshot, UnknownCurrencyError


def cross_rate(snapshot: RateSnapshot, from_currency: str, to_currency: str) -> float:
    """Return how many units of `to_currency` one unit of `from_currency` buys."""
    from_currency = from_currency.upper()
    to_currency = to_currency.upper()

    for code in (from_currency, to_currency):
        if code not in snapshot.rates:
            raise UnknownCurrencyError(
                f"No rate available for '{code}'. "
                f"Known currencies: {', '.join(sorted(snapshot.rates))}"
            )

    return snapshot.rates[to_currency] / snapshot.rates[from_currency]


def convert(
    snapshot: RateSnapshot, amount: float, from_currency: str, to_currency: str
) -> float:
    """Convert `amount` of `from_currency` into `to_currency`."""
    if amount < 0:
        raise ValueError("Amount must not be negative")
    return amount * cross_rate(snapshot, from_currency, to_currency)
