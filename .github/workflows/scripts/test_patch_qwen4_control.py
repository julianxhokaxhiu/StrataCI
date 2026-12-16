import importlib.util
from pathlib import Path
import tempfile
import unittest

import patch_qwen4_control as patcher


class Qwen4ControlPatchTests(unittest.TestCase):
    def test_patch_enables_only_gfx1150(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qwen4_fit.py"
            family_path = path.with_name("qwen4_family.py")
            path.write_text(
                "ENGINE_PICK = (\n" + patcher.STRIX_ROW + "\n)\n" + patcher.OLD_COMMENT
                + "\n" + patcher.OLD_DENY + "\n", encoding="utf-8"
            )
            family_path.write_text(
                "GGUF_PROGRAM = 'main'\nSTRATA_PROGRAM = 'q4lite'\n"
                + "QWEN4_HIP_MAIN_CLASSES = {\n" + patcher.OLD_HIP_MAIN_CLASS + "\n}\n"
                + patcher.OLD_Q4LITE_BACKENDS + "\n"
                + "PROGRAM_BY_SOURCE_BACKEND = { " + patcher.OLD_HIP_SOURCE_PROGRAM + " }\n"
                + "PACKAGE_PROGRAMS = { " + patcher.OLD_HIP_PACKAGE_PROGRAMS + " }\n",
                encoding="utf-8",
            )
            patcher.patch(path)
            spec = importlib.util.spec_from_file_location("patched_fit", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self.assertEqual(module.NOT_OFFERED_GFX, ("gfx1103", "gfx1152"))
            row = next(row for row in module.ENGINE_PICK if "gfx1150" in row["gfx"])
            self.assertEqual((row["backend"], row["level"], row["unified"]), ("hip", "compiled", True))
            self.assertEqual(next(row for row in module.ENGINE_PICK if "gfx1151" in row["gfx"])["level"], "tested")
            family_spec = importlib.util.spec_from_file_location("patched_family", family_path)
            family_module = importlib.util.module_from_spec(family_spec)
            family_spec.loader.exec_module(family_module)
            self.assertIn("gfx1150", family_module.QWEN4_HIP_MAIN_CLASSES["gfx11"])
            self.assertIn("gfx1151", family_module.QWEN4_HIP_MAIN_CLASSES["gfx11"])
            self.assertEqual(family_module.Q4LITE_BACKENDS, ())
            self.assertEqual(family_module.PROGRAM_BY_SOURCE_BACKEND[("strata", "hip")], "main")
            self.assertEqual(family_module.PACKAGE_PROGRAMS["hip"], ("main",))

    def test_unexpected_source_is_rejected_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qwen4_fit.py"
            path.write_text(patcher.OLD_DENY, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Unexpected upstream"):
                patcher.patch(path)
            self.assertEqual(path.read_text(encoding="utf-8"), patcher.OLD_DENY)

    def test_unexpected_route_source_is_rejected_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qwen4_fit.py"
            family_path = path.with_name("qwen4_family.py")
            path.write_text(
                "ENGINE_PICK = (\n" + patcher.STRIX_ROW + "\n)\n" + patcher.OLD_COMMENT
                + "\n" + patcher.OLD_DENY + "\n", encoding="utf-8"
            )
            original_family = (
                "QWEN4_HIP_MAIN_CLASSES = {}\n" + patcher.OLD_HIP_MAIN_CLASS + "\n"
            )
            family_path.write_text(
                original_family, encoding="utf-8"
            )
            original = path.read_text(encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Unexpected upstream"):
                patcher.patch(path)
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertEqual(family_path.read_text(encoding="utf-8"), original_family)


if __name__ == "__main__":
    unittest.main()
