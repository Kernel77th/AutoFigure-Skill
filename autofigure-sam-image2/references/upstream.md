# Upstream relationship and limitations

This is an unofficial Codex Skill adaptation of the workflow described by Zhen Lin et al. and published by ResearAI. [AutoFigure-Edit upstream repository](https://github.com/ResearAI/AutoFigure-Edit) · [AutoFigure-Edit paper (ACL 2026)](https://aclanthology.org/2026.acl-demo.6/)

## Source basis

- AutoFigure-Edit: `https://github.com/ResearAI/AutoFigure-Edit` (MIT). Its v1.1 workflow can import a user-supplied stage-1 raster image and continue from SAM3, but the complete upstream pipeline also uses RMBG-2.0 and remote multimodal providers for SVG reconstruction and optimization.
- SAM3: `https://github.com/facebookresearch/sam3`. Its image processor returns pixel masks, bounding boxes, and scores for text-prompted concepts.

This skill retains the useful stage boundary—start from an existing raster image—but deliberately replaces the rest of the upstream orchestration:

1. Generate raster assets inside Codex with Image2/ImageGen.
2. Run only local SAM3 inference.
3. Use SAM3 masks directly as alpha mattes instead of RMBG-2.0.
4. Build a layered SVG deterministically without asking a remote model to rewrite SVG code.
5. When PPT is requested, rebuild the diagram from a semantic `figure-plan.json` with native PowerPoint shapes, connectors, and text.

## Resulting tradeoffs

- No inference API key or per-call API billing is required.
- A one-time local SAM3 installation, checkpoint authorization, and substantial GPU memory are still required.
- Icons become independently movable embedded PNG layers.
- `editable.svg` remains a raster-layered artifact: text, arrows, frames, and shapes in its background image are not structurally editable.
- The raster `background.png` and `editable.svg` are not valid foundations for a strict editable PPT.
- A genuinely editable PPT requires structural reconstruction from the semantic plan; it is not a file-format conversion of the layered SVG.
- Object removal reveals a flat base color through transparent holes; this is reliable for the recommended white background but is not generative inpainting.
- SAM3 prompt quality controls which objects become layers. Always inspect the mask preview and contact sheet.
