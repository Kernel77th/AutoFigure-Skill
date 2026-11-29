#!/usr/bin/env python3
"""Audit SAM icon cutouts for journal-ready pixel quality and transparency."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, UnidentifiedImageError


PLACED_STATUSES = {"placed", "accepted"}
SKIPPED_STATUSES = {"native_substitute", "duplicate", "false_positive", "rejected"}


def _load_json(path: Path) -> dict[str, object]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"JSON file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc


def _review_map(plan: dict[str, object] | None) -> dict[str, str]:
    if not plan:
        return {}
    raw = plan.get("asset_review", {})
    result: dict[str, str] = {}
    if isinstance(raw, dict):
        for object_id, value in raw.items():
            if isinstance(value, str):
                result[str(object_id).casefold()] = value.casefold()
            elif isinstance(value, dict):
                result[str(object_id).casefold()] = str(
                    value.get("status", "")
                ).casefold()
    elif isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            object_id = item.get("id") or item.get("object_id") or item.get("sam_id")
            if object_id:
                result[str(object_id).casefold()] = str(
                    item.get("status", "")
                ).casefold()
    return result


def _bounds(value: object) -> tuple[float, float] | None:
    if isinstance(value, list) and len(value) >= 4:
        return float(value[2]), float(value[3])
    if isinstance(value, dict):
        width = value.get("width", value.get("w"))
        height = value.get("height", value.get("h"))
        if width is not None and height is not None:
            return float(width), float(height)
    return None


def _placement_map(
    plan: dict[str, object] | None,
) -> tuple[dict[str, list[dict[str, object]]], float]:
    if not plan:
        return {}, 96.0
    canvas = plan.get("canvas", {})
    coordinate_dpi = 96.0
    if isinstance(canvas, dict):
        coordinate_dpi = float(canvas.get("coordinate_dpi", 96.0))
    placements: dict[str, list[dict[str, object]]] = {}
    for item in plan.get("icon_instances", []):
        if not isinstance(item, dict):
            continue
        candidates: set[str] = set()
        for key in ("source_object_id", "sam_id", "object_id"):
            if item.get(key):
                candidates.add(str(item[key]).casefold())
        asset = item.get("asset") or item.get("asset_path")
        if asset:
            candidates.add(Path(str(asset)).stem.casefold())
        placement_bounds = _bounds(item.get("bounds"))
        record = {
            "id": item.get("id", ""),
            "asset": str(asset or ""),
            "bounds": item.get("bounds"),
            "display_width": placement_bounds[0] if placement_bounds else None,
            "display_height": placement_bounds[1] if placement_bounds else None,
        }
        for candidate in candidates:
            placements.setdefault(candidate, []).append(record)
    return placements, coordinate_dpi


def _transparency(image: Image.Image) -> tuple[bool, bool]:
    has_alpha_channel = "A" in image.getbands() or "transparency" in image.info
    if not has_alpha_channel:
        return False, False
    converted = image.convert("RGBA")
    alpha_min, alpha_max = converted.getchannel("A").getextrema()
    return True, alpha_min < alpha_max or alpha_min < 255


def audit(args: argparse.Namespace) -> dict[str, object]:
    manifest_path = Path(args.manifest).expanduser().resolve()
    manifest = _load_json(manifest_path)
    plan_path = Path(args.figure_plan).expanduser().resolve() if args.figure_plan else None
    plan = _load_json(plan_path) if plan_path else None
    reviews = _review_map(plan)
    placements, coordinate_dpi = _placement_map(plan)

    records: list[dict[str, object]] = []
    failures: list[str] = []
    skipped: list[dict[str, str]] = []
    objects = manifest.get("objects", [])
    if not isinstance(objects, list):
        raise ValueError("manifest.json field 'objects' must be a list")

    for obj in objects:
        if not isinstance(obj, dict):
            continue
        object_id = str(obj.get("id", "")).strip()
        key = object_id.casefold()
        status = reviews.get(key, "placed" if not reviews else "unreviewed")
        if status in SKIPPED_STATUSES:
            skipped.append({"id": object_id, "status": status})
            continue
        if status not in PLACED_STATUSES:
            failures.append(f"{object_id}: asset-review status is {status or 'missing'}")

        relative = obj.get("cutout_path") or obj.get("cutout")
        cutout_path = (
            (manifest_path.parent / str(relative)).resolve() if relative else None
        )
        object_failures: list[str] = []
        width = height = 0
        image_format = ""
        mode = ""
        has_alpha = has_transparency = False
        if not cutout_path or not cutout_path.is_file():
            object_failures.append(f"cutout not found: {cutout_path or relative}")
        else:
            try:
                with Image.open(cutout_path) as image:
                    width, height = image.size
                    image_format = str(image.format or "")
                    mode = image.mode
                    has_alpha, has_transparency = _transparency(image)
            except (OSError, UnidentifiedImageError) as exc:
                object_failures.append(f"cannot read cutout: {exc}")

        short_side = min(width, height) if width and height else 0
        if short_side < args.min_short_side:
            object_failures.append(
                f"short side {short_side}px < required {args.min_short_side}px"
            )
        if not args.allow_non_png and image_format.upper() != "PNG":
            object_failures.append(f"format {image_format or 'unknown'} is not PNG")
        if not args.allow_opaque:
            if not has_alpha:
                object_failures.append("no alpha channel")
            elif not has_transparency:
                object_failures.append("alpha channel contains no transparent pixels")

        matched_placements = placements.get(key, [])
        effective_dpis: list[float] = []
        for placement in matched_placements:
            display_width = placement.get("display_width")
            display_height = placement.get("display_height")
            if not display_width or not display_height:
                continue
            dpi_x = width / (float(display_width) / coordinate_dpi)
            dpi_y = height / (float(display_height) / coordinate_dpi)
            effective_dpis.append(min(dpi_x, dpi_y))
        effective_dpi = min(effective_dpis) if effective_dpis else None
        if args.figure_plan and args.require_plan_placement and not matched_placements:
            object_failures.append("no icon_instances placement found in figure plan")
        if effective_dpi is not None and effective_dpi < args.min_effective_dpi:
            object_failures.append(
                f"effective DPI {effective_dpi:.1f} < required {args.min_effective_dpi:.1f}"
            )

        scale_factors = []
        if short_side:
            scale_factors.append(args.min_short_side / short_side)
        if effective_dpi:
            scale_factors.append(args.min_effective_dpi / effective_dpi)
        required_scale = max([1.0, *scale_factors])
        record = {
            "id": object_id,
            "status": status,
            "cutout": str(cutout_path) if cutout_path else "",
            "width": width,
            "height": height,
            "short_side": short_side,
            "format": image_format,
            "mode": mode,
            "has_alpha": has_alpha,
            "has_transparency": has_transparency,
            "placements": matched_placements,
            "effective_dpi": round(effective_dpi, 1) if effective_dpi else None,
            "minimum_regeneration_scale": round(required_scale, 2),
            "failures": object_failures,
        }
        records.append(record)
        failures.extend(f"{object_id}: {message}" for message in object_failures)

    passed_objects = sum(not record["failures"] for record in records)
    return {
        "manifest": str(manifest_path),
        "figure_plan": str(plan_path) if plan_path else None,
        "policy": {
            "min_short_side": args.min_short_side,
            "min_effective_dpi": args.min_effective_dpi,
            "coordinate_dpi": coordinate_dpi,
            "require_png": not args.allow_non_png,
            "require_transparency": not args.allow_opaque,
            "require_plan_placement": args.require_plan_placement,
        },
        "audited_objects": len(records),
        "passed_objects": passed_objects,
        "failed_objects": len(records) - passed_objects,
        "skipped_objects": skipped,
        "objects": records,
        "passed": not failures,
        "failures": failures,
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="SAM manifest.json to inspect")
    parser.add_argument("--figure-plan", help="Optional figure-plan.json for placements")
    parser.add_argument("--min-short-side", type=int, default=128)
    parser.add_argument("--min-effective-dpi", type=float, default=300.0)
    parser.add_argument("--require-plan-placement", action="store_true")
    parser.add_argument("--allow-non-png", action="store_true")
    parser.add_argument("--allow-opaque", action="store_true")
    parser.add_argument("--json-out", help="Optional JSON report path")
    args = parser.parse_args(argv)
    if args.min_short_side < 1:
        parser.error("--min-short-side must be positive")
    if args.min_effective_dpi <= 0:
        parser.error("--min-effective-dpi must be positive")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    try:
        report = audit(args)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    print(payload)
    if args.json_out:
        output = Path(args.json_out).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(payload + "\n", encoding="utf-8")
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
