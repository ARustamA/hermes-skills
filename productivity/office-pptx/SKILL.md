---
name: office-pptx
description: Create, read, edit and validate PowerPoint decks (.pptx).
version: 1.0.0
author: ARustamA (ported from the DeepSeek Harness office skill family)
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Office, PowerPoint, PPTX, Presentations]
    category: productivity
    related_skills: [office, office-render, office-export-pdf]
---

# PowerPoint presentations

Use `python-pptx` to inspect or modify an existing presentation.

## When to Use

Load this skill to create, read or edit a `.pptx` deck.

## Prerequisites

Follow an explicit user requirement for an environment or library. Otherwise use the office
virtualenv at `~/.hermes/venvs/office/bin/python`, which carries `python-docx`, `openpyxl`,
`python-pptx`, `XlsxWriter`, `Pillow` and `lxml`. Do not install packages into the system
interpreter for the default workflow. If the virtualenv is missing, fall back to another
configured environment and report a missing dependency only when it prevents the requested
operation.

Keep scripts and output files in the session working directory. Match the requested slide
language and the supplied presentation's design when editing it.

Name Python scripts for their task, such as `edit_pptx.py`; avoid module names such as
`inspect.py`, `pptx.py` or `zipfile.py` that shadow imported libraries.

## How to Run

Run scripts with `terminal`, for example
`~/.hermes/venvs/office/bin/python edit_pptx.py`.

## Quick Reference

| Task | Call |
| --- | --- |
| New deck | `Presentation()`, `add_slide(layouts[6])`, `save()` |
| Read | iterate `presentation.slides`, `shape.text_frame` |
| Chart | `CategoryChartData`, `add_chart(XL_CHART_TYPE...)` |
| Visual check | `office-render` |

## Procedure

Inspect slide layouts, text runs, images, tables and charts before editing. Change only the
requested content, preserve mixed text formatting, and save to a new file unless the user
requests an in-place edit. Rebuilding slides can discard unsupported animation, SmartArt or
other extension content.

For a new deck:

```python
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt

presentation = Presentation()
presentation.slide_width = Inches(13.333)
presentation.slide_height = Inches(7.5)
slide = presentation.slides.add_slide(presentation.slide_layouts[6])
title = slide.shapes.add_textbox(Inches(0.6), Inches(0.4), Inches(12), Inches(0.8))
run = title.text_frame.paragraphs[0].add_run()
run.text = "Quarterly report"
run.font.size = Pt(30)
data = CategoryChartData()
data.categories = ["Q1", "Q2"]
data.add_series("Revenue", [12, 18])
slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,
                       Inches(0.8), Inches(1.6), Inches(11.5), Inches(4.8), data)
presentation.save("report.pptx")
```

Use `Inches` or `Cm` for positions and sizes and `Pt` for font sizes. Paragraph alignment
does not move a text box: when a title must be centered on the slide, center both its
paragraph and the text box against `presentation.slide_width`, then reopen to verify both. A
native chart's embedded workbook is part of the deliverable and must contain the intended
data. Library support for writing PPTX is not a rendering engine or a guarantee that every
PowerPoint feature survives editing.

## Pitfalls

- Rebuilding a slide drops animations and SmartArt.
- Text can overflow the slide silently: python-pptx does not measure text.
- An edited chart keeps its embedded workbook only if the chart object is edited, not replaced.

## Verification

Reopen the saved presentation with `python-pptx` to verify the requested slide count,
content, formatting, chart data and notes, including unchanged content that must be
preserved. These checks do not establish text fit, readable contrast or rendering fidelity.

Deliver the result: state the final absolute path in your reply and keep the file in place.
When the channel supports attachments, attach the file itself instead of only naming it.

Creating a file or changing content with incidental basic formatting does not require
additional operations. Load `office-render` for requested images or visual inspection and for
appearance-focused styling, spacing, sizing or alignment changes unless the user explicitly
skips rendering. For PDF output load `office-export-pdf`.
