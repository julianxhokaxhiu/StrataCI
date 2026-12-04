#!/usr/bin/env python3
import argparse
from pathlib import Path


OLD_DENY = 'NOT_OFFERED_GFX = ("gfx1103", "gfx1150", "gfx1152")'
NEW_DENY = 'NOT_OFFERED_GFX = ("gfx1103", "gfx1152")'
STRIX_ROW = '    {"key": "strix", "label": "AMD Ryzen AI Max+ / Radeon 8060S (Strix Halo)", "backend": "hip", "gfx": ("gfx1151",), "level": "tested", "unified": True},'
GFX1150_ROW = '    {"key": "strix_point", "label": "AMD Radeon 880M / 890M (Strix Point, experimental)", "backend": "hip", "gfx": ("gfx1150",), "level": "compiled", "unified": True},'
OLD_COMMENT = '#: not offered: the smaller 780M / 890M class iGPUs (gfx1103 / gfx1150 / gfx1152); Strix Halo (gfx1151) is in ENGINE_PICK above'
NEW_COMMENT = '#: not offered: gfx1103 and gfx1152; gfx1150 is enabled experimentally in this custom build'


def patch(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    changes = ((OLD_DENY, NEW_DENY), (STRIX_ROW, STRIX_ROW + "\n" + GFX1150_ROW),
               (OLD_COMMENT, NEW_COMMENT))
    for old, new in changes:
        if text.count(old) != 1:
            raise RuntimeError(f"Unexpected upstream Qwen4 control source: expected exactly one {old}")
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    patch(parser.parse_args().path)
