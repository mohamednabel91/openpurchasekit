"""Conservative, explainable grouping of invoice references."""

import unicodedata
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Literal, get_args

from openpurchasekit.core.input_data import read_rows
from openpurchasekit.core.models import SourceRow
from openpurchasekit.tools.invoice_checker.money import parse_amount, precision_table

Status = Literal[
    "clear", "possible_duplicate", "identity_conflict", "similar_reference", "invalid"
]
_MAX_TEXT = 200


@dataclass(frozen=True)
class Finding:
    """One result for each nonblank input row.

    An invalid row has no amount. Its other fields and source_amount show the
    source text for review, without nonprintable characters and cut to 200.
    """

    source_row: int
    supplier_id: str = ""
    invoice_number: str = ""
    amount: Decimal | None = None
    currency: str = ""
    status: Status = "invalid"
    group: str = ""
    reason: str = ""
    source_amount: str = ""


@dataclass(frozen=True)
class CheckReport:
    """Results are review candidates, not a claim of fraud or double payment."""

    findings: tuple[Finding, ...]

    @property
    def counts(self) -> dict[str, int]:
        counts = dict.fromkeys(get_args(Status), 0)
        for finding in self.findings:
            counts[finding.status] += 1
        return counts

    @property
    def group_count(self) -> int:
        return len({finding.group for finding in self.findings if finding.group})


def _identifier(value: str | None, field: str) -> str:
    text = (value or "").strip()
    if (
        not text
        or len(text) > _MAX_TEXT
        or any(not char.isprintable() for char in text)
    ):
        raise ValueError(
            f"{field} must be nonblank printable text (maximum 200 characters)."
        )
    return text


def _display(value: str | None) -> str:
    """Make unvalidated source text safe to store in a report cell."""
    printable = "".join(char for char in value or "" if char.isprintable())
    return printable.strip()[:_MAX_TEXT]


def _invalid(row: SourceRow, reason: str) -> Finding:
    return Finding(
        row.number,
        _display(row.values.get("supplier_id")),
        _display(row.values.get("invoice_number")),
        currency=_display(row.values.get("currency")),
        reason=reason,
        source_amount=_display(row.values.get("amount")),
    )


def _finding(
    row: SourceRow, precision: Mapping[str, int], thousands_separator: str | None
) -> Finding:
    if row.error:
        return _invalid(row, row.error)
    try:
        supplier = _identifier(row.values.get("supplier_id"), "Supplier ID")
        invoice = _identifier(row.values.get("invoice_number"), "Invoice number")
        amount, currency = parse_amount(
            row.values.get("amount"),
            row.values.get("currency"),
            precision,
            thousands_separator=thousands_separator,
        )
    except ValueError as error:
        return _invalid(row, str(error))
    return Finding(
        row.number,
        supplier,
        invoice,
        amount,
        currency,
        "clear",
        reason="No matching or similar reference in valid rows.",
        source_amount=_display(row.values.get("amount")),
    )


def _classify(findings: list[Finding]) -> None:
    groups: dict[tuple[str, str], list[int]] = defaultdict(list)
    for index, finding in enumerate(findings):
        if finding.status == "clear":
            groups[(finding.supplier_id, finding.invoice_number)].append(index)
    number = 0
    for indices in groups.values():
        if len(indices) < 2:
            continue
        number += 1
        values = {
            (findings[index].currency, findings[index].amount) for index in indices
        }
        status: Status = (
            "possible_duplicate" if len(values) == 1 else "identity_conflict"
        )
        reason = (
            "Same supplier and invoice reference, currency and amount. Review before action."
            if status == "possible_duplicate"
            else "Same supplier and invoice reference, but amounts or currencies differ."
        )
        for index in indices:
            findings[index] = replace(
                findings[index], group=f"G{number:04d}", status=status, reason=reason
            )


def _similarity_key(invoice_number: str) -> str:
    """Ignore letter case, spaces, dashes, slashes and dots; used for comparison only."""
    return "".join(
        char
        for char in invoice_number.casefold()
        if not char.isspace() and char != "\N{MINUS SIGN}"
        if unicodedata.category(char) != "Pd" and char not in "/."
    )


def _similar_finding(
    item: Finding, other: Finding, same_value: bool, group: str
) -> Finding:
    detail = "Amount and currency match" if same_value else "Amount or currency differs"
    reason = (
        f"Similar to {other.invoice_number} in row {other.source_row}: only letter "
        f"case, spaces, dashes, slashes or dots differ. {detail}. Review before action."
    )
    return replace(item, group=group, status="similar_reference", reason=reason)


def _mark_similar(findings: list[Finding]) -> None:
    """Flag remaining clear rows whose reference differs only in formatting.

    Exact matches must be classified first; their status and group never change.
    """
    buckets: dict[tuple[str, str], list[int]] = defaultdict(list)
    for index, finding in enumerate(findings):
        key = _similarity_key(finding.invoice_number)
        if finding.status != "invalid" and key:
            buckets[(finding.supplier_id, key)].append(index)
    number = 0
    for indices in buckets.values():
        # A clear row is the only one with its exact spelling, so any other row
        # in the same bucket is a differently formatted reference.
        clear = [index for index in indices if findings[index].status == "clear"]
        if len(indices) < 2 or not clear:
            continue
        number += 1
        by_value: dict[tuple[str, Decimal | None], list[int]] = defaultdict(list)
        for index in indices:
            by_value[(findings[index].currency, findings[index].amount)].append(index)
        for index in clear:
            item = findings[index]
            peers = by_value[(item.currency, item.amount)]
            same_value = len(peers) > 1
            choices = peers if same_value else indices
            other = findings[choices[0] if choices[0] != index else choices[1]]
            findings[index] = _similar_finding(
                item, other, same_value, f"S{number:04d}"
            )


def check_invoices(
    path: str | Path,
    *,
    sheet: str | None = None,
    columns: Mapping[str, str] | None = None,
    currency_precision: Mapping[str, int] | None = None,
    thousands_separator: str | None = None,
) -> CheckReport:
    """Check one CSV or worksheet without modifying input or making payment decisions.

    Headers must map to supplier_id, invoice_number, amount and currency.
    Exact matching is case-sensitive and only trims leading/trailing whitespace.
    Invoice numbers differing only in case, spaces, dashes, slashes or dots are reported separately.
    Rows with validation errors are excluded from reference matching.
    """
    if thousands_separator not in (None, ","):
        raise ValueError("Thousands separator must be a comma or None.")
    precision = precision_table(currency_precision)
    findings = [
        _finding(row, precision, thousands_separator)
        for row in read_rows(Path(path), sheet=sheet, columns=columns)
    ]
    _classify(findings)
    _mark_similar(findings)
    return CheckReport(tuple(findings))
