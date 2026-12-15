# Graphical abstract workbench

## Runtime and outputs

### Fixed publication size

Add the following object to a working specification when the figure must fit this physical box. Set these values from the work order or the agreed acceptance check.

```json
"publication": {
  "width_mm": 85,
  "height_mm": 50.0892857143,
  "min_text_pt": 6
}
```

Run the same compose command. In publication mode the SVG viewBox uses points. The workbench tries paired question and method panels at measured widths, then a single-column stack. The result and conclusion each receive the full row. Row heights come from the undropped content. You can set `size_pt` for native body text and `height_pt` for a vector-only inline asset. The structure handles type size before geometry. Preview at the requested physical width and check fonts, glyph bounds and apparent weight independently after rendering. The measurement map carries the candidate, physical budget and actual row placements. The sample's 6 pt floor applies to that test only.

The publication renderer accepts inline vector artwork with native editable labels supplied as separate text blocks. Imported SVG text can inherit scale through its own transforms, so it triggers a named partial result. If a complete figure cannot fit, the command writes a partial map with attempted layouts, required height where computable, and affected sections or blocks. The SVG destination is untouched. Keep the original, record the missing constraint in the required case result and use separate output names when trying a revised size. Keep supported scientific content available in the source map.

The single-page compiler requires Python 3.9+ and uses the standard library. Use installed Inkscape 1.x, `rsvg-convert` 2.x, or CairoSVG 2.7+ for SVG-to-PNG/PDF rendering. CairoSVG also needs system Cairo. Poppler can inspect PDF page size and fonts and produce a separate visual preview. Select an installed typeface with all required glyphs and test the actual export at the intended publication size.

```sh
python3 /skills/weekly-skill/scripts/abstract.py /app/work/abstract.json --svg /app/output/abstract.svg --audit /app/output/content-map.json
python3 /skills/weekly-skill/scripts/figure_io.py export /app/output/abstract.svg --png /app/output/abstract.png --pdf /app/output/abstract.pdf --dpi 300 --audit /app/output/export-check.json
python3 /skills/weekly-skill/scripts/figure_io.py diff /app/work/original.svg /app/output/abstract.svg --audit /app/output/edit-record.json
```

Set `title`, `width`, `height`, `width_mm`, optional `subtitle`, `font`, and `columns` in the root spec. The reading order is row-major. `sections` contains one entry per role (`question`, `method`, `result`, `conclusion`) in that order, each with `id`, `role`, `title`, `evidence` and `blocks`. For an unavailable role use `missing_roles` with the reason, then preserve that reason in the case result. Choose `columns: 1`, `2`, `3` or `4` and canvas dimensions that give each section the width it needs. Record an explicit canvas size whenever it matters. The compiler fails on estimated text overflow; use shorter supported labels, split long text appropriately, or select a larger permitted layout. Independently inspect actual text after rendering because width estimates vary by font.

Each block has a stable `id`, `kind` and `evidence`. Supported kinds are:

- `text`: `text` and optional `size` in user units.
- `sequence`: ordered `steps` with individual `id`, `label` and `evidence`. The connectors imply method order. Use the nested SVG option for mechanism or topology.
- `bars`: `source`, `key_column`, `value_column`, `unit`, `rows`, and optional `unit_column`, `header_row` and `value_format`. `source` is a CSV or TSV path relative to the spec. `rows` gives the ordered source `key` and display `label` for each value, with individual evidence. Numeric values are read from existing source records. All selected records must share the declared unit when a unit column is used. Bar lengths share one linear baseline, including negative values, and exact source row and fields appear in the content map. Complex uncertainty, non-linear axes and matrix visualizations need a purpose-built scientific plot with equivalent source mapping.
- `intervals` is optional for work orders that require estimates and tabulated limits on one linear scale. Use the same source and row fields as `bars`, plus `lower_column`, `upper_column` and the exact source-supported `interval_label`. Supply `interval_column` when the table names the interval type in each row. `estimate_label` and increasing `axis_ticks` are optional. Keep the estimate and one editable endpoint when only one limit is reported. With both limits unreported, keep the estimate dot. The rendered legend defines `NA` as an unreported limit. The content map records each missing source field, and the main result should report the interval coverage as partial. `NA` describes a blank source cell. A boundless statistical interval or an estimate on the missing side would require separate source evidence. Malformed nonblank limits, contradictory bounds and unsupported interval types fail validation.
- `svg`: `source`, `height`, and source evidence for a local editable scientific SVG vector block. Give it a positive `viewBox`. Named objects are namespaced within the block and local references are rewritten. Use compatible self-contained geometry and live text with inline attributes. External links, stylesheets and imported scripts are rejected. Compose other diagrams directly if their original assets cannot be safely embedded while retaining their semantics or editability.

The evidence object maps IDs to `source`, `locator`, `statement` and optional `version` or `sha256`. Relative paths resolve from the spec. A source hash establishes a file version; a row or panel locator and actual source review establish what the evidence supports. Use the `content-map.json` to audit visible claims, table-derived values and inline SVGs. A nested SVG block retains its own scientific labels and may carry its own finer-grained evidence map when the case calls for it.

### Incomplete measurement tables

If the source defines a missing-value convention, specify its exact nonnumeric tokens in a bars block, for example `"missing_values": ["NA", ""]` and optionally `"missing_label": "未测"`. The graphic keeps the category and prints the label without a bar. The source map stores a null observation and its original row. Genuine zeros remain numeric and retain units. Select at least one measured value for a quantitative scale. Check the caption against the measured subset.

## Minimal synthetic example

This invented example is an interface test. Save the note as `study.txt` and the table as `measurements.csv`, adjacent to the example JSON.

```text
Question: compare the fictional reference and revised measurements under the same test condition.
Method: prepare both samples and record the instrument values with the same scale.
Result: the two values are in measurements.csv.
Conclusion: under this fictional test, the revised sample had the larger measured value.
```

```csv
sample,response,unit
reference,12,mV
revised,18,mV
```

```json
{
  "title":"A paired instrument comparison", "subtitle":"Synthetic example", "width":1120, "height":660, "width_mm":185,
  "evidence": {
    "q":{"source":"study.txt","locator":"line 1","statement":"Compare the two samples under the same condition."},
    "m":{"source":"study.txt","locator":"line 2","statement":"Prepare both samples and record on the same scale."},
    "r":{"source":"measurements.csv","locator":"rows 2–3, response and unit","statement":"The readings are 12 and 18 mV."},
    "c":{"source":"study.txt","locator":"line 4","statement":"The revised sample had the larger measured value under this condition."}
  },
  "sections":[
    {"id":"question","role":"question","title":"Compare two samples","evidence":["q"],"blocks":[{"id":"comparison","kind":"text","text":"How does the revised sample compare with the reference under the same condition?","evidence":["q"]}]},
    {"id":"method","role":"method","title":"Measure on a common scale","evidence":["m"],"blocks":[{"id":"method-flow","kind":"sequence","evidence":["m"],"steps":[{"id":"prepare","label":"Prepare samples","evidence":["m"]},{"id":"measure","label":"Record response","evidence":["m"]}]}]},
    {"id":"result","role":"result","title":"Measured signal","evidence":["r"],"blocks":[{"id":"signal","kind":"bars","source":"measurements.csv","key_column":"sample","value_column":"response","unit_column":"unit","unit":"mV","evidence":["r"],"rows":[{"key":"reference","label":"Reference","evidence":["r"]},{"key":"revised","label":"Revised","evidence":["r"]}]}]},
    {"id":"conclusion","role":"conclusion","title":"Larger recorded response","evidence":["c"],"blocks":[{"id":"claim","kind":"text","text":"The revised sample had a larger response under the stated condition.","evidence":["c"]}]}
  ]
}
```

Run the export commands with local example paths. The SVG shows four editable sections. The two bars encode 12 mV and 18 mV from rows 2 and 3, with a shared zero position. The JSON map records which source fields support the marks. A one-label revision can be checked using the SVG diff command and the actual previews.

## Rendered edit check

For an isolated caption edit preserve the reading order, the data rectangles and the zero line. Use the table-driven renderer for measurement changes. Match every displayed number and missing token to the source row, including partial intervals.

Before touching the source, record the requested object IDs and tight allowed regions on the original preview. Use fractions of the full canvas from its top left in the order left, top, right, bottom. Include room for the new label. For a single live text run, this example illustrates the interface on a synthetic drawing with the given ID and wording. Replace the ID, content, region and evidence locator with the actual work order.

```sh
python3 /skills/weekly-skill/scripts/edit_proof.py original.svg --id signal-value-71bf90935fc231d2 --replace "Reference" "Control" --region 0.02 0.465 0.27 0.565 --evidence "work order, local correction" --out /app/work/rev-01
```

For an existing revised copy, use `--candidate revised.svg` in place of `--replace OLD NEW`. Repeat `--id` for each expected modified object and `--region` for each approved area. The verifier expects exactly those modified IDs with unchanged surrounding structure. Intentional additions, removals and hierarchy changes need a separate structural review. One text correction must occur once inside a single editable run owned by the given ID. Use the nearest named child for nested labels.

Use a fresh output directory. Example checked output includes `edited.svg`, both versions of the PDF and PNG, and `revision.json` with the source digests, edited IDs, pixel bounds and outside-pixel count. Record the replacement in the content map and use the requested delivery filenames. Exit 2 means inspect the report or error first. Hidden changes, shared definitions affecting a distant object and unexpected structure require review. Do not expand an allowed region just to pass. Check the actual legend and any overlap inside the region.

The renderer dependencies are those of `figure_io.py export`. For visual comparison, Poppler pdftoppm compares PDF rasterizations. With no working Poppler, the script checks exported PNGs using Pillow or its built-in reader for non-interlaced 8-bit RGB/RGBA up to 12 million pixels. The report identifies the route used. Images with linked external resources require a self-contained working copy. Inspect any renderer warnings and separately check font embedding and the other delivery format.
