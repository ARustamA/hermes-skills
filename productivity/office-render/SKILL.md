---
name: office-render
description: Render document pages to PNG and inspect the visual layout.
version: 1.0.0
author: ARustamA (ported from the DeepSeek Harness office skill family)
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Office, Rendering, Visual Check, PDF]
    category: productivity
    related_skills: [office, office-docx, office-xlsx, office-pptx]
---

# Document images and visual inspection

Render the saved deliverable to PNG pages and inspect them.

## When to Use

Load this skill for requested image exports, for visual inspection, and whenever the task is
about appearance: layout, spacing, sizing, alignment, fill colours or readability.

## Prerequisites

`soffice` on PATH and `pdftoppm` (poppler-utils). The helper script is
`scripts/office_convert.sh` inside this skill's directory
(`~/.hermes/skills/productivity/office-render/scripts/office_convert.sh`).

## How to Run

```text
scripts/office_convert.sh render <final-file> <new-directory> [pages] [dpi]
```

## Quick Reference

| Step | Command |
| --- | --- |
| All pages | `office_convert.sh render in.docx outdir` |
| Some pages | `office_convert.sh render in.docx outdir 1,3,4` |
| Resolution | `office_convert.sh render in.docx outdir "" 150` |
| Inspect | `vision_analyze` on each PNG |

## Procedure

Keep the saved deliverable in the working directory. For requested image exports, use the
requested output directory and retain the images. For inspection-only previews, create a
private, uniquely named temporary parent inside the working directory and pass a child path
that does not yet exist, for example `preview_root=$(mktemp -d "./.office-preview.XXXXXXXX")`
and `--output-dir "$preview_root/render"`. Retain the parent until the inspection finishes,
then remove only that parent, including after a failed render. Never use a fixed directory
name and never remove the working directory itself.

For DOCX, PPTX or PDF, batch the requested pages in one call. Worksheet numbers are not PDF
page numbers: render the sheet you actually changed. Inspect the final saved file, reuse
existing images for an unchanged source, and re-render only after requested source changes
or for previously unrendered regions. Change print areas or scaling only when the user
requests print layout.

Read the PNG files with `vision_analyze`. Check clipping, alignment, headings, table widths,
contrast, chart labels and number formats as relevant to the task. A successful command or
image read alone does not establish a usable preview; guessed text geometry does not
establish overflow.

## Pitfalls

- For populated content, a fully transparent or uniformly blank PNG is a renderer failure.
  Check once and do not reread the same image. Stop visual checks for the task immediately
  after a blank result and do not render again, even after editing the source.
- LibreOffice output can differ from Word, PowerPoint or Excel. Images do not certify
  animation or media playback, do not refresh formula caches in the source workbook, and do
  not guarantee native application fidelity.

## Verification

Report the inspection results in text. If the content and structure checks pass but the
visual check could not be completed, say exactly: "Content and structure checks passed;
visual inspection was not completed." Do not claim visual verification you did not perform,
and never link or embed removed previews.

Deliver requested files by stating their absolute paths in the reply. Do not deliver
inspection images or reports unless requested.
