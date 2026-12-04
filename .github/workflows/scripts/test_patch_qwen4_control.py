import importlib.util
from pathlib import Path
import tempfile
import unittest

import patch_qwen4_control as patcher


class Qwen4ControlPatchTests(unittest.TestCase):
    def test_patch_enables_only_gfx1150(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qwen4_fit.py"
            path.write_text(
                "ENGINE_PICK = (\n" + patcher.STRIX_ROW + "\n)\n" + patcher.OLD_COMMENT
                + "\n" + patcher.OLD_DENY + "\n", encoding="utf-8"
            )
            patcher.patch(path)
            spec = importlib.util.spec_from_file_location("patched_fit", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self.assertEqual(module.NOT_OFFERED_GFX, ("gfx1103", "gfx1152"))
            row = next(row for row in module.ENGINE_PICK if "gfx1150" in row["gfx"])
            self.assertEqual((row["backend"], row["level"], row["unified"]), ("hip", "compiled", True))
            self.assertEqual(next(row for row in module.ENGINE_PICK if "gfx1151" in row["gfx"])["level"], "tested")

    def test_unexpected_source_is_rejected_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qwen4_fit.py"
            path.write_text(patcher.OLD_DENY, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Unexpected upstream"):
                patcher.patch(path)
            self.assertEqual(path.read_text(encoding="utf-8"), patcher.OLD_DENY)


if __name__ == "__main__":
    unittest.main()
