"""Opt-in grouped amounts without changing ordinary decimal validation."""

import csv
from decimal import Decimal

import pytest
from openpyxl import Workbook

from openpurchasekit import check_invoices
from openpurchasekit.main import main

HEADER = ["supplier_id", "invoice_number", "amount", "currency"]


def csv_file(tmp_path, rows):
    path = tmp_path / "invoices.csv"
    with path.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows([HEADER, *rows])
    return path


@pytest.mark.parametrize(
    "amount,currency,expected",
    [
        ("1,250.000", "KWD", "1250.000"),
        ("1,250", "USD", "1250"),
        ("1,234,567.50", "USD", "1234567.50"),
        ("1250.000", "KWD", "1250.000"),
        ("999,999,999,999.999", "KWD", "999999999999.999"),
    ],
)
def test_grouped_amounts_are_exact(tmp_path, amount, currency, expected):
    path = csv_file(tmp_path, [["A", "1", amount, currency]])
    finding = check_invoices(path, thousands_separator=",").findings[0]
    assert finding.status == "clear"
    assert finding.amount == Decimal(expected)
    if "," in amount:
        assert check_invoices(path).findings[0].status == "invalid"


@pytest.mark.parametrize(
    "amount",
    [
        "12,50.000",
        "1,25",
        ",250",
        "0,123",
        "1.250,000",
        "1,000,000,000,000",
        "1,250.0000",
        "-1,250",
        "1,250.",
    ],
)
def test_invalid_amount_keeps_original(tmp_path, amount):
    path = csv_file(tmp_path, [["A", "1", amount, "KWD"]])
    finding = check_invoices(path, thousands_separator=",").findings[0]
    assert finding.status == "invalid"
    assert finding.source_amount == amount
    assert finding.amount is None


def test_xlsx_numeric_cells_unchanged_and_text_opt_in(tmp_path):
    path = tmp_path / "invoices.xlsx"
    book = Workbook()
    book.active.append(HEADER)
    book.active.append(["A", "1", 1250.5, "KWD"])
    book.active["C2"].number_format = "#,##0.000"
    book.active.append(["A", "2", "1,250.500", "KWD"])
    book.active.append(["A", "3", "1,25", "KWD"])
    book.save(path)
    defaults = check_invoices(path).findings
    results = check_invoices(path, thousands_separator=",").findings
    assert defaults[0] == results[0]
    assert defaults[1].status == "invalid"
    assert results[1].amount == Decimal("1250.500")
    assert results[2].status == "invalid"
    assert results[2].source_amount == "1,25"


def test_api_and_cli_reject_other_separators(tmp_path, capsys):
    path = csv_file(tmp_path, [["A", "1", "1,250", "USD"]])
    with pytest.raises(ValueError, match="separator"):
        check_invoices(path, thousands_separator=".")
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "check-invoices",
                str(path),
                "--output",
                str(tmp_path / "bad.csv"),
                "--thousands-separator",
                ".",
            ]
        )
    assert exc.value.code == 2
    assert "--thousands-separator" in capsys.readouterr().err


def test_cli_comma_option(tmp_path):
    path = csv_file(tmp_path, [["A", "1", "1,250", "USD"]])
    output = tmp_path / "report.csv"
    assert (
        main(
            [
                "check-invoices",
                str(path),
                "--output",
                str(output),
                "--thousands-separator",
                ",",
            ]
        )
        == 0
    )
    assert output.exists()
