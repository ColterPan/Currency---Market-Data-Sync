"""Tests for the Frankfurter client, with HTTP mocked via `responses`.

No real network calls happen here — each test declares exactly what the
"API" returns and asserts how the client behaves.
"""

import pytest
import responses

from fxsync.api_client import DEFAULT_BASE_URL, FrankfurterClient
from fxsync.models import ApiError

LATEST_URL = f"{DEFAULT_BASE_URL}/latest"

GOOD_PAYLOAD = {
    "amount": 1.0,
    "base": "EUR",
    "date": "2026-07-03",
    "rates": {"USD": 1.0742, "SGD": 1.3762},
}


@responses.activate
def test_fetch_latest_parses_response():
    responses.get(LATEST_URL, json=GOOD_PAYLOAD, status=200)

    snapshot = FrankfurterClient(retries=1).fetch_latest("EUR")

    assert snapshot.rate_date == "2026-07-03"
    assert snapshot.base == "EUR"
    assert snapshot.rates["USD"] == pytest.approx(1.0742)
    assert snapshot.fetched_at  # timestamp was stamped


@responses.activate
def test_base_currency_is_added_at_one():
    """The API omits the base from `rates`; the client must add it back."""
    responses.get(LATEST_URL, json=GOOD_PAYLOAD, status=200)

    snapshot = FrankfurterClient(retries=1).fetch_latest("EUR")

    assert snapshot.rates["EUR"] == 1.0


@responses.activate
def test_http_error_raises_api_error():
    responses.get(LATEST_URL, json={"message": "boom"}, status=500)

    with pytest.raises(ApiError, match="after 1 attempts"):
        FrankfurterClient(retries=1).fetch_latest("EUR")


@responses.activate
def test_malformed_json_body_raises_api_error():
    responses.get(LATEST_URL, body="<html>not json</html>", status=200)

    with pytest.raises(ApiError, match="not valid JSON"):
        FrankfurterClient(retries=1).fetch_latest("EUR")


@responses.activate
def test_missing_fields_raise_api_error():
    responses.get(LATEST_URL, json={"unexpected": "shape"}, status=200)

    with pytest.raises(ApiError, match="Unexpected response shape"):
        FrankfurterClient(retries=1).fetch_latest("EUR")


@responses.activate
def test_retries_then_succeeds():
    """First attempt fails with a 503, second returns good data."""
    responses.get(LATEST_URL, json={}, status=503)
    responses.get(LATEST_URL, json=GOOD_PAYLOAD, status=200)

    snapshot = FrankfurterClient(retries=2).fetch_latest("EUR")

    assert snapshot.rate_date == "2026-07-03"
    assert len(responses.calls) == 2
