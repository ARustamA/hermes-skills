---
name: office-export-pdf
description: Convert an Office document to PDF with LibreOffice.
version: 1.0.0
author: ARustamA (ported from the DeepSeek Harness office skill family)
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Office, PDF, Export, Conversion]
    category: productivity
    related_skills: [office, office-render]
---

# Export an Office document to PDF

Convert the final saved Office file to a new PDF with LibreOffice in headless mode.

## When to Use

Load this skill when the deliverable is a PDF produced from a `.docx`, `.xlsx` or `.pptx`.

## Prerequisites

`soffice` on PATH (Debian/Ubuntu: `apt-get install -y libreoffice-writer libreoffice-calc
libreoffice-impress`). The helper script is `scripts/office_convert.sh` inside this skill's
directory (`~/.hermes/skills/productivity/office-export-pdf/scripts/office_convert.sh`).

## How to Run

```text
scripts/office_convert.sh pdf <final-office-file> <new-file.pdf>
```

## Quick Reference

| Step | Command |
| --- | --- |
| Convert | `office_convert.sh pdf in.docx out.pdf` |
| Check | `head -c 5 out.pdf` starts with `%PDF-` |

## Procedure

Convert the final saved Office file to a new PDF in the working directory. Preserve the
source. Quote each input and output path. The helper runs LibreOffice with an isolated
temporary profile, so parallel conversions do not fight over the user profile.

Check the command result, the nonempty output and the `%PDF-` file signature, then report
that extent of validation. Unless the user requests deeper checks, do not search for PDF
readers, generate images or install tools to validate a conversion. Spreadsheet PDF pages
follow the workbook print settings; change those settings only when requested. Conversion
may differ from the native application's pagination or fonts.

## Pitfalls

- Converting an unchanged source twice wastes time and can produce a second copy; keep the
  first result.
- Do not use PDF export to investigate a failed preview: that is `office-render`'s job.

## Verification

Confirm the output exists, is nonempty and starts with `%PDF-`.

Deliver the requested PDF by stating its absolute path in the reply, keeping the file in
place. Only a request for images or visual inspection calls for `office-render`; load it
before that separate operation.
