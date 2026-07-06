"""Tests for the Flask dashboard and its JSON API, via the test client."""

import pytest

from fxsync.webapp import create_app


@pytest.fixture
def client(test_config, seeded_db):
    # seeded_db and test_config share the same tmp db_path fixture,
    # so the app under test sees the seeded data.
    app = create_app(test_config)
    app.testing = True
    return app.test_client()


@pytest.fixture
def empty_client(test_config):
    app = create_app(test_config)
    app.testing = True
    return app.test_client()


def test_dashboard_renders_rates(client):
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "FX Rates Dashboard" in html
    assert "USD" in html
    assert "Updated" in html  # freshness badge present


def test_dashboard_empty_state_is_friendly(empty_client):
    resp = empty_client.get("/")
    assert resp.status_code == 200
    assert "No data yet" in resp.get_data(as_text=True)


def test_api_rates_returns_snapshot(client):
    resp = client.get("/api/rates")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["base"] == "EUR"
    assert data["rates"]["USD"] == pytest.approx(1.0742)


def test_api_convert_cross_rate(client):
    resp = client.get("/api/convert?amount=100&from=USD&to=SGD")
    assert resp.status_code == 200
    data = resp.get_json()
    # 100 USD in SGD via EUR base: 100 * 1.3762 / 1.0742
    assert data["result"] == pytest.approx(100 * 1.3762 / 1.0742, rel=1e-6)
    assert data["from"] == "USD"
    assert data["to"] == "SGD"


def test_api_convert_rejects_bad_amount(client):
    resp = client.get("/api/convert?amount=abc&from=USD&to=SGD")
    assert resp.status_code == 400
    assert "amount" in resp.get_json()["error"]


def test_api_convert_rejects_unknown_currency(client):
    resp = client.get("/api/convert?amount=10&from=XXX&to=USD")
    assert resp.status_code == 400
    assert "XXX" in resp.get_json()["error"]


def test_api_convert_missing_params(client):
    resp = client.get("/api/convert?amount=10")
    assert resp.status_code == 400


def test_api_rates_empty_db_is_404_not_500(empty_client):
    resp = empty_client.get("/api/rates")
    assert resp.status_code == 404
    assert "sync" in resp.get_json()["error"]
