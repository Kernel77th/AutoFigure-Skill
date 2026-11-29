#!/usr/bin/env python3
"""Segment a scientific figure with local SAM3 and export editable raster layers.

This script never calls a remote API. SAM3 masks provide both segmentation and
alpha mattes; no separate background-removal model is used.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import math
import os
import sys
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence


@dataclass
class Detection:
    prompt: str
    score: float
    mask: Any
    bbox: tuple[int, int, int, int]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Use local SAM3 masks to export cutouts and a layered SVG (no APIs)."
    )
    parser.add_argument("--input", type=Path, help="Input raster figure")
    parser.add_argument("--output-dir", type=Path, required=True, help="Artifact directory")
    parser.add_argument(
        "--prompts",
        default="icon,person,robot,animal,device,diagram element",
        help="Comma-separated SAM3 text prompts",
    )
    parser.add_argument("--min-score", type=float, default=0.45)
    parser.add_argument(
        "--dedupe-iou",
        type=float,
        default=0.85,
        help="Drop lower-score masks whose IoU reaches this value; 0 disables deduplication",
    )
    parser.add_argument("--padding", type=int, default=4, help="Cutout padding in pixels")
    parser.add_argument("--max-objects", type=int, default=64)
    parser.add_argument("--device", choices=("auto", "cuda", "cpu", "mps"), default="auto")
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=os.environ.get("AUTOFIGURE_SAM3_CHECKPOINT"),
        help="Local sam3.pt path. Required for normal runs; remote downloads are disabled.",
    )
    parser.add_argument(
        "--background-color",
        default="#ffffff",
        help="SVG base color shown through the transparent object holes",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Generate synthetic detections and test artifact export without loading SAM3",
    )
    return parser.parse_args()


def parse_prompts(value: str) -> list[str]:
    prompts: list[str] = []
    for item in value.split(","):
        prompt = item.strip()
        if prompt and prompt not in prompts:
            prompts.append(prompt)
    if not prompts:
        raise ValueError("At least one non-empty prompt is required")
    return prompts


def select_device(torch: Any, requested: str) -> str:
    if requested != "auto":
        if requested == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("--device cuda was requested but CUDA is unavailable")
        if requested == "mps" and not (
            hasattr(torch.backends, "mps") and torch.backends.mps.is_available()
        ):
            raise RuntimeError("--device mps was requested but MPS is unavailable")
        return requested
    if torch.cuda.is_available():
        return "cuda"
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def to_numpy(value: Any, np: Any) -> Any:
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "dtype") and "bfloat16" in str(value.dtype):
        value = value.float()
    if hasattr(value, "numpy"):
        value = value.numpy()
    return np.asarray(value)


def normalize_mask(mask: Any, size: tuple[int, int], np: Any, Image: Any) -> Any:
    array = to_numpy(mask, np).squeeze()
    if array.ndim != 2:
        raise ValueError(f"Expected a 2D mask after squeeze, got shape {array.shape}")
    finite = np.nan_to_num(array, nan=0.0, posinf=1.0, neginf=0.0)
    if finite.size == 0:
        return np.zeros((size[1], size[0]), dtype=bool)
    if float(finite.min()) >= 0.0 and float(finite.max()) <= 1.0:
        binary = finite >= 0.5
    else:
        binary = finite > 0.0
    if binary.shape != (size[1], size[0]):
        resized = Image.fromarray((binary.astype("uint8") * 255), mode="L").resize(
            size, resample=Image.Resampling.NEAREST
        )
        binary = np.asarray(resized) >= 128
    return binary


def mask_bbox(mask: Any, np: Any) -> tuple[int, int, int, int] | None:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def mask_iou(left: Any, right: Any, np: Any) -> float:
    union = np.logical_or(left, right).sum()
    if not union:
        return 0.0
    return float(np.logical_and(left, right).sum() / union)


def deduplicate(detections: Sequence[Detection], threshold: float, np: Any) -> list[Detection]:
    ordered = sorted(detections, key=lambda item: item.score, reverse=True)
    if threshold <= 0:
        return ordered
    kept: list[Detection] = []
    for candidate in ordered:
        if all(mask_iou(candidate.mask, accepted.mask, np) < threshold for accepted in kept):
            kept.append(candidate)
    return kept


def run_local_sam(
    image: Any,
    prompts: Sequence[str],
    min_score: float,
    device_request: str,
    checkpoint_path: Path,
) -> tuple[list[Detection], str]:
    try:
        import numpy as np
        import torch
        from sam3.model.sam3_image_processor import Sam3Processor
        from sam3.model_builder import build_sam3_image_model
        import sam3
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "Local SAM3 dependencies are missing. Run scripts/check_environment.py and read "
            "references/setup.md."
        ) from exc

    device = select_device(torch, device_request)
    sam3_dir = Path(sam3.__path__[0]) if hasattr(sam3, "__path__") else Path(sam3.__file__).parent
    bpe_path = sam3_dir / "assets" / "bpe_simple_vocab_16e6.txt.gz"
    build_kwargs: dict[str, Any] = {
        "device": device,
        "checkpoint_path": str(checkpoint_path),
        "load_from_HF": False,
    }
    if bpe_path.is_file():
        build_kwargs["bpe_path"] = str(bpe_path)

    print(f"Loading local SAM3 on {device}...", flush=True)
    model = build_sam3_image_model(**build_kwargs)
    processor = Sam3Processor(model, device=device)
    detections: list[Detection] = []

    amp_context = (
        torch.autocast("cuda", dtype=torch.bfloat16) if device == "cuda" else nullcontext()
    )
    with torch.inference_mode(), amp_context:
        state = processor.set_image(image)
        for prompt in prompts:
            print(f"Segmenting prompt: {prompt}", flush=True)
            output = processor.set_text_prompt(state=state, prompt=prompt)
            masks = output.get("masks", [])
            scores = output.get("scores", [])
            masks_np = to_numpy(masks, np)
            scores_np = to_numpy(scores, np).reshape(-1)
            if masks_np.ndim == 2:
                masks_np = masks_np[None, ...]
            for index, raw_mask in enumerate(masks_np):
                score = float(scores_np[index]) if index < len(scores_np) else 0.0
                if score < min_score:
                    continue
                binary = normalize_mask(raw_mask, image.size, np, Image)
                bbox = mask_bbox(binary, np)
                if bbox is not None:
                    detections.append(
                        Detection(prompt=prompt, score=score, mask=binary, bbox=bbox)
                    )

    del processor, model
    if device == "cuda":
        torch.cuda.empty_cache()
    return detections, device


def data_uri(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def parse_hex_color(value: str) -> tuple[int, int, int]:
    clean = value.strip().lstrip("#")
    if len(clean) == 3:
        clean = "".join(ch * 2 for ch in clean)
    if len(clean) != 6:
        raise ValueError("--background-color must be a 3- or 6-digit hex color")
    try:
        return tuple(int(clean[index : index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
    except ValueError as exc:
        raise ValueError("--background-color must contain only hexadecimal digits") from exc


def make_contact_sheet(cutouts: Sequence[tuple[str, Path]], output: Path, Image: Any, ImageDraw: Any) -> None:
    if not cutouts:
        Image.new("RGB", (640, 160), "white").save(output)
        return
    cell_w, cell_h, label_h, columns = 260, 220, 28, 4
    rows = math.ceil(len(cutouts) / columns)
    sheet = Image.new("RGB", (cell_w * columns, cell_h * rows), (238, 238, 238))
    draw = ImageDraw.Draw(sheet)
    for index, (label, path) in enumerate(cutouts):
        x = (index % columns) * cell_w
        y = (index // columns) * cell_h
        tile = Image.open(path).convert("RGBA")
        tile.thumbnail((cell_w - 20, cell_h - label_h - 20), Image.Resampling.LANCZOS)
        checker = Image.new("RGB", tile.size, "white")
        checker_draw = ImageDraw.Draw(checker)
        block = 12
        for yy in range(0, tile.height, block):
            for xx in range(0, tile.width, block):
                if (xx // block + yy // block) % 2:
                    checker_draw.rectangle((xx, yy, xx + block - 1, yy + block - 1), fill=(220, 220, 220))
        checker.paste(tile, (0, 0), tile)
        px = x + (cell_w - tile.width) // 2
        py = y + label_h + (cell_h - label_h - tile.height) // 2
        sheet.paste(checker, (px, py))
        draw.text((x + 10, y + 7), label, fill="black")
    sheet.save(output)


def export_artifacts(
    image: Any,
    input_path: Path,
    output_dir: Path,
    prompts: Sequence[str],
    detections: Sequence[Detection],
    padding: int,
    device: str,
    background_color: str,
) -> dict[str, Any]:
    import numpy as np
    from PIL import Image, ImageDraw

    output_dir.mkdir(parents=True, exist_ok=True)
    masks_dir = output_dir / "masks"
    cutouts_dir = output_dir / "cutouts"
    masks_dir.mkdir(exist_ok=True)
    cutouts_dir.mkdir(exist_ok=True)

    source_path = output_dir / "source.png"
    image.convert("RGBA").save(source_path)
    rgba = np.asarray(image.convert("RGBA")).copy()
    union_mask = np.zeros((image.height, image.width), dtype=bool)
    preview = image.convert("RGBA")
    manifest_objects: list[dict[str, Any]] = []
    cutout_paths: list[tuple[str, Path]] = []
    colors = (
        (230, 57, 70), (29, 53, 87), (69, 123, 157), (42, 157, 143),
        (233, 196, 106), (244, 162, 97), (231, 111, 81), (123, 44, 191),
    )

    for index, detection in enumerate(detections, start=1):
        label = f"AF{index:02d}"
        mask = detection.mask.astype(bool)
        union_mask |= mask
        x1, y1, x2, y2 = detection.bbox
        x1 = max(0, x1 - padding)
        y1 = max(0, y1 - padding)
        x2 = min(image.width, x2 + padding)
        y2 = min(image.height, y2 + padding)

        mask_path = masks_dir / f"{label}.png"
        Image.fromarray(mask.astype("uint8") * 255, mode="L").save(mask_path)
        cropped = rgba[y1:y2, x1:x2].copy()
        cropped_mask = mask[y1:y2, x1:x2]
        cropped[..., 3] = np.where(cropped_mask, cropped[..., 3], 0)
        cutout_path = cutouts_dir / f"{label}.png"
        Image.fromarray(cropped, mode="RGBA").save(cutout_path)
        cutout_paths.append((f"{label} · {detection.prompt} · {detection.score:.3f}", cutout_path))

        color = colors[(index - 1) % len(colors)]
        overlay = Image.new("RGBA", image.size, color + (0,))
        overlay.putalpha(Image.fromarray(mask.astype("uint8") * 92, mode="L"))
        preview = Image.alpha_composite(preview, overlay)
        draw = ImageDraw.Draw(preview)
        draw.rectangle((x1, y1, x2 - 1, y2 - 1), outline=color + (255,), width=3)
        draw.rectangle((x1, y1, x1 + 55, y1 + 21), fill=color + (235,))
        draw.text((x1 + 4, y1 + 4), label, fill="white")

        manifest_objects.append(
            {
                "id": label,
                "prompt": detection.prompt,
                "score": round(detection.score, 6),
                "bbox_xyxy": [x1, y1, x2, y2],
                "width": x2 - x1,
                "height": y2 - y1,
                "mask_pixels": int(mask.sum()),
                "mask_path": f"masks/{label}.png",
                "cutout_path": f"cutouts/{label}.png",
            }
        )

    preview_path = output_dir / "preview.png"
    preview.convert("RGB").save(preview_path)
    background = rgba.copy()
    background[union_mask, 3] = 0
    background_path = output_dir / "background.png"
    Image.fromarray(background, mode="RGBA").save(background_path)
    contact_sheet_path = output_dir / "contact_sheet.png"
    make_contact_sheet(cutout_paths, contact_sheet_path, Image, ImageDraw)

    manifest: dict[str, Any] = {
        "format": "autofigure-sam-image2/v1",
        "source": input_path.name,
        "image_size": {"width": image.width, "height": image.height},
        "sam_backend": "local",
        "device": device,
        "prompts": list(prompts),
        "object_count": len(manifest_objects),
        "objects": manifest_objects,
        "notes": [
            "Alpha is derived directly from SAM3 masks.",
            "SVG objects are editable raster layers; text and paths are not vectorized.",
        ],
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    rgb = parse_hex_color(background_color)
    safe_meta = html.escape(json.dumps(manifest, ensure_ascii=False))
    svg_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{image.width}" height="{image.height}" viewBox="0 0 {image.width} {image.height}">',
        f"  <metadata>{safe_meta}</metadata>",
        f'  <rect id="base" x="0" y="0" width="{image.width}" height="{image.height}" fill="rgb({rgb[0]},{rgb[1]},{rgb[2]})"/>',
        '  <g id="background-layer">',
        f'    <image id="background" x="0" y="0" width="{image.width}" height="{image.height}" href="{data_uri(background_path)}"/>',
        "  </g>",
        '  <g id="object-layers">',
    ]
    for obj in manifest_objects:
        x1, y1, x2, y2 = obj["bbox_xyxy"]
        cutout_path = output_dir / obj["cutout_path"]
        svg_lines.append(
            f'    <image id="{obj["id"]}" data-prompt="{html.escape(obj["prompt"], quote=True)}" '
            f'x="{x1}" y="{y1}" width="{x2 - x1}" height="{y2 - y1}" '
            f'href="{data_uri(cutout_path)}"/>'
        )
    svg_lines.extend(("  </g>", "</svg>", ""))
    svg_path = output_dir / "editable.svg"
    svg_path.write_text("\n".join(svg_lines), encoding="utf-8")

    print(json.dumps({"output_dir": str(output_dir.resolve()), **manifest}, indent=2, ensure_ascii=False))
    return manifest


def build_self_test(output_dir: Path) -> tuple[Any, Path, list[Detection], list[str]]:
    import numpy as np
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (640, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((70, 90, 210, 230), fill=(70, 130, 180), outline="black", width=4)
    draw.rounded_rectangle((390, 80, 550, 240), radius=24, fill=(235, 160, 75), outline="black", width=4)
    draw.line((215, 160, 385, 160), fill="black", width=6)
    draw.polygon(((385, 160), (355, 142), (355, 178)), fill="black")
    source = output_dir / "self_test_input.png"
    output_dir.mkdir(parents=True, exist_ok=True)
    image.save(source)
    mask_a = np.zeros((360, 640), dtype=bool)
    mask_b = np.zeros((360, 640), dtype=bool)
    yy, xx = np.ogrid[:360, :640]
    mask_a[((xx - 140) ** 2) / 70**2 + ((yy - 160) ** 2) / 70**2 <= 1] = True
    mask_b[80:241, 390:551] = True
    detections = [
        Detection("blue cell", 0.98, mask_a, (70, 90, 211, 231)),
        Detection("orange device", 0.96, mask_b, (390, 80, 551, 241)),
    ]
    return image, source, detections, ["blue cell", "orange device"]


def main() -> int:
    args = parse_args()
    if not 0 <= args.min_score <= 1:
        raise ValueError("--min-score must be between 0 and 1")
    if not 0 <= args.dedupe_iou <= 1:
        raise ValueError("--dedupe-iou must be between 0 and 1")
    if args.padding < 0 or args.max_objects < 1:
        raise ValueError("--padding must be >= 0 and --max-objects must be >= 1")

    if args.self_test:
        image, input_path, detections, prompts = build_self_test(args.output_dir)
        device = "self-test"
    else:
        if args.input is None:
            raise ValueError("--input is required unless --self-test is used")
        if not args.input.is_file():
            raise FileNotFoundError(f"Input image does not exist: {args.input}")
        from PIL import Image
        import numpy as np

        input_path = args.input.resolve()
        image = Image.open(input_path).convert("RGB")
        prompts = parse_prompts(args.prompts)
        if args.checkpoint is None:
            raise ValueError(
                "A local --checkpoint is required. Remote checkpoint downloads are disabled."
            )
        checkpoint_path = args.checkpoint.resolve()
        if not checkpoint_path.is_file():
            raise FileNotFoundError(f"Local SAM3 checkpoint does not exist: {checkpoint_path}")
        detections, device = run_local_sam(
            image, prompts, args.min_score, args.device, checkpoint_path
        )
        detections = deduplicate(detections, args.dedupe_iou, np)

    detections = sorted(detections, key=lambda item: (item.bbox[1], item.bbox[0], -item.score))
    detections = detections[: args.max_objects]
    manifest = export_artifacts(
        image=image,
        input_path=input_path,
        output_dir=args.output_dir.resolve(),
        prompts=prompts,
        detections=detections,
        padding=args.padding,
        device=device,
        background_color=args.background_color,
    )
    if manifest["object_count"] == 0:
        print("No objects were detected. Adjust prompts or --min-score and retry.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
