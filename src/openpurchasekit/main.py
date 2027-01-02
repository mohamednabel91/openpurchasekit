"""Thin command-line entry point for OpenPurchaseKit."""

import argparse
import csv
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from openpyxl.utils.exceptions import InvalidFileException

from openpurchasekit.reports import write_report
from openpurchasekit.tools.invoice_checker import check_invoices


def _version() -> str:
    try:
        return version("openpurchasekit")
    except PackageNotFoundError:
        return "not installed"


def _pairs(items: list[str]) -> dict[str, str]:
    result = {}
    for item in items:
        key, separator, value = item.partition("=")
        if not separator or not key or not value or key in result:
            raise ValueError("Mappings must be unique KEY=VALUE pairs.")
        result[key] = value
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="openpurchasekit", description="Local procurement data checking tools."
    )
    parser.add_argument("--version", action="version", version=_version())
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check-invoices", help="Check duplicate and conflicting invoice references."
    )
    check.add_argument("input", type=Path, help="CSV or XLSX invoice file.")
    check.add_argument(
        "--history", type=Path, help="Previously recorded invoices (CSV or XLSX)."
    )
    check.add_argument("--history-sheet", help="History XLSX worksheet name.")
    check.add_argument(
        "--output", type=Path, required=True, help="New CSV or XLSX review report."
    )
    check.add_argument(
        "--sheet", help="XLSX worksheet name; default is the first sheet."
    )
    check.add_argument(
        "--column",
        action="append",
        default=[],
        metavar="FIELD=HEADER",
        help="Map a canonical field to a source header; repeat as needed.",
    )
    check.add_argument(
        "--currency-precision",
        action="append",
        default=[],
        metavar="CODE=PLACES",
        help="Define precision for an additional currency; repeat as needed.",
    )
    check.add_argument(
        "--thousands-separator", choices=(",",), help="Accept comma-grouped amounts."
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run a command; return zero on report creation or two on input/output error."""
    args = _parser().parse_args(argv)
    try:
        result = check_invoices(
            args.input,
            sheet=args.sheet,
            history=args.history,
            history_sheet=args.history_sheet,
            thousands_separator=args.thousands_separator,
            columns=_pairs(args.column),
            currency_precision={
                key: int(value)
                for key, value in _pairs(args.currency_precision).items()
            },
        )
        write_report(result, args.output)
    except (
        ValueError,
        OSError,
        csv.Error,
        UnicodeError,
        DefusedXmlException,
        InvalidFileException,
        ParseError,
    ) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    print(f"Checked {len(result.findings)} rows; {result.group_count} review groups.")
    if result.history_rows_read is not None:
        print(f"History rows read: {result.history_rows_read}")
        print(f"History rows skipped: {result.history_rows_skipped}")
    for key, count in result.counts.items():
        print(f"{key}: {count}")
    print(f"Report saved: {args.output}")
    return 0
