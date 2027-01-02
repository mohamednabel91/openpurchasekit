# OpenPurchaseKit

**Version:** 0.4.0 (development)

Open-source, local-first tools for procurement professionals. Analyze and check
procurement exports without transferring business data to an online service or
replacing the existing ERP. Contributions from developers and procurement
professionals are welcome.

## Features

- Invoice Checker: identify possible duplicate invoice references and conflicting
  amounts or currencies, with a reason and the original row number.
- Flag similar invoice references that differ only in letter case, spaces, dashes,
  slashes or dots.
- Import UTF-8 CSV and XLSX. Map the four required fields to existing headers.
- Export new CSV or XLSX review reports without overwriting the source or an
  existing report.
- Use exact decimal amounts, with explicit currency precision. No automatic
  payment, deletion or round-off.
- Accept comma-grouped amounts such as `1,250.000` with the optional
  `--thousands-separator ","` setting.
- Compare new invoices against a separate history file for duplicate review.
- Command-line interface and reusable Python API. No account, database or network
  service is required to run the tool after installation.

## Latest Updates

### Invoice history and report summary (v0.4.0, development)

- New `--history` option compares new invoices with a file of previously recorded
  ones, so an invoice that was already entered or paid is flagged for review. The
  reason gives the matching rows in the history file (#15).
- XLSX reports now have a second sheet, `Summary`, with the number of rows checked,
  review groups and each status (#14).
- Tests now run on Ubuntu as well as Windows (#12).
- Results without `--history` are unchanged.

Thanks to [@yashdagar56](https://github.com/yashdagar56) for contributing #12 and #15,
and to [@itshussainsprojects](https://github.com/itshussainsprojects) for #14.

### Related invoice groups and PyPI release (v0.3.0, development)

- When two or more exact groups from the same supplier have similar references, each
  group's reason now names the related groups: up to five, then the number of any
  others (#8). Statuses, groups and counts are unchanged.
- First release on PyPI: install with `pip install openpurchasekit`.

Thanks to [@DushsK](https://github.com/DushsK) for contributing #8.

### Reference matching and grouped amounts (v0.2.0, development)

- `similar_reference` now also ignores slashes and dots, so `INV/001` and `INV.001`
  are flagged as similar to `INV-001` (#6).
- New `--thousands-separator ","` option accepts comma-grouped amounts. It is off by
  default (#7).
- When the option is off, the reason for a correctly grouped amount now suggests it.
  The row stays invalid.

Thanks to [@yashdagar56](https://github.com/yashdagar56) for contributing #6 and #7.

### Packaging and CI maintenance (v0.1.1, development)

- Installation and CI configuration only; the tool's behavior is unchanged.
- License metadata uses the current SPDX format, which requires setuptools 77 or
  newer at build time. GitHub Actions were updated to their current major versions.

### First tool (v0.1.0, development)

- Invoice reference grouping, validation, exact decimal handling, column mapping
  and report export.
- Amounts and whole-number references saved as numbers by Excel are read exactly.
- Invalid rows keep their source values in the report, next to the reason.
- New `similar_reference` status for differently formatted invoice references.

## Installation / Getting Started

Requires Python 3.12 or newer.

```console
pip install openpurchasekit
```

Check a file of invoices and write a review report:

```console
openpurchasekit check-invoices invoices.csv --output review.xlsx
```

`invoices.csv` is your own export, in the format shown under "Expected input", or the
[sample file](https://github.com/mohamednabel91/openpurchasekit/blob/main/examples/invoices.csv).

### Development setup

From the repository root, on PowerShell 7:

```powershell
.\setup_env.ps1
.\.venv\Scripts\python.exe -m openpurchasekit --help
New-Item -ItemType Directory -Path exports -Force
.\.venv\Scripts\python.exe -m openpurchasekit check-invoices examples\invoices.csv --output exports\review.xlsx
```

If the `py` launcher cannot find Python, pass the installed interpreter using
`-PythonExe` when running `setup_env.ps1`. On other platforms, create a venv,
activate it, then run `python -m pip install -r requirements-dev.txt` followed
by `python -m pip install -e .`.

### Expected input

```csv
supplier_id,invoice_number,amount,currency
SUP-A,INV-001,150.123,KWD
SUP-A,INV-001,150.123,KWD
SUP-B,INV-001,75.50,USD
```

For different headers, repeat `--column FIELD=HEADER`, for example
`--column "supplier_id=Vendor ID"`. For XLSX, select a sheet with `--sheet`;
otherwise the first sheet is read. Formula cells, missing required values and
unsupported amounts are flagged as invalid instead of interpreted.

In XLSX, supplier IDs and invoice numbers can be text or whole numbers of up to
15 digits; the number `1001` matches the text `1001`. Fractions, dates and longer
numbers are invalid. Store references as text to preserve leading zeroes: a
numeric cell that only displays `00123` through its number format is read as
`123`. Numeric amounts are read as the shortest decimal for the stored value, so
150.123 is accepted although Excel saves it as `150.12299999999999`. Calculation
residue such as `0.30000000000000004` is not rounded and stays invalid.

Built-in precision covers AED, AUD, BHD, CAD, CHF, CNY, EGP, EUR, GBP, INR,
IQD, JOD, JPY, KRW, KWD, LYD, OMR, QAR, SAR, SGD, TND and USD. Additional
currencies require an explicit setting such as `--currency-precision XTS=4`
(illustrative only). A built-in currency's precision cannot be changed.
The checker accepts nonnegative plain decimal amounts of up to 12 integer
digits by default; scientific notation, negative credit notes and excess precision
are not supported. Opt in to comma grouping with `--thousands-separator ","`
(or `check_invoices(path, thousands_separator=",")` in Python). Correct grouping
such as `1,250.000` (KWD) is accepted; `12,50.000`, `0,123` and mixed separators
remain invalid. Quote grouped CSV fields. In XLSX, only text cells use this option;
numeric cells are unchanged. Integer and currency precision limits still apply,
and invalid rows keep their original amount. The maximum input size is 30 MiB, with
100,000 data rows, 100 columns and additional XLSX archive limits.

### Check against invoice history

```console
openpurchasekit check-invoices new.csv --history paid.csv --output review.xlsx
```

History contains previously recorded invoices. Only new rows are reported.
Reasons distinguish exact and similar history references, naming up to five
rows in total and counting the others.

Both files use the same column mapping, currency precision, amount options
and input limits. Use `--history-sheet` for an XLSX history worksheet.
History rows read and skipped appear in the CLI and Excel Summary;
invalid history rows are skipped. Python accepts
`check_invoices(new_path, history=paid_path)`; both history counts are `None`
without history.

Keep new invoices out of history or matching rows may be flagged. Both
source files must be separate and remain unchanged. Review findings manually.

### Python API

```python
from pathlib import Path

from openpurchasekit import check_invoices, write_report

report = check_invoices("examples/invoices.csv")
print(report.counts)
Path("exports").mkdir(exist_ok=True)
write_report(report, "exports/review.csv")
```

For real business records, use a separate local data location outside the
repository and keep resulting reports there. The ignored `data/`, `inputs/`,
`output/` and `exports/` folders can be used for local work, but are not a
security boundary. Review changes before committing; only synthetic fixtures
belong in a public repository.

**Interpretation:** Exact matching is case-sensitive after trimming outside
whitespace. For rows with the same supplier and invoice reference, matching
amount and currency are labelled `possible_duplicate`; differing values produce
`identity_conflict`. Neither is proof of duplicate payment or fraud. Invalid
rows are excluded from grouping and show their source values for review, without
nonprintable characters and limited to 200 characters per value. Rows with an
incorrect number of cells show only the row number and reason. `clear` only
means no matching or similar reference among valid rows in the supplied file or,
if provided, the history file. It
does not establish that an invoice is valid or approved. Review results
manually. Excel invoice review stores source values as text for exactness and to prevent
formula execution; potentially formula-like CSV values are prefixed with an
apostrophe for spreadsheet safety.

XLSX reports open on the `Invoice Review` sheet. The second sheet, `Summary`,
shows the number of rows checked, distinct review groups and every status count
(including zero counts), with explanations and a manual-review reminder.
These totals match the CLI output. CSV reports remain a single review table.

**Similar references:** After exact matching, a remaining row is labelled
`similar_reference` when the same supplier has another invoice reference that
differs only in letter case, spaces, dashes, slashes or dots, such as `INV-001`
and `inv 001`. The reason names a similar row and states whether amount and
currency match. Similar rows use separate `S0001` groups; exact matches keep their
own status and `G0001` group. When two or more exact groups have similar references
for the same supplier, each group's reason also identifies up to five other
groups and the number of additional related groups, when present. These are
review hints only; they do not merge groups or change statuses or counts.
Supplier IDs must still match exactly. This is a prompt for review, not a
duplicate finding: different references such as `1-11`
and `11-1` can be flagged. Differences in zeroes, such as `INV-1` and `INV-001`,
are not detected.

## Project Structure

```text
src/openpurchasekit/
  core/               Input readers
  tools/              Procurement check implementations
  reports/            Report writers
tests/                Automated tests
examples/             Synthetic example inputs
docs/                 Design and contribution guidance
.github/              CI and contribution templates
```

## Tech Stack

- Python 3.12+, pip, setuptools
- openpyxl for Excel, defusedxml for safe XML parsing
- Ruff and pytest

## Testing

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pytest
```

A GitHub Actions workflow is configured to run these checks on every pull request
and every push to `main`.

## Contributing

Start with
[CONTRIBUTING.md](https://github.com/mohamednabel91/openpurchasekit/blob/main/CONTRIBUTING.md).
For future tools, see the
[roadmap](https://github.com/mohamednabel91/openpurchasekit/blob/main/docs/roadmap.md).
Never submit real procurement records or credentials.

## Version History

- v0.4.0 (development) — optional history file for finding invoices that were already
  recorded (#15), and a `Summary` sheet in XLSX reports (#14).
- v0.3.0 (development) — reasons for exact groups now name related groups with
  similar references (#8); first release on PyPI.
- v0.2.0 (development) — slashes and dots in similar references, optional comma
  grouping for amounts, and a clearer reason for grouped amounts.
- v0.1.1 (development) — installation and CI configuration only; no change in tool
  behavior.
- v0.1.0 (development) — initial Invoice Checker, CLI, Python API and report export.

## License

MIT — see [LICENSE](https://github.com/mohamednabel91/openpurchasekit/blob/main/LICENSE).

## Author

**Mohamed Nabel** — Procurement & Operations Professional | Python Automation

[GitHub](https://github.com/mohamednabel91) | [LinkedIn](https://www.linkedin.com/in/mohamed-nabel-abdeldayem-b80174a5) | [Website](https://mohamed-nabel.pages.dev/)
