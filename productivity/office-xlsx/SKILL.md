---
name: office-xlsx
description: Read, create and validate Excel workbooks and formulas (.xlsx).
version: 1.0.0
author: ARustamA (ported from the DeepSeek Harness office skill family)
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Office, Excel, XLSX, Spreadsheets, Formulas]
    category: productivity
    related_skills: [office, office-render, office-recalculate, office-export-pdf]
---

# Excel workbooks

Use `openpyxl` for existing XLSX workbooks and targeted cell or style changes.

## When to Use

Load this skill to read, create or edit a workbook, and whenever formulas are written.

## Prerequisites

Follow an explicit user requirement for an environment or library. Otherwise use the office
virtualenv at `~/.hermes/venvs/office/bin/python`, which carries `python-docx`, `openpyxl`,
`python-pptx`, `XlsxWriter`, `Pillow` and `lxml`. Do not install packages into the system
interpreter for the default workflow. If the virtualenv is missing, fall back to another
configured environment and report a missing dependency only when it prevents the requested
operation.

Keep scripts, working files and outputs in the session working directory. Save to a new
workbook unless the user requests an in-place edit.

Name Python scripts for their task, such as `edit_xlsx.py`; avoid module names such as
`inspect.py`, `openpyxl.py` or `pandas.py` that shadow imported libraries.

## How to Run

Run scripts with `terminal`, for example
`~/.hermes/venvs/office/bin/python edit_xlsx.py`.

## Quick Reference

| Task | Call |
| --- | --- |
| New workbook | `Workbook()`, `sheet.append(row)`, `save()` |
| Read | `load_workbook("in.xlsx", data_only=False)` |
| Cached values | `load_workbook("in.xlsx", data_only=True)` |
| Fresh formula results | `office-recalculate` |
| Visual check | `office-render` |

## Procedure

Use `openpyxl` for existing XLSX workbooks and targeted cell or style changes. Load with
`data_only=False` when formulas must survive. Inspect sheet names, the affected cell types,
formulas, styles, merged ranges and referenced ranges before editing. Check the saved file by
reopening it, including unchanged content that the request requires preserving.

Use pandas for data analysis and transformations. A DataFrame is not the workbook: exporting
it over an existing file can lose sheets, formulas, charts and formatting. Write analysis
results back to the intended ranges with `openpyxl`. `XlsxWriter` can create new workbooks,
but cannot read or modify existing ones.

For a new workbook:

```python
from openpyxl import Workbook
from openpyxl.styles import Font

workbook = Workbook()
sheet = workbook.active
sheet.title = "Revenue"
for row in [("Quarter", "Revenue"), ("Q1", 12), ("Q2", 18), ("Total", "=SUM(B2:B3)")]:
    sheet.append(row)
for cell in sheet[1]:
    cell.font = Font(bold=True)
sheet.column_dimensions["A"].width = 18
sheet.column_dimensions["B"].width = 18
workbook.save("report.xlsx")
```

Preserve numbers, dates, booleans and identifiers as the intended cell types; formatting is
not a type conversion. For modifications, load the existing file with
`openpyxl.load_workbook("input.xlsx", data_only=False)`, change the requested ranges, and save
a separate result. Avoid a DataFrame round trip when workbook features must survive.

Writing a formula does not calculate its result. openpyxl and XlsxWriter do not evaluate
formulas; `data_only=True` returns cached values that may be absent or stale. When calculated
results must be refreshed, load `office-recalculate`. Do not replace requested formulas with
constants or report stale values as newly calculated results.

Do not rename `.xls`, `.xlsb`, encrypted files or macro-enabled files to `.xlsx`. They need an
appropriate supported operation. `keep_vba=True` can preserve VBA package content in an XLSM
workflow, but does not execute or edit macros and does not guarantee every advanced workbook
feature survives. Preserve the original and verify such requirements explicitly.

## Pitfalls

- `data_only=True` on a file that was never opened in Excel returns `None`, not a value.
- pandas round trips drop formulas, charts and styles.
- Renaming a legacy `.xls` to `.xlsx` does not convert it.

## Verification

Reopen the saved workbook with `openpyxl` and verify the requested sheet names, values,
types, formulas, styles and totals against the source data, including unchanged content that
must be preserved. These checks do not calculate formulas or judge workbook appearance.

Deliver the result: state the final absolute path in your reply and keep the file in place.
When the channel supports attachments, attach the file itself instead of only naming it.

Load `office-render` for requested images or visual inspection and whenever the user's
primary task targets appearance, including cell fill colours, text alignment, spacing or
sizing. New workbooks and data or formula edits do not require rendering solely because
they include incidental basic formatting.

Load `office-recalculate` when refreshed calculated values are needed and
`office-export-pdf` for PDF output. Deliver after the requested data checks pass and the
required operations finish.
