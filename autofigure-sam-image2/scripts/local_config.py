#!/usr/bin/env python3
"""Shared loader for the personal local SAM3 runtime configuration."""

from __future__ import annotations

import json
import os
from pathlib import Path


def load_local_config(script_path: Path) -> dict[str, Path | str | bool]:
    skill_root = script_path.resolve().parent.parent
    config_path = Path(
        os.environ.get(
            "AUTOFIGURE_SAM3_CONFIG",
            str(skill_root / "references" / "local_runtime.json"),
        )
    ).expanduser()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    overrides = {
        "python": os.environ.get("AUTOFIGURE_SAM3_PYTHON"),
        "sam3_source": os.environ.get("AUTOFIGURE_SAM3_SOURCE"),
        "checkpoint": os.environ.get("AUTOFIGURE_SAM3_CHECKPOINT"),
    }
    for key, value in overrides.items():
        if value:
            raw[key] = value
    config: dict[str, Path | str | bool] = dict(raw)
    for key in ("python", "sam3_source", "checkpoint"):
        if not raw.get(key):
            raise ValueError(
                f"Missing local SAM3 setting '{key}' in {config_path}. "
                "Edit references/local_runtime.json or set the matching "
                "AUTOFIGURE_SAM3_* environment variable."
            )
        config[key] = Path(str(raw[key])).expanduser().resolve()
    return config
