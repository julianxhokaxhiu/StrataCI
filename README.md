# StrataCI

StrataCI builds engine packages from [Strata](https://github.com/Niko1221/Strata) and publishes them to a GitHub Release. Run **Build Strata engines** from the Actions tab; `STRATA_TAG` selects the upstream checkout and release tag.

The workflow targets **Strata v0.2.49 (engine / Control 0.1.101)**. It builds Linux x86_64 HIP packages specifically for the **Radeon 890M / 880M (gfx1150)**:

| Family | Component | Build |
| --- | --- | --- |
| Qwen3.8-Flash-Next | `strata-engine` | Main engine, default geometry |
| Qwen4-35B-A3B | `strata-q4-lite` | Main engine, `q4_lite` geometry |
| NemoChonk-Nano-95B-A7B | `strata-nemochonk` | Dedicated `ncx` runtime |
| Muse-Glimmer 1.5 30B | `strata-glimmer` | Dedicated runner, no BLAS libraries |
| DeepSeek-V4.1-Flash-1214 | `strata-dsv41` | Dedicated runner |

Reviewing the changes from v0.2.34 through v0.2.46 identified NemoChonk (v0.2.35), Muse-Glimmer (v0.2.38), and the unified DeepSeek V4.1 engine (v0.2.39) as the new dedicated engines. Inkling, Hy4, and Ling-3.2 already have gfx1150 packages in the upstream feed; use those packages rather than building them here. The v0.2.46 feed also lists gfx1150 in the other families' multi-architecture packages; these custom builds use a gfx1150-specific SDK and architecture list instead.

Upstream v0.2.48 and v0.2.49 update the existing engines and Control, including Qwen4 and NemoChonk stability fixes and Glimmer improvements. They do not add another engine family to this matrix. Inkling's optional RDNA2 builds now bundle rocBLAS as required by v0.2.49.

The new runners reuse upstream's build plans, including NemoChonk's `ncx` target rather than its older GGUF-only runner. Packages retain the required ROCm kernel payloads, runtime libraries, and notices. Publishing verifies runtime dependencies, upstream's broken-runtime guard, and the dedicated runners' package checks. GPU initialization and inference on an actual 890M still need hardware validation.

## gfx1150 optimizations

The Qwen and Qwen4 main-engine builds enable upstream's integrated-GPU matrix-core prompt set by default on Linux gfx1150. This StrataCI change is not an upstream Linux default. It can change numerical results and has **not been tested on an 890M under Linux**; set `STRATA_IGPU_PROMPT_SET=0` or `STRATA_IGPU_DEFAULTS=0` to disable it. Upstream's guards still exclude mixed/discrete GPU paths and respect individual switch overrides. The separate NemoChonk, Glimmer, and DeepSeek runners do not use this prompt set.

The same two builds enable upstream's `STRATA_HIP_LTO_PARTITIONS=auto` for HIP compilation. Choose `0` in the workflow's **HIP LTO** input to disable it, including if parallel LTO exceeds the runner's resources. Upstream measured faster compilation on a different GPU; neither build-time nor inference effects have been measured for these packages.

For the upstream VGPR-spill gate, these builds compare against separate gfx1150 baselines recorded from the v0.2.47 Qwen and Qwen4 builds with the pinned ROCm compiler. Upstream otherwise compares gfx1150 against a gfx1151 baseline. The gate remains enabled and rejects new or larger spills; v0.2.49 has not yet been measured against these baselines. Review any violations rather than disabling the gate, and update the baselines only after inspecting a build with the pinned compiler. The recorded spills are not proof of acceptable 890M performance.

The gfx1150 hipBLASLt 1.5.0 table is packaged and normally selected automatically. `STRATA_HIPBLASLT_TABLE=off` disables automatic selection, but an explicit `STRATA_HIPBLASLT_TUNING` takes precedence. Version numbers alone do not prove that solution IDs match the bundled library build. The current table has no Qwen4-specific shapes.

### Calibrating Qwen4 on an 890M

No new calibrated table or 890M performance claim is supplied here. The following procedure needs verification on the target hardware:

1. Use the same gfx1150 TheRock `10.2.0a20260930` SDK and checksum pinned in [install-rocm-linux.sh](.github/workflows/scripts/install-rocm-linux.sh); a different hipBLASLt 1.5.0 build can assign different solution IDs. Build upstream's `tune_hipblaslt` with this SDK, following its [tuning instructions](https://github.com/Niko1221/Strata/blob/v0.2.49/docs/AMD_HIP.md#tuning-table).
2. Run representative Qwen4 prompts and context lengths with `STRATA_HIPBLASLT_VERBOSE=1`; collect the logged fallback shapes and token buckets. Calibrate those cases on the 890M with `--case` and `--tuning-out`. Do not copy solution IDs from a different GPU or library build.
3. Test the candidate with `STRATA_HIPBLASLT_TUNING=<candidate>`; inspect the table-selection and fallback logs. Compare multiple interleaved runs against the existing table and against `STRATA_HIPBLASLT_TABLE=off` (unset the explicit tuning path for the latter), holding the prompt set and other settings constant. Check output quality as well as prefill and decode speed; tuning can change results.
4. Preserve coverage for existing shapes before considering a replacement. Upstream's `stage_tuning.py --expect-qwen4` can check for at least one Qwen4 row, but it does not prove complete coverage or validate solution IDs. Do not replace the packaged table until the candidate and its exact SDK provenance have been reviewed.

## Add a target

Edit `jobs.build.strategy.matrix.include` in [the workflow](.github/workflows/build-strata-engines.yml). Uncomment an existing entry to enable it, or copy a target with the same OS and backend and update its fields:

| Field | Purpose |
| --- | --- |
| `id` | Unique job and artifact name. |
| `os` | Runner label: `ubuntu-24.04`, `ubuntu-24.04-arm`, `windows-2022`, or `macos-26`. |
| `family` | `qwen` (default), `q4-lite`, `nemochonk`, `glimmer`, `dsv41`, `inkling`, or `hy4`. |
| `backend` | `cuda`, `hip`, `sycl` (Linux only), or `metal` (macOS only). |
| `variant` | Toolchain/package variant; use `""` for SYCL and Metal. |
| `platform` | `linux-x86_64`, `linux-aarch64`, `windows-x86_64`, or `macos-arm64`. |
| `archs` | Optional Linux HIP architecture override; separate multiple architectures with semicolons. |

For example:

```yaml
- id: linux-cuda13
  os: ubuntu-24.04
  backend: cuda
  variant: cuda13
  platform: linux-x86_64
```

Not every family supports every combination. Inkling supports the existing CUDA, HIP, Metal, and SYCL targets; Hy4 supports Linux x86_64 HIP and SYCL; Qwen4, NemoChonk, Glimmer, and DeepSeek V4.1 support Linux x86_64 HIP gfx1150 in this workflow. Qwen4 requires a separate `q4_lite` geometry build of `strata`, packaged as the `strata-q4-lite` component alongside the Flash-Next engine. It does not contain the old standalone `strata-q4-lite` executable. Qwen4 users must install the Qwen4 component and Control 0.1.84 or newer. Unsupported combinations fail explicitly.

Adding a row does not by itself support a new compiler, GPU, or package layout:

- **Linux HIP:** add the variant, SDK family, checksum, and tuning requirements to [install-rocm-linux.sh](.github/workflows/scripts/install-rocm-linux.sh). Keep engine and GPU reader architectures aligned, and preserve the package layout and checks in [build-linux-engine.sh](.github/workflows/scripts/build-linux-engine.sh) and [archive-linux-engine.sh](.github/workflows/scripts/archive-linux-engine.sh).
- **Windows HIP:** update the variant and architecture list in both [install-windows-hip.ps1](.github/workflows/scripts/install-windows-hip.ps1) and [archive-windows-engine.ps1](.github/workflows/scripts/archive-windows-engine.ps1).
- **CUDA:** supported variants are `cuda12` and `cuda13`. For another toolkit, update the workflow and the relevant upstream Linux recipe or [build-windows-cuda.ps1](.github/workflows/scripts/build-windows-cuda.ps1); keep engine, reader, package metadata, and driver requirements consistent.
- **Metal / SYCL:** use the existing platform entries; check upstream and package support before changing the OS or CPU architecture.

Before publishing, check for unique job and asset names, run `python -m unittest discover -s .github/workflows/scripts -p 'test_*.py'`, and run the enabled matrix end-to-end. All enabled jobs must succeed before release publishing. Builds do not replace testing on the target hardware; the custom packages are not part of upstream's signed feed.
