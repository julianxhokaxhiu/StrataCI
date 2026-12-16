import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("build-linux-engine.sh")


@unittest.skipUnless(shutil.which("bash"), "bash is required")
class LinuxBuildRoutingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        scripts = self.root / ".github" / "workflows" / "scripts"
        scripts.mkdir(parents=True)
        shutil.copy2(SCRIPT, scripts / SCRIPT.name)
        shutil.copy2(SCRIPT.with_name("archive-linux-engine.sh"), scripts / "archive-linux-engine.sh")
        packaging = self.root / "strata" / "tools" / "packaging"
        packaging.mkdir(parents=True)
        engine = self.root / "strata" / "engine"
        engine.mkdir()
        (engine / "CMakeLists.txt").write_text("project(strata VERSION 0.1.75.0 LANGUAGES CXX)\n")
        (engine / "src" / "q4lite").mkdir(parents=True)
        (engine / "src" / "q4lite" / "CMakeLists.txt").touch()
        (packaging / "build_hip_linux.sh").write_text(
            """#!/usr/bin/env bash
set -eu
printf '%s\\n' "$SHAPE" "$PKGVER" "$ARCHS" > ../build-env.txt
mkdir -p "work-$VARIANT/stage"
printf '#!/bin/sh\\necho %s\\n' "${GEOMETRY:-q4_lite}" > "work-$VARIANT/stage/strata"
chmod +x "work-$VARIANT/stage/strata"
if [ -z "${VISION_ONLY:-}" ] && [ "${SHAPE:-}" = q4_lite ] && [ -f engine/src/q4lite/CMakeLists.txt ]; then
  printf '#!/bin/sh\\nexit 0\\n' > "work-$VARIANT/stage/strata-q4-lite"
  chmod +x "work-$VARIANT/stage/strata-q4-lite"
fi
""", encoding="utf-8"
        )
        tools = self.root / "bin"
        tools.mkdir()
        python = tools / "python3"
        python.write_text(
            """#!/usr/bin/env bash
set -eu
if [[ "$1" == -c ]]; then
  case "$2" in
    *'["archs"]'*) printf '%s\\n' gfx1150 ;;
    *'["version"]'*) printf '%s\\n' 0.1.75.0 ;;
    *'["id"]'*) printf '%s\\n' strata-q4-lite ;;
  esac
elif [[ "$1" == tools/packaging/package_engine.py ]]; then
  printf '%s\\n' "$@" > ../package-args.txt
elif [[ "$1" == .github/workflows/scripts/prepare_linux_hip_package.py ]]; then
  printf '%s\\n' "$@" > archive-prepare.txt
elif [[ "$1" == strata/tools/packaging/binary_deps.py ]]; then
  printf '%s\\n' "$@" > archive-deps.txt
fi
""", encoding="utf-8"
        )
        python.chmod(0o755)
        self.env = os.environ.copy()
        self.env.update({
            "PATH": str(tools) + os.pathsep + self.env["PATH"],
            "BACKEND": "hip", "VARIANT": "gfx1150", "ARCHS": "gfx1150",
            "PLATFORM": "linux-x86_64", "COMMIT": "test-commit", "HP": str(self.root),
            "RUNNER_TEMP": str(self.root), "STRATA_REQUIRED_TUNING_ARCHS": "", "JOBS": "1",
        })

    def run_build(self, family: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", ".github/workflows/scripts/build-linux-engine.sh"],
            cwd=self.root, env={**self.env, "FAMILY": family, **env},
            text=True, capture_output=True,
        )

    def test_qwen4_and_qwen_use_distinct_shapes_and_versions(self) -> None:
        result = self.run_build("q4-lite")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "build-env.txt").read_text().splitlines(), ["q4_lite", "0.1.75.0", "gfx1150"])
        self.assertFalse((self.root / "strata" / "work-gfx1150" / "stage" / "strata-q4-lite").exists())
        args = (self.root / "package-args.txt").read_text().splitlines()
        self.assertEqual(args[args.index("--shape") + 1], "q4_lite")
        result = self.run_build("qwen")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "build-env.txt").read_text().splitlines(), ["", "0.1.83", "gfx1150"])
        self.assertNotIn("--shape", (self.root / "package-args.txt").read_text().splitlines())

    def test_qwen4_rejects_missing_source_version(self) -> None:
        (self.root / "strata" / "engine" / "CMakeLists.txt").write_text("project(strata)\n")
        result = self.run_build("q4-lite")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid Qwen4 source version", result.stderr)

    def test_qwen4_rejects_unexpected_upstream_recipe(self) -> None:
        (self.root / "strata" / "tools" / "packaging" / "build_hip_linux.sh").write_text("#!/bin/sh\n")
        result = self.run_build("q4-lite")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("standalone Qwen4 build rule not found", result.stderr)

    def test_qwen4_rejects_wrong_geometry_and_unsupported_architecture(self) -> None:
        result = self.run_build("q4-lite", GEOMETRY="flash_next")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unexpected Qwen4 geometry: flash_next", result.stderr)
        result = self.run_build("q4-lite", ARCHS="gfx1151")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("only Linux x86_64 HIP gfx1150", result.stderr)

    def test_qwen4_archive_keeps_main_program_and_component_name(self) -> None:
        package = self.root / "strata" / "work-gfx1150" / "components" / "engine" / "0.1.75.0-linux-x86_64-hip-gfx1150"
        (package / "tuning").mkdir(parents=True)
        (package / "BUILD.json").write_text('{"hipblaslt_version": 100500}', encoding="utf-8")
        (package / "tuning" / "gfx1150-hipblaslt-100500.txt").write_text(
            "STRATA_HIPBLASLT_TUNING_V1 gfx1150 100500\n", encoding="utf-8"
        )
        (package / "strata").write_bytes(b"program")
        env = {**self.env, "FAMILY": "q4-lite", "STRATA_HIPBLASLT_VERSION": "100500",
               "STRATA_REQUIRED_TUNING_ARCHS": "gfx1150"}
        result = subprocess.run(
            ["bash", ".github/workflows/scripts/archive-linux-engine.sh"],
            cwd=self.root, env=env, text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("q4-lite", (self.root / "archive-prepare.txt").read_text().splitlines())
        self.assertTrue((self.root / "archive-deps.txt").is_file())
        archive = self.root / "dist" / "strata-q4-lite-0.1.75.0-linux-x86_64-hip-gfx1150.tar.gz"
        with tarfile.open(archive, "r:gz") as tar:
            names = {name.removeprefix("./") for name in tar.getnames()}
        self.assertIn("strata", names)
        self.assertNotIn("strata-q4-lite", names)


if __name__ == "__main__":
    unittest.main()
