# Strict editable PowerPoint contract

Use this reference only when the user has requested a `.pptx`.

## Architecture

`figure-plan.json` is the source of truth. It should contain, at minimum:

- `canvas`: width, height, aspect ratio, margins, and background style.
- `panels`: panel IDs, bounds, fills, strokes, corner radii, and z-order.
- `texts`: exact strings, roles, bounds, font settings, alignment, and z-order.
- `nodes`: stable IDs, bounds, native container style, and optional SAM cutout asset.
- `edges`: stable IDs, source node, target node, routing, arrowheads, stroke style, and z-order.
- `legends`: native swatches, labels, and bounds.
- `icon_instances`: stable icon IDs, source asset paths, bounds, panel IDs, and z-order.
- `asset_review`: one decision for every object in `manifest.json`: `placed`, `native_substitute`, `duplicate`, or `false_positive`.
- `expected_picture_count`: the number of separate raster icon/photo objects that must appear in the PPT.
- `style.font`: must be `Arial`; every text entry must explicitly set `typeface: "Arial"`.

For a knowledge graph, every visible node and edge must map to a plan entry. For a workflow, every step, arrow, branch, and label must map to a plan entry.

## Required native object mapping

| Visual element | Required PowerPoint representation |
|---|---|
| Slide canvas or section fill | Slide background or native rectangle |
| Panel, frame, card, node container | Native shape |
| Title, label, caption, legend text | Native text box or shape text |
| Line, arrow, graph edge, separator | Native connector or line |
| Simple symbol that PowerPoint can draw | Native shape or icon vector |
| SAM-segmented illustration/icon | One separate transparent image object |
| Photograph or microscopy panel | Separate image object, without baked labels or arrows |

Create connectors before node objects so connectors are behind nodes. Keep all text searchable and selectable.

## Typography contract

- Use Arial for every visible title, subtitle, panel heading, body label, graph label, legend, footnote, number, and punctuation run.
- Set Arial explicitly on every native text object and run. Theme/default-only text is a failure because it can reopen as Aptos or another Office default.
- Do not mix Arial with Calibri, Aptos, Times New Roman, Arial Narrow, or theme font tokens such as `+mn-lt`.
- Keep generated icon assets text-free. If a raster asset contains necessary text, recreate that text as a native Arial text object and regenerate or crop the asset so the baked label is removed.
- For non-Latin labels that cannot be rendered adequately in Arial, stop and resolve translation/transliteration or an explicit exception with the user; never silently introduce a fallback font.

## Icon completeness contract

- Reconcile every `manifest.json` object with `asset_review`; do not leave objects unreviewed.
- Count meaningful icons in the visual reference panel by panel, including small graph nodes, source-document symbols, legend icons, and footer/outcome illustrations.
- Every item marked `placed` must have one `icon_instances` entry and one separate PPT picture object.
- Every `native_substitute` must identify the corresponding native shape or symbol. Generic color circles are not valid substitutes for semantically specific illustrations.
- Duplicates and false positives require a short reason. Do not classify an inconvenient or crowded icon as a false positive.
- Set `expected_picture_count` from the final placement ledger, not from the number of icons that happened to fit in the first draft.

## Raster icon quality contract

- SAM supplies a mask, not new image detail. Judge quality from the cutout's source pixels and final display size.
- Use lossless transparent PNG cutouts. Reject JPEG assets, opaque white boxes, clipped strokes, edge halos, and alpha channels with no transparent pixels.
- Require a minimum 128 px short side for reusable raster icons. Prefer 256–512 px for normal colored illustrations and 512×512 for regenerated detailed icons.
- Require at least 300 effective DPI at the final figure size. Calculate each axis as `source pixels / (display units / canvas.coordinate_dpi)` and use the lower value.
- Set `canvas.coordinate_dpi` to 96 for Artifact Tool/PPT pixel coordinates unless the authoring system explicitly uses another scale.
- Never solve a failed audit by interpolation-only enlargement. Regenerate the isolated icon with Image2 using the original crop as a style/semantic reference, then rerun local SAM3.
- Keep simple lines, arrows, nodes, and geometric database symbols native when that provides sharper output without losing the requested visual meaning.

Run before PPT assembly:

```powershell
python "<skill-dir>/scripts/audit_icon_quality.py" `
  "<artifact-dir>/manifest.json" `
  --figure-plan "<artifact-dir>/figure-plan.json" `
  --min-short-side 128 `
  --min-effective-dpi 300 `
  --require-plan-placement `
  --json-out "<artifact-dir>/icon-quality-audit.json"
```

## Absolute prohibitions

- No full-slide or near-full-slide image may carry framework, text, boxes, graph edges, arrows, or labels.
- Do not insert `source.png`, `background.png`, `preview.png`, `contact_sheet.png`, or a flattened rendering of `editable.svg` as the diagram background.
- Do not erase icons from an AI-generated full figure, place the erased picture behind cutouts, and call the result editable.
- Do not use a screenshot of a diagram as a substitute for native reconstruction.
- Do not group the entire slide into one SVG/image object when the user requested editable PowerPoint content.
- Do not omit failed audit results or soften the failure by describing a raster slide as “partially editable.”

A user-provided photograph or texture may cover a large region only when it is genuinely photographic/decorative and contains no diagram structure or text. Such exceptions must be explicitly documented and allow-listed during audit.

## Authoring sequence

1. Confirm the user's PPT choice. If yes, settle the template/aspect ratio or use the stated 16:9 default.
2. Create and validate `figure-plan.json` before composing the slide.
3. Generate only the illustration/icon assets that cannot be drawn natively.
4. Segment those assets locally with SAM3 and select accepted cutouts.
5. Complete `asset_review`, `icon_instances`, `expected_picture_count`, display bounds, and `canvas.coordinate_dpi` before composing the slide.
6. Run the raster icon quality audit. Regenerate and resegment every failed placed icon.
7. Invoke the Presentations skill. Use its required PowerPoint authoring stack; never use `python-pptx`.
8. Draw canvas and panels, then connectors, then node containers, then cutout images, then native text/legends.
9. Render every slide and compare it with the reference panel by panel; verify icon, node, edge, legend, and outcome counts.
10. Run strict object audit with expected text, edge, picture, and Arial-font requirements.
11. Run the Presentations skill's overlap and overflow checks.
12. Deliver only after every check passes.

## Strict audit interpretation

Run:

```powershell
python "<skill-dir>/scripts/audit_ppt_editability.py" `
  "<output.pptx>" `
  --strict-diagram `
  --min-native-shapes <expected-native-shape-count> `
  --min-native-text <expected-text-box-count> `
  --min-connectors <expected-edge-count> `
  --min-pictures <expected-picture-count> `
  --required-font Arial `
  --json-out "<artifact-dir>/ppt-editability-audit.json"
```

The strict audit fails when:

- a picture exceeds the permitted slide-area coverage;
- all non-allow-listed pictures together occupy too much slide area, which also catches a flattened background split into tiles;
- native shapes are fewer than expected;
- native text boxes are fewer than expected;
- native connectors are fewer than expected; or
- separate picture objects are fewer than the accepted icon/photo placements in `figure-plan.json`; or
- any native text object lacks an explicit Arial typeface or contains another explicit font; or
- the slide contains images but no native shapes or text.

Set expected counts from `figure-plan.json`, not from what happened to be generated. If a legitimate photographic exception exists, pass its exact picture name or media target through `--allow-large-picture` and record the reason in the deliverable notes.
