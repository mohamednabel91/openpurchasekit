"""Conservative, explainable grouping of invoice references."""

import csv
import unicodedata
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Literal, get_args
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from openpyxl.utils.exceptions import InvalidFileException

from openpurchasekit.core.input_data import read_rows
from openpurchasekit.core.models import SourceRow
from openpurchasekit.tools.invoice_checker.money import parse_amount, precision_table

Status = Literal[
    "clear", "possible_duplicate", "identity_conflict", "similar_reference", "invalid"
]
_MAX_TEXT = 200
_RELATED_GROUP_LIMIT = 5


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
    history_rows_read: int | None = None
    history_rows_skipped: int | None = None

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


def _classify(findings: list[Finding], new_count: int) -> None:
    groups: dict[tuple[str, str], list[int]] = defaultdict(list)
    for index, finding in enumerate(findings):
        if finding.status == "clear":
            groups[(finding.supplier_id, finding.invoice_number)].append(index)
    number = 0
    for indices in groups.values():
        if len(indices) < 2:
            continue
        visible = indices[0] < new_count
        if visible:
            number += 1
        group = f"G{number:04d}" if visible else ""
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
                findings[index], group=group, status=status, reason=reason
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
    item: Finding,
    other: Finding,
    same_value: bool,
    group: str,
    source: str = "",
) -> Finding:
    detail = "Amount and currency match" if same_value else "Amount or currency differs"
    reason = (
        f"Similar to {other.invoice_number} in row {other.source_row}{source}: only letter "
        f"case, spaces, dashes, slashes or dots differ. {detail}. Review before action."
    )
    return replace(item, group=group, status="similar_reference", reason=reason)


def _note_related_groups(findings: list[Finding], indices: list[int]) -> None:
    """Append review hints to exact groups whose references are similar."""
    groups = list(
        dict.fromkeys(
            findings[index].group for index in indices if findings[index].group
        )
    )
    if len(groups) < 2:
        return

    # The group IDs follow first occurrence in the input. Use a fixed prefix
    # to bound work and report-cell length even if a bucket has many groups.
    examples = groups[: _RELATED_GROUP_LIMIT + 1]
    notes = {}
    for group in groups:
        peers = [peer for peer in examples if peer != group][:_RELATED_GROUP_LIMIT]
        remaining = len(groups) - 1 - len(peers)
        suffix = f" (and {remaining} more)" if remaining else ""
        notes[group] = (
            f" Other groups with similar references: {', '.join(peers)}{suffix}. "
            "Review together."
        )
    for index in indices:
        item = findings[index]
        if item.group in notes:
            findings[index] = replace(item, reason=item.reason + notes[item.group])


def _mark_similar(
    findings: list[Finding], new_count: int, *, with_history: bool
) -> dict[int, int]:
    """Flag clear rows and add review hints to related exact groups.

    Exact matches must be classified first; their status and group never change.
    """
    buckets: dict[tuple[str, str], list[int]] = defaultdict(list)
    for index, finding in enumerate(findings):
        key = _similarity_key(finding.invoice_number)
        if finding.status != "invalid" and key:
            buckets[(finding.supplier_id, key)].append(index)
    primary_history: dict[int, int] = {}
    number = 0
    for indices in buckets.values():
        _note_related_groups(findings, indices)
        # A clear row is the only one with its exact spelling, so any other row
        # in the same bucket is a differently formatted reference.
        clear = [
            index
            for index in indices
            if index < new_count and findings[index].status == "clear"
        ]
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
            other_index = choices[0] if choices[0] != index else choices[1]
            other = findings[other_index]
            source = ""
            if with_history:
                if other_index >= new_count:
                    source = " of the history file"
                    primary_history[index] = other.source_row
                else:
                    source = " of the new file"
            findings[index] = _similar_finding(
                item, other, same_value, f"S{number:04d}", source
            )
    return primary_history


def _note_history(
    findings: list[Finding], new_count: int, primary_history: dict[int, int]
) -> None:
    """Name up to five matching history rows, without scanning a bucket per row."""
    exact: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    normalized: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    for item in findings[new_count:]:
        exact[(item.supplier_id, item.invoice_number)].append(item)
        key = _similarity_key(item.invoice_number)
        if key:
            normalized[(item.supplier_id, key)].append(item)

    notes: dict[tuple[str, str, int | None], str] = {}
    for index in range(new_count):
        item = findings[index]
        if item.status == "invalid":
            continue
        identity = (item.supplier_id, item.invoice_number)
        primary = primary_history.get(index)
        cache_key = (*identity, primary)
        if cache_key not in notes:
            matches = exact.get(identity, [])
            key = _similarity_key(item.invoice_number)
            candidates = normalized.get((item.supplier_id, key), []) if key else matches
            limit = 5 - int(primary is not None)
            exact_rows = []
            similar_rows = []
            for match in matches:
                if len(exact_rows) == limit:
                    break
                if match.source_row != primary:
                    exact_rows.append(match.source_row)
            if len(exact_rows) < limit:
                for match in candidates:
                    if len(exact_rows) + len(similar_rows) == limit:
                        break
                    if (
                        match.invoice_number != item.invoice_number
                        and match.source_row != primary
                    ):
                        similar_rows.append(match.source_row)
            remaining = (
                len(candidates)
                - len(exact_rows)
                - len(similar_rows)
                - int(primary is not None)
            )
            note = ""
            for rows, phrase in (
                (exact_rows, "Also found in"),
                (similar_rows, "Similar reference in"),
            ):
                if rows:
                    label = "row" if len(rows) == 1 else "rows"
                    numbers = ", ".join(str(row) for row in rows)
                    note += f" {phrase} {label} {numbers} of the history file."
            if remaining > 0:
                note += f" {remaining} more matching or similar history rows."
            notes[cache_key] = note
        if notes[cache_key]:
            findings[index] = replace(item, reason=item.reason + notes[cache_key])


def _read_findings(
    path: Path,
    *,
    sheet: str | None,
    columns: Mapping[str, str] | None,
    precision: Mapping[str, int],
    thousands_separator: str | None,
    role: str,
) -> list[Finding]:
    try:
        return [
            _finding(row, precision, thousands_separator)
            for row in read_rows(path, sheet=sheet, columns=columns)
        ]
    except (
        ValueError,
        OSError,
        csv.Error,
        UnicodeError,
        DefusedXmlException,
        InvalidFileException,
        ParseError,
    ) as error:
        raise ValueError(f"{role} file: {error}") from error


def check_invoices(
    path: str | Path,
    *,
    sheet: str | None = None,
    columns: Mapping[str, str] | None = None,
    currency_precision: Mapping[str, int] | None = None,
    thousands_separator: str | None = None,
    history: str | Path | None = None,
    history_sheet: str | None = None,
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
    if history is None:
        if history_sheet is not None:
            raise ValueError("history_sheet requires a history file.")
        findings = [
            _finding(row, precision, thousands_separator)
            for row in read_rows(Path(path), sheet=sheet, columns=columns)
        ]
        _classify(findings, len(findings))
        _mark_similar(findings, len(findings), with_history=False)
        return CheckReport(tuple(findings))

    input_path, history_path = Path(path), Path(history)
    findings = _read_findings(
        input_path,
        sheet=sheet,
        columns=columns,
        precision=precision,
        thousands_separator=thousands_separator,
        role="Input",
    )
    if input_path.resolve() == history_path.resolve() or (
        history_path.is_file() and input_path.samefile(history_path)
    ):
        raise ValueError("Input and history must not be the same file.")
    historical = _read_findings(
        history_path,
        sheet=history_sheet,
        columns=columns,
        precision=precision,
        thousands_separator=thousands_separator,
        role="History",
    )
    new_count = len(findings)
    valid_history = [item for item in historical if item.status != "invalid"]
    findings.extend(valid_history)
    _classify(findings, new_count)
    primary = _mark_similar(findings, new_count, with_history=True)
    _note_history(findings, new_count, primary)
    return CheckReport(
        tuple(findings[:new_count]),
        len(historical),
        len(historical) - len(valid_history),
    )
