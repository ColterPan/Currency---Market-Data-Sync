"""Tests for the sync/demo orchestration using the bundled sample file."""

import json

import pytest

from fxsync.models import ApiError
from fxsync.sync import SAMPLE_RATES_FILE, load_sample_snapshot, run_demo


def test_bundled_sample_file_is_valid():
    """The repo's own sample data must always load — it powers the demo."""
    snapshot = load_sample_snapshot(SAMPLE_RATES_FILE)
    assert snapshot.base == "EUR"
    assert snapshot.rates["EUR"] == 1.0  # base injected at 1.0
    assert len(snapshot.rates) > 10


def test_run_demo_seeds_database(test_config):
    rows = run_demo(test_config)
    assert rows > 10
    assert test_config.db_path.exists()


def test_missing_sample_file_raises_api_error(tmp_path):
    with pytest.raises(ApiError, match="not found"):
        load_sample_snapshot(tmp_path / "nope.json")


def test_malformed_sample_file_raises_api_error(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"wrong": "shape"}), encoding="utf-8")
    with pytest.raises(ApiError, match="malformed"):
        load_sample_snapshot(bad)
