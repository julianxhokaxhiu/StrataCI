#!/usr/bin/env python3
"""Enable upstream's integrated GPU prompt set by default for gfx1150 builds."""

import argparse
from pathlib import Path


ORIGINAL = '    if (windows && strata::kernels::gfx_arch_is(gcn_arch, "gfx1150")) return true;'
PATCHED = '    if (strata::kernels::gfx_arch_is(gcn_arch, "gfx1150")) return true;'
ORIGINAL_COMMENT = "    // 0.2.34 (GFX1150, builds with gfx1150 only): the Radeon 890M on Windows gets the matrix-core prompt set by default.  Measured on the"
PATCHED_COMMENT = "    // StrataCI also enables this on Linux (not yet measured).  Upstream's 0.2.34 Windows measurement was on the"


def patch(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if (text.count(ORIGINAL) != 1 or text.count(PATCHED) != 0
            or text.count(ORIGINAL_COMMENT) != 1):
        raise RuntimeError(f"Unexpected gfx1150 prompt default in {path}")
    text = text.replace(ORIGINAL_COMMENT, PATCHED_COMMENT, 1)
    path.write_text(text.replace(ORIGINAL, PATCHED, 1), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    patch(parser.parse_args().path)
