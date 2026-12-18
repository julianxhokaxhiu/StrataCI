#!/usr/bin/env python3
import argparse
from pathlib import Path


DENY = 'NOT_OFFERED_GFX = ("gfx1103", "gfx1152")'
GFX1150_ROW = 'gfx1150'


def patch(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if text.count(DENY) != 1 or GFX1150_ROW not in text:
        raise RuntimeError("Unexpected upstream Qwen4 control source: Strata 0.2.34 gfx1150 route not found")
    family_path = path.with_name("qwen4_family.py")
    family_text = family_path.read_text(encoding="utf-8")
    if 'Q4LITE_BACKENDS: tuple = ()' not in family_text:
        raise RuntimeError("Unexpected upstream Qwen4 route source: lite engine is still enabled")
    if "gfx1150" not in family_text or "gfx1151" not in family_text:
        raise RuntimeError("Unexpected upstream Qwen4 route source: gfx1150 main route not found")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    patch(parser.parse_args().path)
