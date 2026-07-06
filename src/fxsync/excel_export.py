"""Excel export via openpyxl.

Produces the workbook Finance actually opens: a Rates sheet with the latest
rates, plus a Metadata sheet stating exactly when the data was fetched and
from where — so nobody prices off numbers without knowing their age.
"""

from __future__ import annotations

import logging
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .database import get_last_sync, get_latest_snapshot

logger = logging.getLogger(__name__)

_HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_HEADER_FONT = Font(bold=True, color="FFFFFF")


def export_to_excel(db_path: Path, output_dir: Path) -> Path:
    """Write the latest rates to `<output_dir>/fx_rates.xlsx` and return the path.

    Raises DataNotFoundError (from get_latest_snapshot) if there's no data yet.
    """
    snapshot = get_latest_snapshot(db_path)
    last_sync = get_last_sync(db_path)

    workbook = Workbook()

    # --- Sheet 1: the rates table ---
    sheet = workbook.active
    sheet.title = "Rates"
    headers = ["Currency", f"Rate (1 {snapshot.base} =)", "Rate Date"]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center")

    for currency, rate in sorted(snapshot.rates.items()):
        sheet.append([currency, rate, snapshot.rate_date])

    # Fixed column widths beat auto-sizing here: predictable and cheap.
    sheet.column_dimensions["A"].width = 12
    sheet.column_dimensions["B"].width = 18
    sheet.column_dimensions["C"].width = 14
    sheet.freeze_panes = "A2"  # keep the header visible while scrolling

    # --- Sheet 2: provenance, so the numbers' age is never a mystery ---
    meta = workbook.create_sheet("Metadata")
    meta_rows = [
        ("Base currency", snapshot.base),
        ("Rate date", snapshot.rate_date),
        ("Fetched at (UTC)", snapshot.fetched_at),
        ("Currency count", len(snapshot.rates)),
        ("Source", last_sync["source"] if last_sync else "unknown"),
        ("Note", "ECB reference rates are published on business days only."),
    ]
    for label, value in meta_rows:
        meta.append([label, value])
    for row in meta.iter_rows(min_col=1, max_col=1):
        row[0].font = Font(bold=True)
    meta.column_dimensions["A"].width = 20
    meta.column_dimensions["B"].width = 40

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "fx_rates.xlsx"
    workbook.save(output_path)
    logger.info("Exported %d rates to %s", len(snapshot.rates), output_path)
    return output_path
