import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install_gfx1150_spill_baseline as baseline


class Gfx1150SpillBaselineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.upstream = root / "upstream.json"
        self.compiler = root / "clang++"
        self.snapshots = root / "snapshots"
        self.snapshots.mkdir()
        self.compiler.write_bytes(b"compiler")
        self.original = {"vgpr_spill": {"gfx1151": {"kernel": 2}}}
        self.upstream.write_text(json.dumps(self.original), encoding="utf-8")
        (self.snapshots / "qwen.json").write_text(
            json.dumps({"vgpr_spill": {"gfx1150": {"kernel": 5}}}), encoding="utf-8"
        )
        self.patches = (
            patch.object(baseline, "BASELINES", self.snapshots),
            patch.object(baseline, "COMPILER_SHA256", hashlib.sha256(b"compiler").hexdigest()),
        )
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def test_installs_exact_architecture_without_altering_other_baselines(self) -> None:
        baseline.install(self.upstream, self.compiler, "qwen", baseline.SOURCE_COMMIT)
        result = json.loads(self.upstream.read_text(encoding="utf-8"))
        self.assertEqual(result["vgpr_spill"]["gfx1150"], {"kernel": 5})
        self.assertEqual(result["vgpr_spill"]["gfx1151"], {"kernel": 2})

    def test_rejects_mismatched_commit_compiler_and_existing_baseline(self) -> None:
        with self.assertRaisesRegex(ValueError, "commit"):
            baseline.install(self.upstream, self.compiler, "qwen", "other")
        self.compiler.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "compiler"):
            baseline.install(self.upstream, self.compiler, "qwen", baseline.SOURCE_COMMIT)
        self.assertEqual(json.loads(self.upstream.read_text(encoding="utf-8")), self.original)
        self.compiler.write_bytes(b"compiler")
        baseline.install(self.upstream, self.compiler, "qwen", baseline.SOURCE_COMMIT)
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            baseline.install(self.upstream, self.compiler, "qwen", baseline.SOURCE_COMMIT)

    def test_rejects_invalid_spill_counts_without_modifying_upstream(self) -> None:
        snapshot = self.snapshots / "qwen.json"
        snapshot.write_text(json.dumps({"vgpr_spill": {"gfx1150": {"kernel": 0}}}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            baseline.install(self.upstream, self.compiler, "qwen", baseline.SOURCE_COMMIT)
        self.assertEqual(json.loads(self.upstream.read_text(encoding="utf-8")), self.original)
