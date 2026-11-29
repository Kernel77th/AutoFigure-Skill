#!/usr/bin/env python3
"""Audit whether a diagram PPTX uses native editable slide objects.

This reads OOXML directly and never modifies the presentation. It is intentionally
strict: a whole-slide picture with diagram content is a delivery-blocking failure.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}
R_EMBED = f"{{{NS['r']}}}embed"
R_ID = f"{{{NS['r']}}}id"


def _read_xml(archive: zipfile.ZipFile, member: str) -> ET.Element:
    try:
        return ET.fromstring(archive.read(member))
    except KeyError as exc:
        raise ValueError(f"Missing required OOXML member: {member}") from exc
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML in {member}: {exc}") from exc


def _relationship_map(archive: zipfile.ZipFile, member: str) -> dict[str, str]:
    root = _read_xml(archive, member)
    return {
        rel.get("Id", ""): rel.get("Target", "")
        for rel in root.findall("pr:Relationship", NS)
        if rel.get("Id")
    }


def _normalized_part(base_dir: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(base_dir, target))


def _slide_members(archive: zipfile.ZipFile) -> list[str]:
    presentation = _read_xml(archive, "ppt/presentation.xml")
    relationships = _relationship_map(archive, "ppt/_rels/presentation.xml.rels")
    members: list[str] = []
    for slide_id in presentation.findall("./p:sldIdLst/p:sldId", NS):
        rel_id = slide_id.get(R_ID, "")
        target = relationships.get(rel_id)
        if target:
            members.append(_normalized_part("ppt", target))
    return members


def _slide_size(archive: zipfile.ZipFile) -> tuple[int, int]:
    presentation = _read_xml(archive, "ppt/presentation.xml")
    node = presentation.find("p:sldSz", NS)
    if node is None:
        raise ValueError("ppt/presentation.xml has no p:sldSz")
    return int(node.get("cx", "0")), int(node.get("cy", "0"))


def _picture_record(
    picture: ET.Element,
    rels: dict[str, str],
    slide_width: int,
    slide_height: int,
) -> dict[str, object]:
    props = picture.find("./p:nvPicPr/p:cNvPr", NS)
    blip = picture.find("./p:blipFill/a:blip", NS)
    offset = picture.find("./p:spPr/a:xfrm/a:off", NS)
    extent = picture.find("./p:spPr/a:xfrm/a:ext", NS)

    name = props.get("name", "") if props is not None else ""
    object_id = props.get("id", "") if props is not None else ""
    rel_id = blip.get(R_EMBED, "") if blip is not None else ""
    media_target = rels.get(rel_id, "")
    x = int(offset.get("x", "0")) if offset is not None else 0
    y = int(offset.get("y", "0")) if offset is not None else 0
    width = int(extent.get("cx", "0")) if extent is not None else 0
    height = int(extent.get("cy", "0")) if extent is not None else 0
    denominator = slide_width * slide_height
    coverage = (width * height / denominator) if denominator else 0.0
    return {
        "id": object_id,
        "name": name,
        "relationship_id": rel_id,
        "media_target": media_target,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "coverage": round(coverage, 6),
    }


def _text_shape_font_record(shape: ET.Element) -> dict[str, object]:
    props = shape.find("./p:nvSpPr/p:cNvPr", NS)
    object_id = props.get("id", "") if props is not None else ""
    name = props.get("name", "") if props is not None else ""
    text = " ".join(
        (node.text or "").strip()
        for node in shape.findall(".//a:t", NS)
        if (node.text or "").strip()
    )
    all_typefaces = {
        (node.get("typeface") or "").strip()
        for node in shape.iter()
        if (node.get("typeface") or "").strip()
    }
    explicit_typefaces = sorted(
        face for face in all_typefaces if not face.startswith("+")
    )
    theme_typefaces = sorted(face for face in all_typefaces if face.startswith("+"))
    return {
        "id": object_id,
        "name": name,
        "text": text,
        "explicit_typefaces": explicit_typefaces,
        "theme_typefaces": theme_typefaces,
    }


def audit(args: argparse.Namespace) -> dict[str, object]:
    pptx_path = Path(args.pptx).expanduser().resolve()
    if not pptx_path.is_file():
        raise ValueError(f"PPTX not found: {pptx_path}")

    with zipfile.ZipFile(pptx_path) as archive:
        slide_width, slide_height = _slide_size(archive)
        slides: list[dict[str, object]] = []
        failures: list[str] = []

        for slide_number, member in enumerate(_slide_members(archive), start=1):
            root = _read_xml(archive, member)
            rel_member = posixpath.join(
                posixpath.dirname(member),
                "_rels",
                posixpath.basename(member) + ".rels",
            )
            rels = (
                _relationship_map(archive, rel_member)
                if rel_member in archive.namelist()
                else {}
            )
            native_shapes = root.findall(".//p:sp", NS)
            connectors = root.findall(".//p:cxnSp", NS)
            groups = root.findall(".//p:grpSp", NS)
            pictures = root.findall(".//p:pic", NS)
            text_shapes = [
                shape
                for shape in native_shapes
                if any((node.text or "").strip() for node in shape.findall(".//a:t", NS))
            ]
            font_records = [
                _text_shape_font_record(shape) for shape in text_shapes
            ]
            font_usage: dict[str, int] = {}
            for record in font_records:
                for typeface in record["explicit_typefaces"]:
                    font_usage[typeface] = font_usage.get(typeface, 0) + 1
            text_values = [
                (node.text or "").strip()
                for node in root.findall(".//a:t", NS)
                if (node.text or "").strip()
            ]
            picture_records = [
                _picture_record(pic, rels, slide_width, slide_height)
                for pic in pictures
            ]

            slide_failures: list[str] = []
            font_violations: list[dict[str, object]] = []
            unallowlisted_coverage = 0.0
            for picture in picture_records:
                allowed = {
                    str(picture["name"]),
                    str(picture["media_target"]),
                    str(picture["id"]),
                }
                is_allowlisted = bool(allowed.intersection(args.allow_large_picture))
                if not is_allowlisted:
                    unallowlisted_coverage += float(picture["coverage"])
                if (
                    float(picture["coverage"]) > args.max_picture_coverage
                    and not is_allowlisted
                ):
                    slide_failures.append(
                        "picture "
                        f"{picture['name'] or picture['media_target'] or picture['id']} "
                        f"covers {float(picture['coverage']):.1%} of the slide "
                        f"(limit {args.max_picture_coverage:.1%})"
                    )

            if unallowlisted_coverage > args.max_total_picture_coverage:
                slide_failures.append(
                    "total non-allow-listed picture coverage "
                    f"{unallowlisted_coverage:.1%} exceeds "
                    f"{args.max_total_picture_coverage:.1%}; possible tiled raster background"
                )

            if args.strict_diagram:
                if len(native_shapes) < args.min_native_shapes:
                    slide_failures.append(
                        f"native shapes {len(native_shapes)} < required {args.min_native_shapes}"
                    )
                if len(text_shapes) < args.min_native_text:
                    slide_failures.append(
                        f"native text shapes {len(text_shapes)} < required {args.min_native_text}"
                    )
                if len(connectors) < args.min_connectors:
                    slide_failures.append(
                        f"native connectors {len(connectors)} < required {args.min_connectors}"
                    )
                if len(pictures) < args.min_pictures:
                    slide_failures.append(
                        f"picture objects {len(pictures)} < required {args.min_pictures}; "
                        "accepted icon assets may be missing"
                    )
                if args.required_font:
                    required = args.required_font.casefold()
                    font_violations = []
                    for record in font_records:
                        explicit = record["explicit_typefaces"]
                        if not explicit:
                            violation = dict(record)
                            violation["reason"] = (
                                f"no explicit typeface; required {args.required_font}"
                            )
                            font_violations.append(violation)
                            continue
                        unexpected = [
                            face for face in explicit if face.casefold() != required
                        ]
                        if unexpected:
                            violation = dict(record)
                            violation["reason"] = (
                                f"unexpected typeface(s) {unexpected}; "
                                f"required {args.required_font}"
                            )
                            font_violations.append(violation)
                    if font_violations:
                        examples = "; ".join(
                            f"{item['name'] or item['id']}: {item['reason']}"
                            for item in font_violations[:5]
                        )
                        slide_failures.append(
                            f"text font violations {len(font_violations)}; {examples}"
                        )
                if pictures and not native_shapes and not connectors:
                    slide_failures.append(
                        "slide is image-only: no native shapes, text, or connectors"
                    )

            failures.extend(
                f"slide {slide_number}: {message}" for message in slide_failures
            )
            slides.append(
                {
                    "slide_number": slide_number,
                    "member": member,
                    "native_shapes": len(native_shapes),
                    "native_text_shapes": len(text_shapes),
                    "native_connectors": len(connectors),
                    "required_font": args.required_font,
                    "font_usage": dict(sorted(font_usage.items())),
                    "font_objects": font_records,
                    "font_violations": font_violations,
                    "groups": len(groups),
                    "pictures": len(pictures),
                    "total_non_allowlisted_picture_coverage": round(
                        unallowlisted_coverage, 6
                    ),
                    "text_values": text_values,
                    "picture_objects": picture_records,
                    "failures": slide_failures,
                }
            )

    return {
        "pptx": str(pptx_path),
        "slide_size_emu": {"width": slide_width, "height": slide_height},
        "policy": {
            "strict_diagram": args.strict_diagram,
            "max_picture_coverage": args.max_picture_coverage,
            "max_total_picture_coverage": args.max_total_picture_coverage,
            "min_native_shapes": args.min_native_shapes,
            "min_native_text": args.min_native_text,
            "min_connectors": args.min_connectors,
            "min_pictures": args.min_pictures,
            "required_font": args.required_font,
            "allow_large_picture": sorted(args.allow_large_picture),
        },
        "slides": slides,
        "passed": not failures,
        "failures": failures,
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", help="PPTX file to inspect")
    parser.add_argument(
        "--strict-diagram",
        action="store_true",
        help="Require native text/connectors and reject image-only slides",
    )
    parser.add_argument(
        "--max-picture-coverage",
        type=float,
        default=0.60,
        help="Maximum permitted picture bounding-box area as a slide fraction",
    )
    parser.add_argument(
        "--max-total-picture-coverage",
        type=float,
        default=0.45,
        help="Maximum summed coverage of non-allow-listed pictures per slide",
    )
    parser.add_argument(
        "--min-native-shapes",
        type=int,
        default=1,
        help="Minimum number of native non-connector shapes per slide",
    )
    parser.add_argument(
        "--min-native-text",
        type=int,
        default=1,
        help="Minimum number of native shapes containing non-empty text per slide",
    )
    parser.add_argument(
        "--min-connectors",
        type=int,
        default=1,
        help="Minimum number of native connectors per slide",
    )
    parser.add_argument(
        "--min-pictures",
        type=int,
        default=0,
        help=(
            "Minimum number of separate picture objects per slide; set this from "
            "figure-plan.json to catch omitted accepted icon assets"
        ),
    )
    parser.add_argument(
        "--required-font",
        help=(
            "Require every non-empty native text shape to use this explicit "
            "typeface, for example Arial"
        ),
    )
    parser.add_argument(
        "--allow-large-picture",
        action="append",
        default=[],
        help="Exact picture name, object ID, or media target to allow; repeat as needed",
    )
    parser.add_argument("--json-out", help="Optional JSON report path")
    args = parser.parse_args(argv)
    if not 0 < args.max_picture_coverage <= 1:
        parser.error("--max-picture-coverage must be in (0, 1]")
    if not 0 < args.max_total_picture_coverage <= 1:
        parser.error("--max-total-picture-coverage must be in (0, 1]")
    if (
        args.min_native_shapes < 0
        or args.min_native_text < 0
        or args.min_connectors < 0
        or args.min_pictures < 0
    ):
        parser.error("minimum counts must be non-negative")
    args.allow_large_picture = set(args.allow_large_picture)
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    try:
        report = audit(args)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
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
