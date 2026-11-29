#!/usr/bin/env python3
"""Launch local SAM3 segmentation with the configured isolated runtime."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from local_config import load_local_config


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the configured local SAM3 pipeline")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--prompts", default="icon,person,robot,animal,device,diagram element"
    )
    parser.add_argument("--min-score", type=float, default=0.45)
    parser.add_argument("--dedupe-iou", type=float, default=0.85)
    parser.add_argument("--padding", type=int, default=4)
    parser.add_argument("--max-objects", type=int, default=64)
    parser.add_argument("--device", choices=("auto", "cuda", "cpu", "mps"), default="auto")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    script_path = Path(__file__)
    config = load_local_config(script_path)
    python_path = Path(config["python"])
    checkpoint_path = Path(config["checkpoint"])
    if not python_path.is_file():
        raise FileNotFoundError(f"Configured SAM3 Python does not exist: {python_path}")
    if not checkpoint_path.is_file():
        raise FileNotFoundError(f"Configured SAM3 checkpoint does not exist: {checkpoint_path}")
    segment_script = script_path.resolve().parent / "segment_figure.py"
    command = [
        str(python_path),
        str(segment_script),
        "--input", str(args.input.resolve()),
        "--output-dir", str(args.output_dir.resolve()),
        "--prompts", args.prompts,
        "--min-score", str(args.min_score),
        "--dedupe-iou", str(args.dedupe_iou),
        "--padding", str(args.padding),
        "--max-objects", str(args.max_objects),
        "--device", args.device,
        "--checkpoint", str(checkpoint_path),
    ]
    result = subprocess.run(command, check=False)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
