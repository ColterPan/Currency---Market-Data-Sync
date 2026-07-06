"""Command-line entry point: `python -m fxsync <command>`.

Commands:
    sync    Pull the latest FX rates from the API into SQLite.
    demo    Seed the database from bundled sample data (works offline).
    export  Write the latest rates to an Excel workbook.
    serve   Start the local dashboard web app.

Exit codes: 0 on success, 1 on any handled failure (so schedulers like
Windows Task Scheduler or cron can detect a failed run).
"""

from __future__ import annotations

import argparse
import logging
import sys

from .config import load_config
from .excel_export import export_to_excel
from .models import FxSyncError
from .sync import run_demo, run_sync

logger = logging.getLogger("fxsync")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fxsync",
        description="Daily FX rate sync: API -> SQLite -> Excel / web dashboard.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("sync", help="fetch latest rates from the API into SQLite")
    subparsers.add_parser("demo", help="load bundled sample rates (no network)")
    subparsers.add_parser("export", help="write latest rates to output/fx_rates.xlsx")

    serve = subparsers.add_parser("serve", help="run the local web dashboard")
    serve.add_argument("--host", default="127.0.0.1", help="bind address")
    serve.add_argument("--port", type=int, default=5000, help="port (default 5000)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    config = load_config()

    logging.basicConfig(
        level=config.log_level,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )

    try:
        if args.command == "sync":
            rows = run_sync(config)
            logger.info("Sync complete: %d rates stored in %s", rows, config.db_path)
        elif args.command == "demo":
            rows = run_demo(config)
            logger.info("Demo complete: %d sample rates stored", rows)
        elif args.command == "export":
            path = export_to_excel(config.db_path, config.output_dir)
            logger.info("Excel workbook written: %s", path)
        elif args.command == "serve":
            # Imported here so `sync`/`export` don't need Flask loaded.
            from .webapp import create_app

            app = create_app(config)
            logger.info("Dashboard running at http://%s:%d", args.host, args.port)
            app.run(host=args.host, port=args.port, debug=False)
    except FxSyncError as exc:
        # Expected, well-described failures: log cleanly, no traceback spam.
        logger.error("%s", exc)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
