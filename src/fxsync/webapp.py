"""Flask web dashboard: browse latest rates and convert any pair.

Kept deliberately thin — all real logic lives in `database.py` and
`converter.py`. The web layer only translates HTTP in/out, which is what
makes it easy to test with Flask's test client.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request

from .config import Config, load_config
from .database import get_last_sync, get_latest_snapshot
from .converter import convert
from .models import DataNotFoundError, UnknownCurrencyError

logger = logging.getLogger(__name__)

# Freshness thresholds for the dashboard badge. ECB publishes once per
# business day, so <36h is normal, 36-80h usually means a weekend, and
# beyond that the sync job has probably stopped running.
_FRESH_HOURS = 36
_STALE_HOURS = 80


def _freshness(fetched_at: str) -> dict[str, str]:
    """Classify how old the data is for the dashboard badge."""
    fetched = datetime.fromisoformat(fetched_at)
    if fetched.tzinfo is None:  # tolerate naive timestamps in old rows
        fetched = fetched.replace(tzinfo=timezone.utc)
    age_hours = (datetime.now(timezone.utc) - fetched).total_seconds() / 3600

    if age_hours < 1:
        label = "Updated less than an hour ago"
    elif age_hours < 48:
        label = f"Updated {age_hours:.0f} hours ago"
    else:
        label = f"Updated {age_hours / 24:.0f} days ago"

    if age_hours < _FRESH_HOURS:
        status = "fresh"
    elif age_hours < _STALE_HOURS:
        status = "aging"
    else:
        status = "stale"
    return {"label": label, "status": status}


def create_app(config: Config | None = None) -> Flask:
    """Application factory — lets tests build an app against a temp database."""
    app = Flask(__name__)
    cfg = config or load_config()

    @app.get("/")
    def dashboard():  # type: ignore[unused-ignore]
        try:
            snapshot = get_latest_snapshot(cfg.db_path)
        except DataNotFoundError as exc:
            # Friendly empty state instead of a traceback.
            return render_template("index.html", empty_message=str(exc)), 200

        return render_template(
            "index.html",
            empty_message=None,
            snapshot=snapshot,
            rates=sorted(snapshot.rates.items()),
            freshness=_freshness(snapshot.fetched_at),
            last_sync=get_last_sync(cfg.db_path),
        )

    @app.get("/api/rates")
    def api_rates():  # type: ignore[unused-ignore]
        try:
            snapshot = get_latest_snapshot(cfg.db_path)
        except DataNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
        return jsonify(
            {
                "base": snapshot.base,
                "rate_date": snapshot.rate_date,
                "fetched_at": snapshot.fetched_at,
                "rates": snapshot.rates,
            }
        )

    @app.get("/api/convert")
    def api_convert():  # type: ignore[unused-ignore]
        # Query params: /api/convert?amount=100&from=USD&to=SGD
        from_currency = request.args.get("from", "")
        to_currency = request.args.get("to", "")
        try:
            amount = float(request.args.get("amount", ""))
        except ValueError:
            return jsonify({"error": "amount must be a number"}), 400
        if not from_currency or not to_currency:
            return jsonify({"error": "'from' and 'to' parameters are required"}), 400

        try:
            snapshot = get_latest_snapshot(cfg.db_path)
            result = convert(snapshot, amount, from_currency, to_currency)
        except DataNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
        except (UnknownCurrencyError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify(
            {
                "amount": amount,
                "from": from_currency.upper(),
                "to": to_currency.upper(),
                "result": round(result, 6),
                "rate_date": snapshot.rate_date,
            }
        )

    return app
