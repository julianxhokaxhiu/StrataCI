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
        (engine / "CMakeLists.txt").write_text("project(strata VERSION 0.1.99 LANGUAGES CXX)\n")
        (packaging / "build_hip_linux.sh").write_text(
            """#!/usr/bin/env bash
set -eu
printf '%s\\n' "$SHAPE" "$PKGVER" "$ARCHS" > ../build-env.txt
printf '%s\\n' "${STRATA_CMAKE_EXTRA:-}" > ../cmake-extra.txt
if [[ "${BUILD_FAIL:-}" == 1 ]]; then
  mkdir -p "work-$VARIANT"
  printf '%s\\n' 'engine built rc=1' > "work-$VARIANT/build.status"
  printf '%s\\n' 'compiler diagnostic' > "work-$VARIANT/build.log"
  exit 42
fi
mkdir -p "work-$VARIANT/stage"
printf '#!/bin/sh\\necho %s\\n' "${GEOMETRY:-q4_lite}" > "work-$VARIANT/stage/strata"
chmod +x "work-$VARIANT/stage/strata"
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
    *'["version"]'*) printf '%s\\n' 0.1.99 ;;
    *'["id"]'*) printf '%s\\n' "${COMPONENT:-strata}" ;;
  esac
elif [[ "$1" == tools/packaging/package_engine.py ]]; then
  printf '%s\\n' "$@" > ../package-args.txt
elif [[ "$1" == .github/workflows/scripts/prepare_linux_hip_package.py ]]; then
  printf '%s\\n' "$@" > archive-prepare.txt
elif [[ "$1" == strata/tools/packaging/binary_deps.py ]]; then
  printf '%s\\n' "$@" > archive-deps.txt
elif [[ "$1" == strata/tools/packaging/hip_runtime_check.py ]]; then
  printf '%s\\n' "$@" > archive-runtime.txt
elif [[ "$1" == strata/tools/packaging/*/verify_pkg.py ]]; then
  printf '%s\\n' "$@" > archive-family.txt
  (cd "$2" && "$2/strata-$FAMILY" --version)
elif [[ "$1" == */patch_gfx1150_prompt.py ]]; then
  printf '%s\\n' "$@" > ../patch-args.txt
elif [[ "$1" == */install_gfx1150_spill_baseline.py ]]; then
  printf '%s\\n' "$@" > ../spill-baseline-args.txt
fi
""", encoding="utf-8"
        )
        python.chmod(0o755)
        self.env = os.environ.copy()
        self.env.pop("HIP_LTO_PARTITIONS", None)
        self.env.pop("STRATA_CMAKE_EXTRA", None)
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

    def test_qwen_uses_source_version_and_builds_main_engine_only(self) -> None:
        result = self.run_build("qwen")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "build-env.txt").read_text().splitlines(), ["", "0.1.99", "gfx1150"])
        args = (self.root / "package-args.txt").read_text().splitlines()
        self.assertNotIn("--shape", args)
        self.assertFalse((self.root / "strata" / "work-gfx1150" / "stage" / "strata-q4-lite").exists())

    def test_q4lite_builds_geometry_with_minimum_runtime(self) -> None:
        result = self.run_build("q4-lite")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "build-env.txt").read_text().splitlines(), ["q4_lite", "0.1.99", "gfx1150"])
        args = (self.root / "package-args.txt").read_text().splitlines()
        self.assertEqual(args[args.index("--shape") + 1], "q4_lite")
        self.assertEqual(args[args.index("--min-runtime") + 1], "0.1.84")

    def test_invalid_engine_source_version_is_rejected(self) -> None:
        (self.root / "strata/engine/CMakeLists.txt").write_text("project(strata LANGUAGES CXX)\n")
        result = self.run_build("qwen")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid engine source version", result.stderr)
        self.assertFalse((self.root / "build-env.txt").exists())

    def test_failed_hip_build_reports_upstream_logs(self) -> None:
        result = self.run_build("qwen", BUILD_FAIL="1")
        self.assertEqual(result.returncode, 42)
        self.assertIn("engine built rc=1", result.stderr)
        self.assertIn("compiler diagnostic", result.stderr)

    def test_gfx1150_enables_prompt_patch_and_lto_with_overrides(self) -> None:
        for family, lto in (("qwen", "auto"), ("qwen", "0"), ("q4-lite", "4")):
            with self.subTest(family=family, lto=lto):
                result = self.run_build(family, HIP_LTO_PARTITIONS=lto, STRATA_CMAKE_EXTRA="-DOTHER=ON")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((self.root / "cmake-extra.txt").read_text().strip(),
                                 f"-DOTHER=ON -DSTRATA_HIP_LTO_PARTITIONS={lto}")
                self.assertIn("engine/src/core/arch_defaults.cpp", (self.root / "patch-args.txt").read_text())
                self.assertIn(family, (self.root / "spill-baseline-args.txt").read_text().splitlines())

    def test_gfx1150_lto_defaults_to_auto(self) -> None:
        result = self.run_build("qwen")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "cmake-extra.txt").read_text().strip(),
                         "-DSTRATA_HIP_LTO_PARTITIONS=auto")

    def test_invalid_or_duplicate_lto_configuration_fails(self) -> None:
        for env in ({"HIP_LTO_PARTITIONS": "bad"},
                    {"STRATA_CMAKE_EXTRA": "-DSTRATA_HIP_LTO_PARTITIONS=4"}):
            with self.subTest(env=env):
                result = self.run_build("qwen", **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((self.root / "build-env.txt").exists())

    def test_q4lite_rejects_wrong_geometry_and_architecture(self) -> None:
        result = self.run_build("q4-lite", GEOMETRY="flash_next")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unexpected Qwen4 geometry", result.stderr)
        result = self.run_build("q4-lite", ARCHS="gfx1151")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("only Linux x86_64 HIP gfx1150", result.stderr)

    def test_qwen4_archive_keeps_main_program_only(self) -> None:
        package = self.root / "strata" / "work-gfx1150" / "components" / "engine" / "0.1.84-linux-x86_64-hip-gfx1150"
        (package / "tuning").mkdir(parents=True)
        (package / "BUILD.json").write_text('{"hipblaslt_version": 100500}', encoding="utf-8")
        (package / "tuning" / "gfx1150-hipblaslt-100500.txt").write_text(
            "STRATA_HIPBLASLT_TUNING_V1 gfx1150 100500\n", encoding="utf-8"
        )
        (package / "strata").write_bytes(b"program")
        env = {**self.env, "FAMILY": "q4-lite", "COMPONENT": "strata-q4-lite", "STRATA_HIPBLASLT_VERSION": "100500",
               "STRATA_REQUIRED_TUNING_ARCHS": "gfx1150"}
        result = subprocess.run(
            ["bash", ".github/workflows/scripts/archive-linux-engine.sh"],
            cwd=self.root, env=env, text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("q4-lite", (self.root / "archive-prepare.txt").read_text().splitlines())
        self.assertTrue((self.root / "archive-deps.txt").is_file())
        self.assertTrue((self.root / "archive-runtime.txt").is_file())
        archive = self.root / "dist" / "strata-q4-lite-0.1.84-linux-x86_64-hip-gfx1150.tar.gz"
        with tarfile.open(archive, "r:gz") as tar:
            names = {name.removeprefix("./") for name in tar.getnames()}
        self.assertIn("strata", names)
        self.assertNotIn("strata-q4-lite", names)

    def test_dedicated_archives_run_family_runtime_and_dependency_checks(self) -> None:
        for family in ("nemochonk", "glimmer", "dsv41"):
            with self.subTest(family=family):
                package = self.root / "strata" / f"out-engine-{family}" / "0.1.98-linux-x86_64-hip-gfx1150"
                package.mkdir(parents=True)
                executable = package / f"strata-{family}"
                executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                executable.chmod(0o755)
                result = subprocess.run(
                    ["bash", ".github/workflows/scripts/archive-linux-engine.sh"],
                    cwd=self.root, env={**self.env, "FAMILY": family, "COMPONENT": f"strata-{family}"},
                    text=True, capture_output=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue((self.root / "archive-runtime.txt").is_file())
                self.assertTrue((self.root / "archive-deps.txt").is_file())
                self.assertIn(f"/{family}/verify_pkg.py", (self.root / "archive-family.txt").read_text())
                archive = self.root / "dist" / f"strata-{family}-0.1.98-linux-x86_64-hip-gfx1150.tar.gz"
                self.assertTrue(archive.is_file())


if __name__ == "__main__":
    unittest.main()
