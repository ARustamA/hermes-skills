---
name: office-docx
description: Create, read, edit and validate Word documents (.docx).
version: 1.0.0
author: ARustamA (ported from the DeepSeek Harness office skill family)
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Office, Word, DOCX, Documents]
    category: productivity
    related_skills: [office, office-render, office-export-pdf]
---

# Word documents

Use `python-docx` for DOCX creation and ordinary edits.

## When to Use

Load this skill to create, read or edit a `.docx` file, or to inspect an existing document
before changing it.

## Prerequisites

Follow an explicit user requirement for an environment or library. Otherwise use the office
virtualenv at `~/.hermes/venvs/office/bin/python`, which carries `python-docx`, `openpyxl`,
`python-pptx`, `XlsxWriter`, `Pillow` and `lxml`. Do not install packages into the system
interpreter for the default workflow. If the virtualenv is missing, fall back to another
configured environment and report a missing dependency only when it prevents the requested
operation.

Keep source scripts, intermediate files and final documents in the session working
directory; the Hermes installation and this skill directory are read-only resources. Use the
user's requested language and preserve an existing document's design unless a redesign is
requested.

Name Python scripts for their task, such as `edit_docx.py`; avoid module names such as
`inspect.py`, `docx.py` or `zipfile.py` that shadow imported libraries.

## How to Run

Run scripts with `terminal`, for example
`~/.hermes/venvs/office/bin/python edit_docx.py`.

## Quick Reference

| Task | Call |
| --- | --- |
| New document | `Document()` then `add_heading`, `add_paragraph`, `save()` |
| Read | `Document("in.docx")`, iterate `paragraphs` and `tables` |
| Edit text | set `paragraph.runs[i].text` |
| Visual check | `office-render` |
| PDF | `office-export-pdf` |

## Procedure

For text edits, locate the target by its text or position and inspect only its runs and
formatting. A title can be an ordinary paragraph without a Title style or a document-property
title. Update the relevant runs; assigning `paragraph.text` destroys run formatting. Save a
new file unless an in-place edit is requested. For ordinary text edits, do not unzip the
document, enumerate ZIP members, dump raw XML, or inspect core properties, headers or
footers unrelated to the target. Investigate these only for a concrete failure, an ambiguous
target, an unsupported feature, or an explicit user requirement. Rebuilding a document can
lose unsupported features.

Use paragraph styles for headings and body text. Size tables for the section that contains
them, and account for merged cells and nested tables. Cyrillic, CJK and other non-Latin text
may need an explicit `w:eastAsia` font assignment in addition to `run.font.name`; font names
alone do not establish glyph availability or rendered appearance.

For a new document:

```python
from docx import Document

document = Document()
document.add_heading("Project report", level=0)
document.add_paragraph("Summary", style="Heading 1")
document.add_paragraph("The requested findings go here.")
document.save("report.docx")
```

`python-docx` does not paginate or render documents. Do not represent ordinary replacement,
coloured text or comments as tracked changes. When real revisions or unsupported OOXML
features matter, preserve their package parts and verify the requested operation rather than
silently discarding them. When writing package parts directly, create a new ZIP and copy each
unchanged member once; appending a replacement member duplicates its name and corrupts the
package.

## Pitfalls

- Assigning `paragraph.text` wipes run-level formatting.
- A rebuilt document loses animation, comments and other unsupported features.
- python-docx cannot paginate: text may still overflow the page after the edit.

## Verification

Reopen the saved document with `python-docx` and verify the requested content, the related
formatting, and the unchanged content that must be preserved. When these checks pass, stop
validation and deliver the file. Do not add ZIP integrity checks, package inventories or
metadata inspection as routine final verification.

Deliver the result: state the final absolute path in your reply and keep the file in place.
When the channel supports attachments, attach the file itself instead of only naming it.

Load `office-render` for requested images or visual inspection. When styling, font colour,
spacing, sizing or text alignment is the requested edit, load `office-render` and inspect the
changed page even without a separate visual-check request, unless the user explicitly skips
rendering. For PDF output load `office-export-pdf`.
