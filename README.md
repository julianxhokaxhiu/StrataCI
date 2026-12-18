# StrataCI

StrataCI builds engine packages from [Strata](https://github.com/Niko1221/Strata) and publishes them to a GitHub Release. Run **Build Strata engines** from the Actions tab; `STRATA_TAG` selects the upstream checkout and release tag.

## Add a target

Edit `jobs.build.strategy.matrix.include` in [the workflow](.github/workflows/build-strata-engines.yml). Uncomment an existing entry to enable it, or copy a target with the same OS and backend and update its fields:

| Field | Purpose |
| --- | --- |
| `id` | Unique job and artifact name. |
| `os` | Runner label: `ubuntu-24.04`, `ubuntu-24.04-arm`, `windows-2022`, or `macos-26`. |
| `family` | `qwen` (default), `q4-lite`, `inkling`, or `hy4`. |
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

Not every family supports every combination. Inkling supports the existing CUDA, HIP, Metal, and SYCL targets; Hy4 supports Linux x86_64 HIP and SYCL; Qwen4 supports Linux x86_64 HIP gfx1150. Qwen4 requires a separate `q4_lite` geometry build of `strata`, packaged as the `strata-q4-lite` component alongside the Flash-Next engine. It does not contain the old standalone `strata-q4-lite` executable. Qwen4 users must install the Qwen4 component and Control 0.1.84 or newer. Unsupported combinations fail explicitly.

Adding a row does not by itself support a new compiler, GPU, or package layout:

- **Linux HIP:** add the variant, SDK family, checksum, and tuning requirements to [install-rocm-linux.sh](.github/workflows/scripts/install-rocm-linux.sh). Keep engine and GPU reader architectures aligned, and preserve the package layout and checks in [build-linux-engine.sh](.github/workflows/scripts/build-linux-engine.sh) and [archive-linux-engine.sh](.github/workflows/scripts/archive-linux-engine.sh).
- **Windows HIP:** update the variant and architecture list in both [install-windows-hip.ps1](.github/workflows/scripts/install-windows-hip.ps1) and [archive-windows-engine.ps1](.github/workflows/scripts/archive-windows-engine.ps1).
- **CUDA:** supported variants are `cuda12` and `cuda13`. For another toolkit, update the workflow and the relevant upstream Linux recipe or [build-windows-cuda.ps1](.github/workflows/scripts/build-windows-cuda.ps1); keep engine, reader, package metadata, and driver requirements consistent.
- **Metal / SYCL:** use the existing platform entries; check upstream and package support before changing the OS or CPU architecture.

Before publishing, check for unique job and asset names, run `python -m unittest discover -s .github/workflows/scripts -p 'test_*.py'`, and run the enabled matrix end-to-end. All enabled jobs must succeed before release publishing. Builds do not replace testing on the target hardware; the custom packages are not part of upstream's signed feed.
