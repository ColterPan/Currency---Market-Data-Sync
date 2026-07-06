# Architecture Notes

Plain-English explanations of the design decisions, aimed at someone newer
to building data pipelines.

## The problem

Finance keeps FX rates in pricing spreadsheets. Someone pastes them in,
weeks pass, and quotes go out priced on stale numbers. The fix has three
parts: fetch rates automatically, store them somewhere queryable with a
record of *when* they were fetched, and make the latest numbers easy to
consume (Excel for the existing workflow, a dashboard for humans, JSON for
other tools).

## Data flow

```
Frankfurter API ──► api_client.py ──► RateSnapshot ──► database.py (SQLite)
                                                            │
                                       ┌────────────────────┼─────────────────┐
                                       ▼                    ▼                 ▼
                                excel_export.py        webapp.py         /api/rates
                                fx_rates.xlsx          dashboard         /api/convert
```

`RateSnapshot` (in `models.py`) is the contract between layers. The API
client produces one; everything downstream consumes one. Nothing outside
`api_client.py` knows what Frankfurter's JSON looks like — that's what makes
the provider swappable.

## Why store one base currency instead of every pair?

With ~30 currencies there are ~900 ordered pairs. But every pair rate is
derivable from rates against a single base:

```
rate(A → B) = rate(EUR → B) / rate(EUR → A)
```

So we store 30 rows per day instead of 900, and `converter.py` does two
divisions. The one subtlety: the API omits the base itself (EUR→EUR), so the
client inserts it explicitly at 1.0 — that keeps the math uniform and puts
EUR in the dashboard dropdowns.

## Why UPSERT matters

The sync job will inevitably run twice for the same day — a manual re-run, a
scheduler retry, a laptop waking up. `INSERT` alone would either fail on the
primary key or create duplicates. The UPSERT:

```sql
INSERT INTO rates (rate_date, base, currency, rate, fetched_at)
VALUES (?, ?, ?, ?, ?)
ON CONFLICT (rate_date, base, currency)
DO UPDATE SET rate = excluded.rate, fetched_at = excluded.fetched_at
```

makes re-runs harmless (idempotent): same day + currency → update in place.
This is tested explicitly in `tests/test_database.py::test_upsert_is_idempotent`.

## Freshness

Every row stores `fetched_at` (UTC, ISO 8601), and every sync run is logged
to `sync_log`. The dashboard turns the age into a badge:

| Age | Badge | Meaning |
|---|---|---|
| < 36 h | green | Normal daily cadence |
| 36–80 h | amber | Usually just a weekend (ECB skips non-business days) |
| > 80 h | red | The sync job has probably stopped — investigate |

The weekend case is the classic gotcha: rates being ~2 days old on a Monday
morning is *correct*, so the thresholds are deliberately generous.

## Error-handling strategy

- All deliberate failures derive from `FxSyncError` (`models.py`), so the
  CLI has exactly one `except` clause and can exit 1 cleanly.
- The API client retries transient failures with exponential backoff
  (1s, 2s, 4s) but fails fast on a malformed 200 body — retrying won't fix
  garbage JSON.
- Empty-database reads raise `DataNotFoundError` with a message telling the
  user to run `sync` — the web app renders it as a friendly empty state and
  the API returns 404, never a stack trace.

## What was deliberately left out (v1)

- **ORM** — raw parameterized `sqlite3` shows the actual SQL, which is the
  point of the exercise, and the schema is two tables.
- **Async / job queue / Docker** — a daily job fetching one JSON document
  does not need them.
- **Built-in scheduler** — OS schedulers (Task Scheduler, cron) are more
  reliable than a hand-rolled sleep loop and restart with the machine.
- **Historical charts, commodities** — the schema already keeps history
  (one row per day per currency), so both are natural v2 features. A
  commodities source would be a second client module producing the same
  `RateSnapshot` shape.
