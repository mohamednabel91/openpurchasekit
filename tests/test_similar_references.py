"""Check references that differ only in letter case, spaces, dashes, slashes or dots."""

import csv

import pytest

from openpurchasekit import check_invoices, write_report

HEADER = "supplier_id,invoice_number,amount,currency\n"


def check_text(tmp_path, records):
    path = tmp_path / "invoices.csv"
    path.write_text(HEADER + records, encoding="utf-8")
    return check_invoices(path)


def statuses(report):
    return [item.status for item in report.findings]


@pytest.mark.parametrize(
    "variant",
    [
        "inv-001",
        "INV 001",
        "INV001",
        "INV - 001",
        "INV\u2013001",
        "-inv001",
        "INV/001",
        "INV.001",
        "INV./001",
    ],
)
def test_formatting_variants_are_similar(tmp_path, variant):
    report = check_text(tmp_path, f"A,INV-001,10,KWD\nA,{variant},10.000,KWD\n")
    first, second = report.findings
    assert statuses(report) == ["similar_reference"] * 2
    assert first.group == second.group == "S0001"
    assert (first.invoice_number, second.invoice_number) == ("INV-001", variant)
    assert second.reason.startswith("Similar to INV-001 in row 2:")
    assert "slashes or dots differ" in second.reason
    assert f"{variant} in row 3" in first.reason
    assert "Amount and currency match." in first.reason
    assert report.group_count == 1


@pytest.mark.parametrize(
    "records",
    [
        "A,INV-001,10,KWD\nB,INV001,10,KWD\n",
        "A,INV-001,10,KWD\na,INV001,10,KWD\n",
        "A,/,10,KWD\nA,.,10,KWD\n",
        "A,INV/001,10,KWD\nB,INV.001,10,KWD\n",
        "A,INV-001,10,KWD\nA,INV-1,10,KWD\n",
        "A,-,10,KWD\nA,--,10,KWD\n",
    ],
)
def test_other_differences_stay_clear(tmp_path, records):
    assert statuses(check_text(tmp_path, records)) == ["clear", "clear"]


@pytest.mark.parametrize("value", ["11,KWD", "10,USD"])
def test_different_value_is_stated(tmp_path, value):
    report = check_text(tmp_path, f"A,INV-001,10,KWD\nA,INV001,{value}\n")
    assert statuses(report) == ["similar_reference"] * 2
    assert all("Amount or currency differs." in item.reason for item in report.findings)


def test_reason_prefers_the_row_with_the_same_value(tmp_path):
    report = check_text(tmp_path, "A,INV-1,5,USD\nA,INV 1,9,USD\nA,INV1,9,USD\n")
    assert "INV1 in row 4" in report.findings[1].reason
    assert "INV 1 in row 3" in report.findings[2].reason
    assert "currency differs." in report.findings[0].reason


@pytest.mark.parametrize(
    "amount,exact", [("10", "possible_duplicate"), ("20", "identity_conflict")]
)
def test_exact_matches_keep_status_and_group(tmp_path, amount, exact):
    exact_rows = f"A,INV-001,10,KWD\nA,INV-001,{amount},KWD\n"
    before = check_text(tmp_path, exact_rows).findings
    report = check_text(tmp_path, exact_rows + "A,inv001,10,KWD\n")
    assert report.findings[:2] == before
    assert statuses(report) == [exact, exact, "similar_reference"]
    assert [item.group for item in report.findings] == ["G0001", "G0001", "S0001"]
    assert "INV-001 in row 2" in report.findings[2].reason
    assert report.group_count == 2


def test_two_exact_groups_are_not_changed(tmp_path):
    records = "A,INV-1,1,USD\nA,INV-1,1,USD\nA,INV1,1,USD\nA,INV1,1,USD\n"
    report = check_text(tmp_path, records)
    assert statuses(report) == ["possible_duplicate"] * 4
    assert [item.group for item in report.findings] == ["G0001"] * 2 + ["G0002"] * 2


def test_invalid_rows_are_not_similar(tmp_path):
    report = check_text(tmp_path, "A,INV-001,-1,KWD\nA,INV001,1,KWD\n")
    assert statuses(report) == ["invalid", "clear"]


def test_similar_status_reaches_the_report(tmp_path):
    report = check_text(tmp_path, "A,INV-001,10,KWD\nA,INV001,10,KWD\n")
    assert report.counts["similar_reference"] == 2
    path = write_report(report, tmp_path / "review.csv")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["status"] for row in rows] == ["similar_reference"] * 2
    assert rows[1]["invoice_number"] == "INV001"


@pytest.mark.parametrize("reference", ["INV/001", "INV.001"])
@pytest.mark.parametrize(
    "amount,exact", [("10", "possible_duplicate"), ("20", "identity_conflict")]
)
def test_punctuation_exact_groups_stay_unchanged(tmp_path, reference, amount, exact):
    records = f"A,{reference},10,KWD\nA,{reference},{amount},KWD\n"
    before = check_text(tmp_path, records).findings
    report = check_text(tmp_path, records + "A,INV-001,10,KWD\n")
    assert report.findings[:2] == before
    assert statuses(report) == [exact, exact, "similar_reference"]
    assert [item.group for item in report.findings] == ["G0001", "G0001", "S0001"]
