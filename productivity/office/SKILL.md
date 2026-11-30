---
name: office
description: Route Office and PDF work to the right workflow skill.
version: 1.0.0
author: ARustamA (ported from the DeepSeek Harness office skill family)
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Office, Documents, Spreadsheets, Presentations, PDF]
    category: productivity
    related_skills: [office-docx, office-xlsx, office-pptx, office-export-pdf, office-recalculate, office-render]
---

# Office task routing

Route Office and PDF work to the workflow skill that owns the operation, then load it with
`skill_view` (or run it as the matching slash command).

- Create, read, or edit a Word file: `office-docx`.
- Create, read, or edit a workbook: `office-xlsx`.
- Create, read, or edit a deck: `office-pptx`.
- Images, visual inspection, or a task about layout, spacing, sizing or alignment: `office-render`.
- Refresh spreadsheet formula results: `office-recalculate`.
- Export an Office file to PDF: `office-export-pdf`.

## When to Use

Load this router first for any `.docx`, `.xlsx`, `.pptx` or PDF task, so the operation skill
is chosen before any file is written.

## Prerequisites

Python: `~/.hermes/venvs/office/bin/python` with `python-docx`, `openpyxl`, `python-pptx`,
`XlsxWriter`, `Pillow`, `lxml`. Rendering and PDF export also need `soffice` on PATH and
`pdftoppm` from poppler-utils.

## Procedure

1. Identify the file type and the requested operation.
2. Load exactly one operation skill with `skill_view` and follow it end to end.
3. Verify the saved file with the matching Python library before delivering it.

Standalone rendering, PDF export and recalculation need only their own operation skill.
Honor requests to skip rendering: new files, content edits, formulas and incidental
formatting such as bold headers or number formats need no render unless visual inspection
is requested.

## Pitfalls

Do not mix libraries in one script: `python-pptx` does not read `.docx`, `openpyxl` does not
render, and LibreOffice output can differ from the native application's pagination.

## Verification

Reopen the saved file with the matching library and check the requested content, the
formatting that was asked for, and the content that had to stay unchanged.
