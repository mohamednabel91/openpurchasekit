from pathlib import Path

import pytest

from openpurchasekit.tools.invoice_checker import check_invoices


def invoices(path: Path, rows: str) -> Path:
    path.write_text(
        "supplier_id,invoice_number,amount,currency\n" + rows, encoding="utf-8"
    )
    return path


def test_history_matching(tmp_path):
    new = invoices(
        tmp_path / "new.csv",
        "A,INV-001,10.000,KWD\nB,INV 050,20.000,KWD\nC,INV-9,5.000,KWD\nD,INV-7,12.000,KWD\n",
    )
    history = invoices(
        tmp_path / "paid.csv",
        "H,HISTORY,1.000,KWD\nH,HISTORY,1.000,KWD\nA,INV-001,10.000,KWD\nB,INV-050,20.000,KWD\nD,INV-7,11.000,KWD\nX,BAD,no,KWD\n",
    )
    report = check_invoices(new, history=history)
    assert [f.status for f in report.findings] == [
        "possible_duplicate",
        "similar_reference",
        "clear",
        "identity_conflict",
    ]
    assert [f.group for f in report.findings] == ["G0001", "S0001", "", "G0002"]
    assert [f.source_row for f in report.findings] == [2, 3, 4, 5]
    assert report.history_rows_read == 6
    assert report.history_rows_skipped == 1
    assert report.group_count == 3
    assert "row 4 of the history file" in report.findings[0].reason
    assert "row 5 of the history file" in report.findings[1].reason


def test_history_similar_exact_group(tmp_path):
    new = invoices(tmp_path / "new.csv", "A,INV-1,1.000,KWD\nA,INV-1,1.000,KWD\n")
    history = invoices(tmp_path / "paid.csv", "A,INV/1,1.000,KWD\n")
    report = check_invoices(new, history=history)
    assert all(
        f.status == "possible_duplicate" and f.group == "G0001" for f in report.findings
    )
    assert all("row 2 of the history file" in f.reason for f in report.findings)


def test_history_same_file(tmp_path):
    new = invoices(tmp_path / "new.csv", "A,INV-1,1.000,KWD\n")
    with pytest.raises(ValueError, match="same file"):
        check_invoices(new, history=new)


def test_without_history_counts_are_none(tmp_path):
    new = invoices(tmp_path / "new.csv", "A,INV-1,1.000,KWD\n")
    report = check_invoices(new)
    assert report.history_rows_read is None
    assert report.history_rows_skipped is None


def test_history_row_limit_in_reason(tmp_path):
    new = invoices(tmp_path / "new.csv", "A,INV-1,1.000,KWD\nB,INV-2,2.000,KWD\n")
    history = invoices(
        tmp_path / "old.csv", "A,INV-1,1.000,KWD\n" * 8 + "B,INV/2,2.000,KWD\n" * 8
    )
    exact, similar = check_invoices(new, history=history).findings
    assert "rows 2, 3, 4, 5, 6 of the history file" in exact.reason
    assert "3 more matching" in exact.reason
    assert "row 10 of the history file" in similar.reason
    assert "rows 11, 12, 13, 14 of the history file" in similar.reason
    assert "3 more matching" in similar.reason


def test_history_invalid_and_empty(tmp_path):
    new = invoices(tmp_path / "new.csv", "A,INV-1,1.000,KWD\n")
    old = invoices(tmp_path / "old.csv", "A,INV-1,bad,KWD\nB,INV-1,1.000,KWD\n")
    result = check_invoices(new, history=old)
    assert result.findings[0].status == "clear"
    assert result.history_rows_read == 2
    assert result.history_rows_skipped == 1
    empty = invoices(tmp_path / "empty.csv", "")
    result = check_invoices(new, history=empty)
    assert result.findings == check_invoices(new).findings
    assert result.history_rows_read == result.history_rows_skipped == 0


def test_history_errors_identify_file(tmp_path):
    new = invoices(tmp_path / "new.csv", "A,INV-1,1.000,KWD\n")
    missing = tmp_path / "missing.csv"
    with pytest.raises(ValueError, match="History file"):
        check_invoices(new, history=missing)
    with pytest.raises(ValueError, match="Input file"):
        check_invoices(missing, history=new)
    with pytest.raises(ValueError, match="requires a history file"):
        check_invoices(new, history_sheet="Paid")
    old = invoices(tmp_path / "old.csv", "")
    with pytest.raises(ValueError, match="History file.*Sheet selection"):
        check_invoices(new, history=old, history_sheet="Paid")


def test_history_xlsx_cli_and_summary(tmp_path, capsys):
    from openpyxl import Workbook, load_workbook

    from openpurchasekit.main import main

    new, old = tmp_path / "new.xlsx", tmp_path / "old.xlsx"
    for path, name, rows in (
        (new, "New", [("A", "001", "1,250.123", "KWD")]),
        (old, "Paid", [("A", "001", 1250.123, "KWD"), ("A", "002", "=1+1", "KWD")]),
    ):
        book = Workbook()
        book.active.title = "Other"
        sheet = book.create_sheet(name)
        sheet.append(["Vendor", "Ref", "Total", "CCY"])
        for row in rows:
            sheet.append(row)
        book.save(path)
        book.close()
    before = (new.read_bytes(), old.read_bytes())
    output = tmp_path / "review.xlsx"
    assert (
        main(
            [
                "check-invoices",
                str(new),
                "--history",
                str(old),
                "--sheet",
                "New",
                "--history-sheet",
                "Paid",
                "--column",
                "supplier_id=Vendor",
                "--column",
                "invoice_number=Ref",
                "--column",
                "amount=Total",
                "--column",
                "currency=CCY",
                "--thousands-separator",
                ",",
                "--output",
                str(output),
            ]
        )
        == 0
    )
    stdout = capsys.readouterr().out
    assert "History rows read: 2" in stdout
    assert "History rows skipped: 1" in stdout
    assert "possible_duplicate: 1" in stdout
    book = load_workbook(output, read_only=True)
    try:
        assert len(list(book["Invoice Review"].values)) == 2
        metrics = {row[0]: row[1] for row in book["Summary"].values if len(row) > 1}
        assert metrics["Rows checked"] == 1
        assert metrics["History rows read"] == 2
        assert metrics["History rows skipped"] == 1
        assert metrics["possible_duplicate"] == 1
    finally:
        book.close()
    assert (new.read_bytes(), old.read_bytes()) == before


def test_history_hardlink(tmp_path):
    import os

    new = invoices(tmp_path / "new.csv", "A,INV-1,1.000,KWD\n")
    alias = tmp_path / "alias.csv"
    os.link(new, alias)
    with pytest.raises(ValueError, match="same file"):
        check_invoices(new, history=alias)


def test_history_reason_distinguishes_exact_and_similar(tmp_path):
    new = invoices(tmp_path / "new.csv", "A,INV-001,10.000,KWD\n")
    history = invoices(
        tmp_path / "paid.csv",
        "A,INV-001,10.000,KWD\nB,OTHER,1.000,KWD\nA,INV/001,10.000,KWD\n",
    )
    (finding,) = check_invoices(new, history=history).findings
    assert finding.status == "possible_duplicate"
    assert finding.group == "G0001"
    exact = "Also found in row 2 of the history file."
    similar = "Similar reference in row 4 of the history file."
    assert exact in finding.reason
    assert similar in finding.reason
    assert finding.reason.index(exact) < finding.reason.index(similar)
