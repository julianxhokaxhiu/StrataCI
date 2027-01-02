import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_shape_engine as build


class ShapeBuildTests(unittest.TestCase):
    def test_dedicated_hip_uses_upstream_plan_and_requested_sdk(self) -> None:
        for family in ("nemochonk", "glimmer", "dsv41"):
            with self.subTest(family=family):
                plan = {
                    "configure": ["cmake", "-DNC_HIP_ARCH=gfx1150"],
                    "build": ["cmake", "--build", "build", "--target",
                              "ncx" if family == "nemochonk" else f"strata-{family}"],
                    "program": f"strata-{family}",
                    "build_json": {"build_id": "0123456789ab+rocm-x86_64"},
                }
                result = build.subprocess.CompletedProcess([], 0, json.dumps(plan))
                with patch.dict(os.environ, {"COMMIT": "0123456789abcdef", "JOBS": "2"}), \
                        patch("build_shape_engine.subprocess.run", return_value=result) as process, \
                        patch("build_shape_engine.run") as run:
                    binary, metadata = build.build_dedicated_hip(
                        Path("source"), Path("build"), Path("sdk"), family, ["gfx1150"], "0.1.98"
                    )
                    self.assertEqual(os.environ["HIP_PLATFORM"], "amd")
                command = process.call_args.args[0]
                self.assertIn(f"tools/packaging/{family}/build.py", command[1])
                self.assertEqual(command[command.index("--hip-archs") + 1], "gfx1150")
                self.assertEqual(command[command.index("--version") + 1], "0.1.98")
                self.assertEqual(command[command.index("--commit") + 1], "0123456789ab")
                self.assertIn("--dry-run", command)
                configure = run.call_args_list[0].args[0]
                self.assertIn("-DCMAKE_HIP_COMPILER=" + str(Path("sdk/llvm/bin/clang++")), configure)
                self.assertIn("-DCMAKE_PREFIX_PATH=sdk", configure)
                self.assertEqual(run.call_args_list[1].args[0], plan["build"])
                self.assertEqual(binary, Path("build") / f"strata-{family}")
                self.assertEqual(metadata, plan["build_json"])

    def test_dedicated_packages_keep_notices_identity_and_required_blas_data(self) -> None:
        for family in ("nemochonk", "glimmer", "dsv41"):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "engine").mkdir()
                (root / "engine/CMakeLists.txt").write_text("project(strata VERSION 0.1.98)")
                packaging = root / "tools/packaging" / family
                packaging.mkdir(parents=True)
                (packaging / f"NOTICE-{family}.txt").write_text("upstream notice")
                binary = root / f"strata-{family}"
                binary.write_bytes(b"binary")
                build_id = "0123456789ab+rocm-x86_64"
                env = {"FAMILY": family, "BACKEND": "hip", "PLATFORM": "linux-x86_64",
                       "VARIANT": "gfx1150", "ARCHS": "gfx1150", "HP": str(root / "sdk"),
                       "COMMIT": "0123456789abcdef"}
                with patch.dict(os.environ, env), patch("build_shape_engine.Path.resolve", return_value=root), \
                        patch("build_shape_engine.build_dedicated_hip",
                              return_value=(binary, {"build_id": build_id})), \
                        patch("build_shape_engine.prepare") as prepare, patch("build_shape_engine.run") as run:
                    build.main()
                stage = root / f"stage-{family}"
                metadata = json.loads((stage / "BUILD.json").read_text())
                self.assertEqual(metadata["archs"], ["gfx1150"])
                self.assertEqual(metadata["build_id"], build_id)
                self.assertEqual((stage / "licenses" / f"NOTICE-{family}.txt").read_text(), "upstream notice")
                self.assertEqual((stage / f"strata-{family}").read_bytes(), b"binary")
                collect = run.call_args_list[0].args[0]
                if family == "glimmer":
                    self.assertNotIn("--data", collect)
                else:
                    self.assertIn(f"{root}/lib/rocblas/library=rocblas/library", collect)
                    self.assertEqual(collect[collect.index("--data-arch") + 1], "gfx1150")
                prepare.assert_called_once_with(stage, root)
                package = run.call_args_list[-1].args[0]
                self.assertEqual(package[package.index("--build-id") + 1], build_id)
                self.assertEqual(package[package.index("--shape") + 1], family)
                self.assertEqual(package[package.index("--variant") + 1], "gfx1150")

    def test_dedicated_runners_reject_unsupported_targets_before_build(self) -> None:
        for family in ("nemochonk", "glimmer", "dsv41"):
            for override in ({"BACKEND": "cuda"}, {"ARCHS": "gfx1151"}, {"PLATFORM": "windows-x86_64"}):
                env = {"FAMILY": family, "BACKEND": "hip", "PLATFORM": "linux-x86_64",
                       "VARIANT": "gfx1150", "ARCHS": "gfx1150", **override}
                with self.subTest(family=family, override=override), patch.dict(os.environ, env), \
                        patch("build_shape_engine.run") as run:
                    with self.assertRaisesRegex(ValueError, "only Linux x86_64 HIP gfx1150"):
                        build.main()
                run.assert_not_called()

    def test_inkling_hip_uses_only_requested_gpu_architectures(self) -> None:
        with patch("build_shape_engine.run") as run:
            binary = build.build_inkling(
                Path("source"), Path("build"), "hip", ["gfx1150"], "linux-x86_64", Path("sdk")
            )
        configure = run.call_args_list[0].args[0]
        self.assertIn("-DSTRATA_HIP_ARCHS=gfx1150", configure)
        self.assertIn("-DSTRATA_ENABLE_HIP=ON", configure)
        self.assertIn("-DSTRATA_HIP_CXX=" + str(Path("sdk/llvm/bin/clang++")), configure)
        self.assertEqual(binary.name, "strata-inkling")
        self.assertEqual(run.call_args_list[1].args[0][3:5], ["--target", "strata-inkling"])

    def test_inkling_rdna2_linux_collects_rocblas_and_kernel_data(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "engine").mkdir()
            (root / "engine/CMakeLists.txt").write_text("project(strata VERSION 0.1.101)")
            binary = root / "runner"
            binary.write_bytes(b"binary")
            env = {"FAMILY": "inkling", "BACKEND": "hip", "PLATFORM": "linux-x86_64",
                   "VARIANT": "rx6000", "ARCHS": "gfx1030;gfx1031", "HP": str(root),
                   "COMMIT": "abc123"}
            with patch.dict(os.environ, env), patch("build_shape_engine.Path.resolve", return_value=root), \
                    patch("build_shape_engine.build_inkling", return_value=binary), \
                    patch("build_shape_engine.prepare"), patch("build_shape_engine.run") as run:
                build.main()
            collect = run.call_args_list[0].args[0]
            self.assertIn("librocblas.so*", collect)
            self.assertEqual(collect[collect.index("--data-arch") + 1], "gfx1030,gfx1031")
            self.assertIn(f"{root}/lib/rocblas/library=rocblas/library", collect)

    def test_inkling_rdna2_windows_stages_upstream_rocblas_and_library_path(self) -> None:
        for with_rocblas in (True, False):
            with self.subTest(with_rocblas=with_rocblas), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "engine").mkdir()
                (root / "engine/CMakeLists.txt").write_text("project(strata VERSION 0.1.101)")
                binary = root / "runner.exe"
                binary.write_bytes(b"binary")
                env = {"FAMILY": "inkling", "BACKEND": "hip", "PLATFORM": "windows-x86_64",
                       "VARIANT": "rdna2", "ARCHS": "gfx1030", "HP": str(root),
                       "COMMIT": "abc123"}

                def stage_rocm(stage: Path, sdk: Path, archs: list[str], exe: Path) -> None:
                    self.assertEqual((sdk, archs, exe), (root, ["gfx1030"], stage / "strata-inkling.exe"))
                    if with_rocblas:
                        folder = stage / "rocm/bin/rocblas/library"
                        folder.mkdir(parents=True)
                        (stage / "rocm/bin/rocblas.dll").write_bytes(b"dll")

                with patch.dict(os.environ, env), patch("build_shape_engine.Path.resolve", return_value=root), \
                        patch("build_shape_engine.build_inkling", return_value=binary), \
                        patch("build_shape_engine.runpy.run_path", return_value={"stage_windows_hip_rocm": stage_rocm}), \
                        patch("build_shape_engine.run") as run:
                    if with_rocblas:
                        build.main()
                        metadata = json.loads((root / "stage-inkling/BUILD.json").read_text())
                        self.assertEqual(metadata["lib_dirs"], ["rocm/bin"])
                        run.assert_called_once()
                    else:
                        with self.assertRaisesRegex(RuntimeError, "requires ROCm"):
                            build.main()
                        run.assert_not_called()

    def test_cuda_uses_plain_archs_for_native_blackwell_translation_unit(self) -> None:
        with patch("build_shape_engine.run") as run:
            build.build_inkling(Path("source"), Path("build"), "cuda", ["121"], "linux-aarch64", None)
        self.assertIn("-DSTRATA_INK_CUDA_ARCHS=121", run.call_args_list[0].args[0])
        with patch.dict(os.environ, {"ARCHS": ""}):
            self.assertEqual(build.architectures("cuda", "cuda13", "linux-aarch64"), ["121"])
            self.assertIn("120", build.architectures("cuda", "cuda12", "windows-x86_64"))

    def test_packages_are_distinct_shapes_with_builtin_vision(self) -> None:
        for family, shape, version in (("inkling", "inkling2", "0.1.65"), ("hy4", "hy4", "0.1.64")):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "engine/src/hy4flash/run").mkdir(parents=True)
                (root / "engine/CMakeLists.txt").write_text("project(strata VERSION 0.1.65)")
                (root / "engine/src/hy4flash/run/hy4_main.hip.cpp").write_text('#define HY4_VERSION "0.1.64"')
                binary = root / "runner"
                binary.write_bytes(b"binary")
                env = {"FAMILY": family, "BACKEND": "hip", "PLATFORM": "linux-x86_64",
                       "VARIANT": "gfx1150", "ARCHS": "gfx1150", "HP": str(root / "sdk"),
                       "COMMIT": "abc123"}
                with patch.dict(os.environ, env), patch("build_shape_engine.Path.resolve", return_value=root), \
                        patch("build_shape_engine.build_inkling", return_value=binary), \
                        patch("build_shape_engine.build_hy4_hip", return_value=binary), \
                        patch("build_shape_engine.prepare"), patch("build_shape_engine.run") as run:
                    build.main()
                package = run.call_args_list[-1].args[0]
                self.assertEqual(package[package.index("--shape") + 1], shape)
                self.assertEqual(package[package.index("--version") + 1], version)
                self.assertEqual(package[package.index("--arch") + 1], "gfx1150")
                stage = root / f"stage-{family}"
                self.assertEqual((stage / f"strata-{family}").read_bytes(), b"binary")
                self.assertFalse((stage / "strata-vision").exists())
                self.assertEqual(json.loads((stage / "BUILD.json").read_text())["vision"], "builtin")

    def test_unsupported_hy4_platform_fails_before_build(self) -> None:
        env = {"FAMILY": "hy4", "BACKEND": "metal", "PLATFORM": "macos-arm64"}
        with patch.dict(os.environ, env), patch("build_shape_engine.run") as run:
            with self.assertRaisesRegex(ValueError, "Linux x86_64 HIP and SYCL"):
                build.main()
        run.assert_not_called()

    def test_hy4_hip_uses_requested_archs_and_upstream_dispatch_defaults(self) -> None:
        with patch("build_shape_engine.build_hy4_objects", return_value=([], ["host.o"])), \
                patch("build_shape_engine.run") as run:
            build.build_hy4_hip(Path("source"), Path("build"), Path("sdk"), ["gfx1150"])
        command = run.call_args.args[0]
        self.assertEqual([arg for arg in command if arg.startswith("--offload-arch=")], ["--offload-arch=gfx1150"])
        self.assertNotIn("-DHY4_MMA=1", command)
        self.assertIn(str(Path("source/engine/src/hy4flash/run/mla_attn.hip.cpp")), command)

    def test_hy4_sycl_has_release_version_and_battlemage_fix(self) -> None:
        with patch.dict(os.environ, {"MKLROOT": "mkl"}), \
                patch("build_shape_engine.build_hy4_objects", return_value=([], ["host.o"])), \
                patch("build_shape_engine.run") as run:
            build.build_hy4_sycl(Path("source"), Path("build"), "0.1.65")
        command = run.call_args.args[0]
        self.assertIn('-DHY4_VERSION="0.1.65"', command)
        self.assertIn("-DHY4S_DISABLE_SG8", command)
        self.assertIn("-DHY4S_ENABLE_SG16_XMX", command)


if __name__ == "__main__":
    unittest.main()
