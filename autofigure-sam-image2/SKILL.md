---
name: autofigure-sam-image2
description: Generate or edit scientific figures with Codex ImageGen/Image2, use local SAM3 only for segmentation, export masks and transparent cutouts, assemble a locally editable layered SVG, and optionally build a genuinely editable PowerPoint whose canvas, frames, text, and connectors are native PowerPoint objects. Use for AutoFigure-style academic diagrams, method schematics, knowledge graphs, Image2-to-SAM workflows, local-only figure decomposition, editable PPT output, or requests mentioning AutoFigure-Edit, SAM3, editable scientific figures, Image2, and no API.
---

# AutoFigure SAM + Image2

Build an AutoFigure-style scientific illustration without provider APIs. Use Codex ImageGen/Image2 for raster generation and local SAM3 masks for every segmentation and background-removal operation. When PowerPoint is requested, reconstruct the diagram from a semantic plan; never disguise a flattened image as an editable slide.

## Hard boundaries

- Do not call the OpenAI Images API, OpenRouter, Gemini, fal.ai, Roboflow, or another remote generation/segmentation endpoint.
- Use the built-in image-generation tool for generation or visual edits. It is the Image2 stage in this workflow.
- Run SAM3 with the local backend only. Never silently fall back to an API when local SAM3 is unavailable.
- Derive alpha directly from SAM3 masks. Do not load RMBG-2.0 or another background-removal model.
- Explain that `editable.svg` contains editable raster object layers; it does not automatically vectorize text or paths.
- A PowerPoint is editable only when its canvas, panels, frames, labels, lines, arrows, and connectors are native PowerPoint objects. Separate SAM cutout icons may remain images.
- Editability must not reduce visual or semantic completeness. Do not replace a detailed source icon, graph node, legend symbol, or outcome illustration with a generic circle merely to pass the native-object audit.
- SAM masks do not create detail. Do not enlarge a low-resolution cutout and describe it as a high-quality icon. Any placed raster icon must pass the pixel-size, transparency, and effective-DPI audit.
- Use Arial for every final figure title, panel label, annotation, legend, number, and native PowerPoint/SVG text object. Do not permit Aptos, Calibri, Times New Roman, theme-font placeholders, or silent fallback fonts. If supplied non-Latin text cannot be represented acceptably in Arial, resolve the language with the user before authoring.
- Never use `source.png`, `background.png`, `preview.png`, a flattened `editable.svg`, or another whole-canvas raster as a content-bearing PowerPoint background.
- Never erase or paint over icons in an AI image and present the remaining raster as an editable PowerPoint framework. If native reconstruction is not possible, stop and tell the user instead of producing a fake editable deck.

## Mandatory delivery question

Immediately after reading the brief, ask:

> 是否同时生成可编辑 PowerPoint（.pptx）？

Pause the workflow until the user answers. Do not ask again when the same prompt already explicitly requests or declines PPT output. If the answer is yes and no template or slide ratio is supplied, use a clean 16:9 slide and state that assumption.

## Workflow

1. Establish the figure brief.
   - Accept method text, a figure specification, or an existing raster figure.
   - Preserve exact scientific relationships, labels, directionality, units, and panel order.
   - If factual content is underspecified, resolve the content before generating the image.
   - Record whether the user requested PPT according to the mandatory delivery question.

2. Create the semantic source of truth.
   - Write `figure-plan.json` before image generation or PPT authoring.
   - Include canvas size, panels, native shapes, exact text, nodes, edges, coordinates, style tokens, z-order, and the icon asset assigned to each node. Set `style.font` and every text object's `typeface` to `Arial`.
   - Include `icon_instances`, `expected_picture_count`, and an asset-review entry for every SAM object: `placed`, `native_substitute`, `duplicate`, or `false_positive`. Give a reason for every status except `placed`. Record `canvas.coordinate_dpi` (normally 96) and each icon's final display bounds so effective DPI can be calculated.
   - Use this plan—not pixels in the generated figure—to author any editable PPT.
   - For knowledge graphs and workflows, assign stable IDs to every node and edge and record edge endpoints explicitly.

3. Generate or edit raster assets with Image2.
   - Use the built-in image-generation tool, not a shell script or HTTP API.
   - When PPT is not requested, a composed flat scientific schematic may be generated for the SVG/SAM workflow.
   - When PPT is requested, prefer isolated icon sheets or individual illustrations on a solid white background with generous spacing, high contrast, minimal texture, and no text, arrows, frames, or panel structure baked into the icon image.
   - When generating or replacing a detailed icon, use a 512×512 isolated asset when practical. For icon sheets, use 2048×2048 with no more than 9–16 well-separated icons; do not compress dozens of icons into one sheet.
   - Keep Image2 assets text-free whenever labels will appear in the final figure. Add final labels as native Arial text so the font can be verified; do not rely on Image2 to imitate Arial.
   - A whole composed Image2 figure may be retained as a visual reference, but it must never be inserted into the PPT as the slide's diagram layer.
   - Keep a local PNG path for the next step. If the generated result is not available as a local file, materialize it in the task workspace before continuing.

4. Check the local runtime.

   ```powershell
   python "<skill-dir>/scripts/check_local.py"
   ```

   The personal installation is defined in [references/local_runtime.json](references/local_runtime.json). Read [references/setup.md](references/setup.md) only if the check fails or the runtime must be moved. Never add a Hugging Face token to either file.

5. Segment and package the raster assets.

   ```powershell
   python "<skill-dir>/scripts/run_local.py" `
     --input "<stage-1.png>" `
     --output-dir "<artifact-dir>" `
     --prompts "icon,person,robot,animal,device,diagram element" `
     --min-score 0.45 `
     --dedupe-iou 0.85
   ```

   The launcher always passes the configured local `sam3.pt` and disables Hugging Face downloads inside inference.

   Choose short noun-phrase prompts that name visual objects, not layout instructions. Add domain terms such as `cell`, `molecule`, `server`, `database`, or `sensor` when relevant.

   Audit the cutouts before assembly:

   ```powershell
   python "<skill-dir>/scripts/audit_icon_quality.py" `
     "<artifact-dir>/manifest.json" `
     --figure-plan "<artifact-dir>/figure-plan.json" `
     --min-short-side 128 `
     --min-effective-dpi 300 `
     --require-plan-placement `
     --json-out "<artifact-dir>/icon-quality-audit.json"
   ```

   Treat a failed quality audit as blocking. If the source icon is too small, use its crop only as a semantic/style reference, regenerate that individual icon at high resolution with Image2, rerun local SAM3, update the plan and manifest, and rerun the audit. Do not use ordinary interpolation or AI super-resolution as a substitute for faithful icon regeneration.

6. Perform visual QA.
   - Inspect `preview.png` and `contact_sheet.png` with the local image viewer.
   - Compare object count, mask boundaries, missed icons, duplicate masks, and accidental text/arrow captures against `source.png`.
   - Build the asset-review ledger before PPT authoring. Every visually meaningful icon in the source must be placed as a separate image, replaced by a documented native equivalent, or recovered through another targeted SAM pass. Never use only a representative subset.
   - For an existing figure, count the source's meaningful icons, graph nodes, legend symbols, outcome illustrations, and document/evidence symbols panel by panel. Reconcile these counts with `icon_instances` and `expected_picture_count`.
   - Retry with narrower prompts or a higher `--min-score` for false positives.
   - Retry with additional domain nouns or a lower `--min-score` for missed objects.
   - If a large or footer icon is missed, run a targeted prompt pass using concrete object names. A tightly bounded crop may be used only as a small icon asset when it contains no labels, frames, arrows, or other diagram structure; record it in the plan as a non-SAM icon asset.
   - Inspect every icon at its final displayed size and at 200% zoom. Reject jagged contours, halos, clipped strokes, white boxes, compression artifacts, or assets that exceed their audited display size.
   - Use `--dedupe-iou 0` only when intentionally retaining overlapping concepts.

7. If PPT was requested, author it as a native diagram.
   - Read and follow [references/editable_ppt.md](references/editable_ppt.md).
   - Invoke the available Presentations skill and use its required PowerPoint authoring stack. Do not use `python-pptx`.
   - Create connectors before nodes so arrows remain behind node objects.
   - Build slide fills, panels, cards, borders, separators, labels, titles, captions, legends, and arrows as native PowerPoint objects.
   - Set the presentation theme/default text style and every explicit text run to Arial. Do not assume PowerPoint's default theme will preserve the font.
   - Place each accepted SAM cutout as its own image object. Do not include surrounding text, lines, or frames in the cutout.
   - Place only raster icons that pass `icon-quality-audit.json`. Do not enlarge an icon beyond the audited bounds without recalculating effective DPI.
   - Place all assets marked `placed`; do not silently omit icons because the native reconstruction is crowded. Adjust the layout while preserving panel order and scientific relationships.
   - Reconstruct from `figure-plan.json`. Never use the raster `background.png` or `editable.svg` as a shortcut.
   - Render every slide and compare it side by side with the visual reference. Check panel-by-panel icon count, graph node/edge count, legend completeness, footer/outcome visuals, connector visibility, and label placement.
   - Run the strict editability audit and treat any failure as a blocking error:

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

   - Also run the overlap/overflow checks required by the Presentations skill. A rendered slide that merely looks correct is not enough.

8. Deliver the useful artifacts.
   - Always identify which artifacts are raster-layered and which are structurally editable.
   - Return `editable.svg`, `source.png`, `preview.png`, and `contact_sheet.png` for the SAM/SVG workflow.
   - Use `manifest.json` and `masks/` for downstream automation.
   - Use `cutouts/` for replacing, regenerating, or rearranging individual objects.
   - When PPT was requested, also return `figure-plan.json`, the `.pptx`, and the passing `ppt-editability-audit.json`.
   - Return the passing `icon-quality-audit.json` whenever SAM cutouts or other raster icons are used in the final figure.
   - Report the planned and actual picture-object counts. A deck that passes native editability but contains fewer picture objects than `expected_picture_count` is a failed delivery.
   - Report the audit's `font_usage`. Any non-Arial or theme/default-only native text is a failed delivery.

## Editing an existing figure

- For a global style or layout change, edit the source with Image2, then rerun local SAM3.
- For one object, use its cutout and the original image as Image2 references, composite the accepted replacement into the source, then rerun segmentation so the manifest stays consistent.
- Do not claim that moving a raster layer preserves fully vector text or arrow geometry.
- For an editable PPT conversion, transcribe or recover the semantic structure into `figure-plan.json` and rebuild the slide natively. Never convert the whole source figure into one background picture.

## Output contract

The segmentation script writes:

- `source.png`: normalized input.
- `preview.png`: colored mask overlay with `AFxx` labels.
- `background.png`: source with SAM object pixels made transparent; this is an SVG/raster artifact only and is forbidden as a content-bearing PPT background.
- `masks/AFxx.png`: binary full-canvas masks.
- `cutouts/AFxx.png`: tightly cropped transparent objects.
- `manifest.json`: prompts, scores, boxes, sizes, and relative artifact paths.
- `editable.svg`: standalone SVG with a background image layer and movable embedded PNG object layers; this does not satisfy the strict editable-PPT contract.
- `contact_sheet.png`: quick cutout QA sheet.

The optional PPT branch additionally writes:

- `figure-plan.json`: semantic and geometric source of truth.
- `<figure>.pptx`: native PowerPoint reconstruction.
- `ppt-editability-audit.json`: native-object and minimum-picture-count pass/fail evidence.
- `icon-quality-audit.json`: cutout dimensions, transparency, final effective DPI, required regeneration scale, and pass/fail evidence.

If zero objects are found, preserve the diagnostics and retry; do not present an empty layered SVG as a successful result. If the PPT audit fails, do not deliver the PPT as editable.

For journal-ready SVG output, add or reconstruct labels as SVG `<text>` objects with `font-family="Arial"`. If labels remain baked into a raster background, do not claim that the SVG satisfies the Arial typography requirement.

## Provenance

Read [references/upstream.md](references/upstream.md) when explaining compatibility, limitations, or attribution relative to AutoFigure-Edit.
