#!/usr/bin/env python3
"""Install the recorded gfx1150 spill baseline into an upstream source checkout."""

import argparse
import hashlib
import json
from pathlib import Path


SOURCE_COMMIT = "3a78c82f1db91b6caccec3d5a8b0a4a284372aa0"
COMPILER_SHA256 = "1cfe274fcb8f92e5ccb423173e207dda6036e4a9efcfcdf29193049849d33979"
BASELINES = Path(__file__).resolve().parent.parent / "hip-spill-baselines"


def install(upstream: Path, compiler: Path, family: str, commit: str) -> None:
    if commit != SOURCE_COMMIT:
        raise ValueError(f"No gfx1150 spill baseline for upstream commit {commit}")
    if family not in ("qwen", "q4-lite"):
        raise ValueError(f"No gfx1150 spill baseline for family {family}")
    with compiler.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != COMPILER_SHA256:
        raise ValueError("ROCm compiler does not match the gfx1150 spill baseline")
    current = json.loads(upstream.read_text(encoding="utf-8"))
    snapshot = json.loads((BASELINES / f"{family}.json").read_text(encoding="utf-8"))
    archs = current["vgpr_spill"]
    gfx1150 = snapshot["vgpr_spill"]["gfx1150"]
    if ("gfx1150" in archs or "gfx1151" not in archs or not gfx1150
            or any(not isinstance(name, str) or not name or type(count) is not int or count <= 0
                   for name, count in gfx1150.items())):
        raise ValueError("Unexpected upstream or gfx1150 spill baseline")
    archs["gfx1150"] = gfx1150
    upstream.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("upstream", type=Path)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("family", choices=("qwen", "q4-lite"))
    parser.add_argument("commit")
    args = parser.parse_args()
    install(args.upstream, args.compiler, args.family, args.commit)
