from pathlib import Path
import tempfile
import unittest

import patch_gfx1150_prompt as patcher


class Gfx1150PromptPatchTests(unittest.TestCase):
    def test_patch_enables_only_the_matching_upstream_default(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "arch_defaults.cpp"
            original = f"before\n{patcher.ORIGINAL_COMMENT}\n{patcher.ORIGINAL}\nafter\n"
            path.write_text(original, encoding="utf-8")
            patcher.patch(path)
            self.assertEqual(path.read_text(encoding="utf-8"),
                             f"before\n{patcher.PATCHED_COMMENT}\n{patcher.PATCHED}\nafter\n")
            with self.assertRaisesRegex(RuntimeError, "Unexpected gfx1150"):
                patcher.patch(path)

    def test_unknown_upstream_source_is_not_modified(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "arch_defaults.cpp"
            original = "unexpected upstream source\n"
            path.write_text(original, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Unexpected gfx1150"):
                patcher.patch(path)
            self.assertEqual(path.read_text(encoding="utf-8"), original)
