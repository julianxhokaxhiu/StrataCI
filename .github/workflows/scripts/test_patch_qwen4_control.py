from pathlib import Path
import tempfile
import unittest

import patch_qwen4_control as patcher


class Qwen4ControlPatchTests(unittest.TestCase):
    def test_native_strata_0_2_34_source_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qwen4_fit.py"
            family_path = path.with_name("qwen4_family.py")
            path.write_text(
                'NOT_OFFERED_GFX = ("gfx1103", "gfx1152")\n'
                '{"gfx": ("gfx1150",), "level": "tested"}\n',
                encoding="utf-8",
            )
            family_path.write_text(
                'Q4LITE_BACKENDS: tuple = ()\n'
                '"gfx11": ("gfx1100", "gfx1101", "gfx1102", "gfx1150", "gfx1151")\n',
                encoding="utf-8",
            )
            patcher.patch(path)

    def test_missing_gfx1150_route_is_rejected_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qwen4_fit.py"
            family_path = path.with_name("qwen4_family.py")
            original = 'NOT_OFFERED_GFX = ("gfx1103", "gfx1152")\n'
            path.write_text(original, encoding="utf-8")
            family_path.write_text('Q4LITE_BACKENDS: tuple = ()\n', encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "gfx1150 route not found"):
                patcher.patch(path)
            self.assertEqual(path.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
