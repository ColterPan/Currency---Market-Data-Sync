# Currency & Market Data Sync (fxsync)

A small, production-shaped data pipeline that fixes a familiar problem: **Finance pricing off stale FX rates pasted into spreadsheets.**

`fxsync` pulls the latest daily FX rates from a free public API into a SQLite database (idempotent upserts, freshness tracking), exports a clean Excel workbook for the pricing sheets, and serves a local web dashboard where you can browse the latest rates and convert **any currency to any currency**.

|                       |                                                                                                            |
| --------------------- | ---------------------------------------------------------------------------------------------------------- |
| **Data source** | [Frankfurter API](https://frankfurter.dev) — European Central Bank daily reference rates, free, no API key |
| **Storage**     | SQLite (single file, zero setup)                                                                           |
| **Outputs**     | Excel workbook (`openpyxl`) + Flask web dashboard + JSON API                                             |
| **Language**    | Python 3.10+ with type hints                                                                               |

## Screenshots

_From `python -m fxsync demo` (bundled sample rates, works offline), then `export` and `serve`._

![Dashboard: latest rates and any-to-any conversion](docs/screenshots/fx-dashboard.png)
*Dashboard: latest rates and any-to-any conversion*

![Excel export for the pricing sheets](docs/screenshots/fx-excel.png)
*Excel export for the pricing sheets*

## Quick start

```bash
# 1. Clone and enter the project
git clone <your-repo-url>
cd currency-market-data-sync

# 2. Create a virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux

# 3. Install the package and its dependencies
pip install -e ".[dev]"

# 4. (Optional) copy the config template — defaults work out of the box
copy .env.example .env          # Windows  (cp on macOS/Linux)

# 5a. OFFLINE DEMO — no internet needed, seeds bundled sample rates
python -m fxsync demo

# 5b. or the real thing — fetch today's rates from the API
python -m fxsync sync

# 6. See it
python -m fxsync serve          # dashboard at http://127.0.0.1:5000
python -m fxsync export         # Excel workbook at output/fx_rates.xlsx
```

Run the test suite:

```bash
pytest -v
```

## Commands

| Command                     | What it does                                                                                                         |
| --------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `python -m fxsync sync`   | Fetch the latest ECB rates from the API and upsert into SQLite. Exit code 1 on failure, so schedulers can alert.     |
| `python -m fxsync demo`   | Seed the database from`sample_data/sample_rates.json` — lets you try everything offline.                          |
| `python -m fxsync export` | Write the latest rates to`output/fx_rates.xlsx` (rates sheet + metadata/provenance sheet).                         |
| `python -m fxsync serve`  | Start the dashboard: live rates table, any-to-any converter, and a data-freshness badge.`--host/--port` supported. |

The dashboard also exposes a JSON API you can call from Excel, BI tools, or curl:

- `GET /api/rates` — the latest snapshot
- `GET /api/convert?amount=100&from=USD&to=SGD` — cross-rate conversion

## Scheduling the daily sync

There's deliberately no built-in daemon — the OS scheduler is more reliable.

**Windows (Task Scheduler):**

```powershell
schtasks /Create /SC DAILY /ST 17:30 /TN "FX Rate Sync" ^
  /TR "C:\path\to\project\.venv\Scripts\python.exe -m fxsync sync"
```

**macOS / Linux (cron):** run `crontab -e` and add:

```cron
30 17 * * 1-5 cd /path/to/project && .venv/bin/python -m fxsync sync
```

ECB publishes rates around 16:00 CET on business days, so a late-afternoon (Europe) weekday schedule is ideal.

## Architecture

```
        Frankfurter API (ECB daily rates)
                 │  HTTPS, retries, timeout
                 ▼
          api_client.py ── returns neutral RateSnapshot
                 │
                 ▼
            sync.py  ──────────► database.py (SQLite)
        (the daily job)          • UPSERT: re-runs update, never duplicate
                                 • sync_log powers freshness tracking
                                     │
                 ┌───────────────────┼──────────────────┐
                 ▼                   ▼                  ▼
        excel_export.py         webapp.py          /api/* JSON
        output/fx_rates.xlsx    Flask dashboard    for other tools
```

Key design decisions (more in [docs/architecture.md](docs/architecture.md)):

- **One base currency, derived cross-rates.** All rates are stored against EUR; `A→B = (EUR→B) / (EUR→A)`. Two divisions instead of an N×N pair matrix.
- **Idempotent upserts.** `INSERT ... ON CONFLICT ... DO UPDATE` means re-running the sync is always safe.
- **Freshness is first-class.** Every row carries `fetched_at`; the dashboard badge goes green → amber → red as data ages. ECB publishes business days only, so weekend data being ~2 days old is normal and the thresholds account for it.
- **Provider is swappable.** Only `api_client.py` knows the API's JSON shape. Adding commodities or a different FX source later is one new module.
- **Boring on purpose.** Raw `sqlite3` (no ORM), vanilla JS (no build step), stdlib `argparse` and `logging`.

## Project layout

```
├── src/fxsync/          # application package
│   ├── __main__.py      #   CLI entry point (sync / demo / export / serve)
│   ├── config.py        #   .env-driven typed configuration
│   ├── api_client.py    #   Frankfurter HTTP client (retries, typed errors)
│   ├── models.py        #   RateSnapshot dataclass + exception types
│   ├── database.py      #   SQLite schema, upserts, freshness queries
│   ├── sync.py          #   the daily job + offline demo seeding
│   ├── converter.py     #   pure cross-rate math
│   ├── excel_export.py  #   styled Excel workbook writer
│   ├── webapp.py        #   Flask app factory + JSON API
│   └── templates/       #   dashboard HTML (vanilla JS)
├── tests/               # pytest suite — no network, temp DBs only
├── sample_data/         # canned API response for tests + offline demo
├── docs/                # architecture notes
├── data/                # (gitignored) SQLite database
└── output/              # (gitignored) Excel exports
```

## Skills demonstrated

- **API ingestion**: HTTP client with timeouts, retry/backoff, response validation, typed errors
- **SQL / upserts**: idempotent `ON CONFLICT DO UPDATE` writes, parameterized queries, sync audit log
- **Data freshness**: per-row fetch timestamps surfaced as a traffic-light indicator
- **Excel automation**: styled `openpyxl` workbook with a provenance sheet
- **Web development**: Flask app factory, REST-ish JSON API, server-rendered dashboard
- **Engineering practice**: src layout, pytest with fixtures and HTTP mocking (`responses`), logging over prints, `.env` config, type hints, meaningful exit codes

## Troubleshooting

| Symptom                          | Fix                                                                                                            |
| -------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Dashboard says "No data yet"     | Run`python -m fxsync sync` (or `demo`), then refresh.                                                      |
| `sync` fails with an API error | Check your internet connection; the client retries 3× with backoff. The command exits 1 so schedulers notice. |
| Rates look ~2 days old on Monday | Expected — the ECB doesn't publish on weekends. The badge thresholds account for this.                        |
| `ModuleNotFoundError: fxsync`  | Activate the venv and re-run`pip install -e ".[dev]"`.                                                       |

## License

MIT — see [LICENSE](LICENSE).
