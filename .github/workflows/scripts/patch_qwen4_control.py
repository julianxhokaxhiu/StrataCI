#!/usr/bin/env python3
import argparse
from pathlib import Path


OLD_DENY = 'NOT_OFFERED_GFX = ("gfx1103", "gfx1150", "gfx1152")'
NEW_DENY = 'NOT_OFFERED_GFX = ("gfx1103", "gfx1152")'
STRIX_ROW = '    {"key": "strix", "label": "AMD Ryzen AI Max+ / Radeon 8060S (Strix Halo)", "backend": "hip", "gfx": ("gfx1151",), "level": "tested", "unified": True},'
GFX1150_ROW = '    {"key": "strix_point", "label": "AMD Radeon 880M / 890M (Strix Point, experimental)", "backend": "hip", "gfx": ("gfx1150",), "level": "compiled", "unified": True},'
OLD_COMMENT = '#: not offered: the smaller 780M / 890M class iGPUs (gfx1103 / gfx1150 / gfx1152); Strix Halo (gfx1151) is in ENGINE_PICK above'
NEW_COMMENT = '#: not offered: gfx1103 and gfx1152; gfx1150 is enabled experimentally in this custom build'
OLD_HIP_MAIN_CLASS = '    "gfx11": ("gfx1100", "gfx1101", "gfx1102", "gfx1151"),           # the archs the rx7900 / halo / Windows rdna3 packages are built for'
NEW_HIP_MAIN_CLASS = '    "gfx11": ("gfx1100", "gfx1101", "gfx1102", "gfx1150", "gfx1151"),  # gfx1150 is experimental in this custom build'
OLD_Q4LITE_BACKENDS = 'Q4LITE_BACKENDS = ("hip",)'
NEW_Q4LITE_BACKENDS = "Q4LITE_BACKENDS = ()"
OLD_HIP_SOURCE_PROGRAM = '("strata", "hip"): STRATA_PROGRAM'
NEW_HIP_SOURCE_PROGRAM = '("strata", "hip"): GGUF_PROGRAM'
OLD_HIP_PACKAGE_PROGRAMS = '"hip": (GGUF_PROGRAM, STRATA_PROGRAM)'
NEW_HIP_PACKAGE_PROGRAMS = '"hip": (GGUF_PROGRAM,)'


def patch(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    changes = ((OLD_DENY, NEW_DENY), (STRIX_ROW, STRIX_ROW + "\n" + GFX1150_ROW),
               (OLD_COMMENT, NEW_COMMENT))
    for old, new in changes:
        if text.count(old) != 1:
            raise RuntimeError(f"Unexpected upstream Qwen4 control source: expected exactly one {old}")
        text = text.replace(old, new, 1)

    family_path = path.with_name("qwen4_family.py")
    family_text = family_path.read_text(encoding="utf-8")
    family_changes = (
        (OLD_HIP_MAIN_CLASS, NEW_HIP_MAIN_CLASS),
        (OLD_Q4LITE_BACKENDS, NEW_Q4LITE_BACKENDS),
        (OLD_HIP_SOURCE_PROGRAM, NEW_HIP_SOURCE_PROGRAM),
        (OLD_HIP_PACKAGE_PROGRAMS, NEW_HIP_PACKAGE_PROGRAMS),
    )
    for old, new in family_changes:
        if family_text.count(old) != 1:
            raise RuntimeError(f"Unexpected upstream Qwen4 control source: expected exactly one {old}")
        family_text = family_text.replace(old, new, 1)

    path.write_text(text, encoding="utf-8", newline="\n")
    family_path.write_text(family_text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    patch(parser.parse_args().path)
