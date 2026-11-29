#!/usr/bin/env python3
"""Check the local runtime required by the AutoFigure SAM + Image2 skill."""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import sys
from pathlib import Path


def module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check the configured local SAM3 runtime")
    parser.add_argument("--checkpoint", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    modules = {name: module_available(name) for name in ("numpy", "PIL", "torch", "sam3")}
    checkpoint_ok = args.checkpoint is None or args.checkpoint.is_file()
    report: dict[str, object] = {
        "python": platform.python_version(),
        "python_ok": sys.version_info >= (3, 12),
        "modules": modules,
        "cuda_available": None,
        "torch_version": None,
        "checkpoint": str(args.checkpoint.resolve()) if args.checkpoint else None,
        "checkpoint_ok": checkpoint_ok,
        "ready": False,
    }

    if modules["torch"]:
        try:
            import torch

            report["torch_version"] = torch.__version__
            report["cuda_available"] = bool(torch.cuda.is_available())
        except Exception as exc:  # pragma: no cover - environment-specific failure
            report["torch_error"] = str(exc)

    if modules["sam3"]:
        try:
            import sam3

            report["sam3_version"] = getattr(sam3, "__version__", "unknown")
            report["sam3_path"] = str(Path(sam3.__file__).resolve())
        except Exception as exc:  # pragma: no cover - environment-specific failure
            report["sam3_import_error"] = str(exc)
            modules["sam3"] = False

    report["ready"] = bool(report["python_ok"] and all(modules.values()) and checkpoint_ok)
    print(json.dumps(report, indent=2, ensure_ascii=False))

    if not report["ready"]:
        print("\nNot ready. Read references/setup.md in the skill directory.", file=sys.stderr)
        return 1
    if report["cuda_available"] is False:
        print(
            "\nWarning: SAM3 is available but CUDA was not detected; inference may be very slow "
            "and the upstream supported configuration expects a CUDA GPU.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
