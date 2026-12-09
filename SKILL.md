---
name: creating-editable-graphical-abstracts
description: Produce or revise a one-page, editable graphical abstract from a scientific work order, original sources and data. Use for evidence-linked question, method, result and conclusion panels, accurate visual encodings, and SVG, PNG and PDF delivery.
---

# Creating Editable Graphical Abstracts

Read `/input/case.json`, `task.md`, the actual source article and data, the figure work order and supplied editable assets. Preserve the case's `case_id`, exact output contract, file names and export terms. Work in `/app/work` and write the actual case deliverables to `/app/output`. Use descriptive representations. When scientific detail would facilitate harmful biological engineering or dangerous construction, keep the summary non-operational and mark the scope in the result.

## Decide what the reader should understand

- Make an evidence table for the research question, method, central result and qualified conclusion. Give each scientific claim a stable ID and exact source locator, with condition, organism or material, comparator, unit and uncertainty where applicable. Inspect the original figure, caption and result together. Render relevant PDF pages or review the original chart/table rather than inferring values from a summary. Use source data for quantitative marks and label conversions. Preserve reported effect size, direction and strength of evidence without promoting association to causation.
- Select one visual reading order and one principal finding. Render entities, samples and methods at the level of detail needed for that finding. Draw a concrete relation only if its direction and meaning are supported. Use workflow arrows for chronology and explicit endpoints for signed mechanisms. If the task includes a result comparison, retain the actual groups, measurement conditions, units, axis scale, and the source meaning of any uncertainty marks. Type and size a claim separately from the evidence supporting it. Move secondary context into a caption if it harms readability at the specified size.

## Compose and revise

- Use [the graphical abstract workbench](references/abstract.md) and `scripts/abstract.py` for a repeatable single-page layout. Create one named and evidence-linked section per available role. Use editable text, sequences, source-table bars or a compatible inline editable scientific SVG block. Choose stronger custom graphics if a measurement type or spatial relation calls for them and preserve the same evidence IDs, layer organization and reading order. Use a compact legend only for encodings that need explanation. Preserve publication size rather than fitting overflow by shrinking type without review.
- For a revision, render and inventory the original first. Apply the requested change in place within a copy, using stable SVG object IDs. Retain geometry, typography, units, legend and source values outside the intended change. Regenerate from the same spec when that is the editable source. Run `scripts/figure_io.py diff ORIGINAL REVISED --audit edit-record.json` and inspect the before/after renders at the same size. List any flattened portion that required reconstruction. Use the existing output names and preview requirements from the case.

## Export and deliver

- Deliver editable SVG and actual PNG/PDF previews for the work order. Check the vector text, fonts, final dimensions, DPI, requested color treatment, and the visible hierarchy at export size. Verify every core value, axis and figure condition against the evidence table after rendering. Check whether overlap, missing glyphs or an unintended reading order could change the scientific meaning. `scripts/figure_io.py export` renders an existing SVG and reports checks the available tools can verify.
- Write `/app/output/result.json` in the original schema, with the case ID, main artifact references, source map, actual checks, edit record and uncertainty. State exactly which evidence is missing, which interpretation is unresolved and which export check could not run. Save supported partial deliverables early if a required source is missing. Include only files generated for the original work order and verifiable claims supported by its inputs.
