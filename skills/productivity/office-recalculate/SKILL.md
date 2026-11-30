---
name: office-recalculate
description: Refresh spreadsheet formula caches and verify the values.
version: 1.0.0
author: ARustamA (ported from the DeepSeek Harness office skill family)
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Office, Excel, Formulas, Recalculation]
    category: productivity
    related_skills: [office, office-xlsx]
---

# Recalculate spreadsheet formulas

Refresh the cached results of workbook formulas with LibreOffice in headless mode.

## When to Use

Load this skill when a workbook must carry fresh calculated values, or when a formula was
written and its result is needed.

## Prerequisites

`soffice` on PATH. The helper script is `scripts/office_convert.sh` inside this skill's
directory (`~/.hermes/skills/productivity/office-recalculate/scripts/office_convert.sh`).
Python: `~/.hermes/venvs/office/bin/python` with `openpyxl`.

## How to Run

```text
scripts/office_convert.sh recalc <workbook.xlsx> <recalculated.xlsx>
```

## Quick Reference

| Step | Command |
| --- | --- |
| Recalculate | `office_convert.sh recalc in.xlsx out.xlsx` |
| Read cached values | `load_workbook("out.xlsx", data_only=True)` |
| Read formulas | `load_workbook("out.xlsx", data_only=False)` |

## Procedure

Keep the original workbook and write a new file in the working directory. Quote each input
and output path. The helper starts LibreOffice with a throwaway profile whose
`OOXMLRecalcMode` is set to always recalculate, converts the workbook to xlsx, and moves the
result into place. Formulas are preserved; only the cached results are refreshed.

Verify the saved result with `openpyxl`, using the office virtualenv. Open it with both
`data_only=False` and `data_only=True`. Check that formulas survive and that cached results
match the requested logic, expected totals and cell types. Check required unchanged sheets,
styles and data. Recalculation does not validate business logic or guarantee Excel-specific
feature compatibility.

## Pitfalls

- Without the recalculation setting, LibreOffice keeps the stale cache and the output looks
  unchanged.
- `data_only=True` on a workbook that was never recalculated returns `None` for formula
  cells: that is a missing cache, not a zero.

## Verification

Confirm that the formula string is still present and that the cached value equals the
expected result. If no supported recalculation engine is available or the command fails,
preserve the workbook and explain that calculated values could not be refreshed. Never
replace requested formulas with constants and never present stale or absent caches as fresh
results.

Deliver the verified output by stating its absolute path in the reply, keeping the file in
place.
