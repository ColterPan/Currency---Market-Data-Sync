"""Tests for the pure cross-rate math."""

import pytest

from fxsync.converter import convert, cross_rate
from fxsync.models import UnknownCurrencyError


def test_base_to_other_uses_stored_rate(sample_snapshot):
    assert convert(sample_snapshot, 100, "EUR", "USD") == pytest.approx(107.42)


def test_cross_rate_usd_to_sgd(sample_snapshot):
    # USD->SGD = (EUR->SGD) / (EUR->USD) = 1.3762 / 1.0742
    expected = 1.3762 / 1.0742
    assert cross_rate(sample_snapshot, "USD", "SGD") == pytest.approx(expected)


def test_round_trip_returns_original_amount(sample_snapshot):
    # Converting there and back must (mathematically) cancel out.
    there = convert(sample_snapshot, 250.0, "JPY", "SGD")
    back = convert(sample_snapshot, there, "SGD", "JPY")
    assert back == pytest.approx(250.0)


def test_same_currency_is_identity(sample_snapshot):
    assert convert(sample_snapshot, 42.5, "USD", "USD") == pytest.approx(42.5)


def test_lowercase_codes_are_accepted(sample_snapshot):
    assert cross_rate(sample_snapshot, "usd", "sgd") == pytest.approx(
        cross_rate(sample_snapshot, "USD", "SGD")
    )


def test_unknown_currency_raises_helpful_error(sample_snapshot):
    with pytest.raises(UnknownCurrencyError, match="XXX"):
        convert(sample_snapshot, 10, "XXX", "USD")


def test_negative_amount_is_rejected(sample_snapshot):
    with pytest.raises(ValueError):
        convert(sample_snapshot, -5, "USD", "SGD")
