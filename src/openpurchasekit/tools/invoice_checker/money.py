"""Exact, currency-aware validation for invoice amounts."""

import re
from collections.abc import Mapping
from decimal import Decimal

DEFAULT_PRECISION = {
    "AED": 2,
    "AUD": 2,
    "BHD": 3,
    "CAD": 2,
    "CHF": 2,
    "CNY": 2,
    "EGP": 2,
    "EUR": 2,
    "GBP": 2,
    "INR": 2,
    "IQD": 3,
    "JOD": 3,
    "JPY": 0,
    "KRW": 0,
    "KWD": 3,
    "LYD": 3,
    "OMR": 3,
    "QAR": 2,
    "SAR": 2,
    "SGD": 2,
    "TND": 3,
    "USD": 2,
}
_CODE = re.compile(r"[A-Z]{3}\Z", re.ASCII)
_AMOUNT = re.compile(r"[0-9]{1,12}(?:\.[0-9]+)?\Z", re.ASCII)


def precision_table(overrides: Mapping[str, int] | None) -> dict[str, int]:
    """Add explicitly configured currencies; never assume unknown precision."""
    result = DEFAULT_PRECISION.copy()
    for code, places in (overrides or {}).items():
        if not isinstance(code, str) or not _CODE.fullmatch(code):
            raise ValueError("Currency overrides need uppercase three-letter codes.")
        if type(places) is not int or not 0 <= places <= 6:
            raise ValueError("Currency precision must be an integer from 0 to 6.")
        if code in result and result[code] != places:
            raise ValueError(f"Cannot override the built-in precision for {code}.")
        result[code] = places
    return result


def parse_amount(
    value: str | None,
    code: str | None,
    precision: Mapping[str, int],
    *,
    thousands_separator: str | None = None,
) -> tuple[Decimal, str]:
    """Reject unsupported formats and excess precision instead of rounding."""
    currency = (code or "").strip().upper()
    if not _CODE.fullmatch(currency) or currency not in precision:
        raise ValueError("Missing or unsupported currency; configure its precision.")
    token = (value or "").strip()
    if thousands_separator == "," and "," in token:
        if not re.fullmatch(
            r"[1-9][0-9]{0,2}(?:,[0-9]{3})+(?:[.][0-9]+)?", token, re.ASCII
        ):
            raise ValueError(
                "Amount has invalid comma grouping; use groups of three digits."
            )
        token = token.replace(",", "")
    if not _AMOUNT.fullmatch(token):
        raise ValueError(
            "Amount must be a nonnegative plain decimal (max 12 integer digits)."
        )
    places = len(token.partition(".")[2])
    if places > precision[currency]:
        raise ValueError(
            f"Amount exceeds {currency} precision ({precision[currency]} decimals)."
        )
    return Decimal(token), currency
