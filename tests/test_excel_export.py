"""Tests for the Excel export — write a workbook, read it back, check values."""

import pytest
from openpyxl import load_workbook

from fxsync.excel_export import export_to_excel
from fxsync.models import DataNotFoundError


def test_export_writes_expected_workbook(seeded_db, tmp_path):
    output = export_to_excel(seeded_db, tmp_path / "out")

    assert output.exists()
    workbook = load_workbook(output)
    assert workbook.sheetnames == ["Rates", "Metadata"]

    rates = workbook["Rates"]
    assert rates["A1"].value == "Currency"
    # Rows are sorted by currency code; EUR is first in the sample set.
    codes = [row[0].value for row in rates.iter_rows(min_row=2)]
    assert codes == sorted(codes)
    assert "USD" in codes

    # The USD row carries the rate we seeded (1.0742).
    usd_row = codes.index("USD") + 2
    assert rates.cell(row=usd_row, column=2).value == pytest.approx(1.0742)


def test_export_metadata_sheet_has_provenance(seeded_db, tmp_path):
    output = export_to_excel(seeded_db, tmp_path / "out")
    meta = load_workbook(output)["Metadata"]
    labels = [row[0].value for row in meta.iter_rows()]
    assert "Rate date" in labels
    assert "Fetched at (UTC)" in labels
    assert "Source" in labels


def test_export_empty_db_raises_friendly_error(db_path, tmp_path):
    with pytest.raises(DataNotFoundError, match="sync"):
        export_to_excel(db_path, tmp_path / "out")
