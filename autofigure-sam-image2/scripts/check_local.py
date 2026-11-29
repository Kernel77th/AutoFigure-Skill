#!/usr/bin/env python3
"""Run the environment check with the configured SAM3 Python and checkpoint."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from local_config import load_local_config


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    script_path = Path(__file__)
    config = load_local_config(script_path)
    python_path = Path(config["python"])
    checkpoint_path = Path(config["checkpoint"])
    if not python_path.is_file():
        raise FileNotFoundError(f"Configured SAM3 Python does not exist: {python_path}")
    if not checkpoint_path.is_file():
        raise FileNotFoundError(f"Configured SAM3 checkpoint does not exist: {checkpoint_path}")
    expected_hash = str(config.get("checkpoint_sha256", "")).lower()
    actual_hash = sha256_file(checkpoint_path)
    if expected_hash and actual_hash != expected_hash:
        raise RuntimeError(
            f"SAM3 checkpoint SHA-256 mismatch: expected {expected_hash}, got {actual_hash}"
        )
    print(f"checkpoint_sha256={actual_hash}")
    check_script = script_path.resolve().parent / "check_environment.py"
    result = subprocess.run(
        [str(python_path), str(check_script), "--checkpoint", str(checkpoint_path)],
        check=False,
    )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
