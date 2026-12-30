#!/usr/bin/env bash
set -euo pipefail

family=${FAMILY:-qwen}
if [[ "$family" == q4-lite ]]; then
  if [[ "${BACKEND:?BACKEND is required}" != hip || "${PLATFORM:?PLATFORM is required}" != linux-x86_64 ||
        "${VARIANT:-}" != gfx1150 || "${ARCHS:-}" != gfx1150 ]]; then
    echo "Qwen4 supports only Linux x86_64 HIP gfx1150" >&2
    exit 1
  fi
elif [[ "$family" != qwen ]]; then
  if [[ "${BACKEND:?BACKEND is required}" == sycl ]]; then
    set +u
    source /opt/intel/oneapi/setvars.sh
    set -u
  fi
  python3 .github/workflows/scripts/build_shape_engine.py
  exit 0
fi

case "${BACKEND:?BACKEND is required}" in
  cuda)
    cd strata
    if [[ "${PLATFORM:?PLATFORM is required}" == linux-aarch64 ]]; then
      COMMIT="${COMMIT:?COMMIT is required}" bash tools/packaging/build_cuda_linux_aarch64.sh
    else
      VARIANT="${VARIANT:?VARIANT is required}" bash tools/packaging/build_cuda_linux.sh
    fi
    ;;
  hip)
    scripts="$PWD/.github/workflows/scripts"
    cd strata
    custom_gfx1150=0
    if [[ "${VARIANT:-}" == gfx1150 && "${ARCHS:-}" == gfx1150 ]]; then
      custom_gfx1150=1
      lto=${HIP_LTO_PARTITIONS:-auto}
      if [[ ! "$lto" =~ ^(auto|0|[1-9][0-9]*)$ ]]; then
        echo "Invalid HIP_LTO_PARTITIONS: $lto" >&2
        exit 1
      fi
      if [[ " ${STRATA_CMAKE_EXTRA:-} " == *" -DSTRATA_HIP_LTO_PARTITIONS"* ]]; then
        echo "Set HIP_LTO_PARTITIONS instead of STRATA_CMAKE_EXTRA for HIP LTO" >&2
        exit 1
      fi
      python3 "$scripts/patch_gfx1150_prompt.py" engine/src/core/arch_defaults.cpp
      python3 "$scripts/install_gfx1150_spill_baseline.py" tools/hip_spill_baseline.json \
        "${HP:?HP is required}/llvm/bin/clang++" "$family" "${COMMIT:?COMMIT is required}"
      export STRATA_CMAKE_EXTRA="${STRATA_CMAKE_EXTRA:+$STRATA_CMAKE_EXTRA }-DSTRATA_HIP_LTO_PARTITIONS=$lto"
    fi
    if [[ -n "${STRATA_REQUIRED_TUNING_ARCHS?ROCm toolchain setup must run before the HIP build}" ]]; then
      mkdir -p "$RUNNER_TEMP/strata-tuning-check"
      python3 tools/packaging/stage_tuning.py \
        --stage "$RUNNER_TEMP/strata-tuning-check" \
        --archs "$STRATA_REQUIRED_TUNING_ARCHS" --rocm "${HP:?HP is required}" \
        --expect "$STRATA_REQUIRED_TUNING_ARCHS"
    fi
    jobs=${JOBS:-$(nproc)}
    package_version=$(sed -n 's/^[[:space:]]*project([^)]*VERSION[[:space:]]*\([0-9][0-9.]*\).*/\1/p' engine/CMakeLists.txt | head -1)
    [[ "$package_version" =~ ^[0-9]+(\.[0-9]+)+$ ]] || {
      echo "Invalid engine source version: $package_version" >&2; exit 1;
    }
    shape=""
    shape_args=()
    if [[ "$family" == q4-lite ]]; then
      shape=q4_lite
      shape_args=(--shape "$shape" --min-runtime 0.1.84)
    fi
    report_hip_failure() {
      local rc=$? file
      if (( rc != 0 )); then
        echo "HIP build failed (exit $rc); upstream diagnostics:" >&2
        for file in build.status cfg.log build.log spills.log cfg-vision.log build-vision.log cfg-vision-hip.log build-vision-hip.log collect.log; do
          if [[ -f "work-$VARIANT/$file" ]]; then
            echo "=== $file (last 80 lines) ===" >&2
            tail -n 80 "work-$VARIANT/$file" >&2
          fi
        done
      fi
    }
    trap report_hip_failure EXIT
    if [[ -n "${ARCHS:-}" ]]; then
      VARIANT="${VARIANT:?VARIANT is required}" \
        ARCHS="$ARCHS" \
        JOBS="$jobs" \
        PKGVER="$package_version" \
        SHAPE="$shape" \
        COMMIT="${COMMIT:?COMMIT is required}" \
        NO_PACKAGE=1 \
        bash tools/packaging/build_hip_linux.sh
    else
      VARIANT="${VARIANT:?VARIANT is required}" \
        JOBS="$jobs" \
        PKGVER="$package_version" \
        SHAPE="$shape" \
        COMMIT="${COMMIT:?COMMIT is required}" \
        NO_PACKAGE=1 \
        bash tools/packaging/build_hip_linux.sh
    fi
    trap - EXIT
    stage="$PWD/work-$VARIANT/stage"
    if [[ "$family" == q4-lite ]]; then
      [[ -x "$stage/strata" ]] || { echo "Missing Qwen4 executable: $stage/strata" >&2; exit 1; }
      [[ ! -e "$stage/strata-q4-lite" ]] || { echo "Unexpected standalone Qwen4 executable" >&2; exit 1; }
      geometry=$("$stage/strata" --geometry)
      [[ "$geometry" == q4_lite ]] || { echo "Unexpected Qwen4 geometry: $geometry" >&2; exit 1; }
    fi
    pkgver=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' "$stage/BUILD.json")
    [[ "$pkgver" =~ ^[0-9]+(\.[0-9]+)+$ ]] || { echo "Invalid engine package version in $stage/BUILD.json: $pkgver" >&2; exit 1; }
    python3 "$scripts/prepare_linux_hip_package.py" --stage "$stage" --sdk "$HP" --family "$family"
    arch_list=$(python3 -c 'import json, sys; print("\n".join(json.load(open(sys.argv[1]))["archs"]))' "$stage/BUILD.json")
    arch_args=()
    while IFS= read -r arch; do
      arch_args+=(--arch "$arch")
    done <<< "$arch_list"
    notes="AMD $VARIANT build: engine, CPU picture reader, GPU picture reader"
    if [[ "$custom_gfx1150" == 1 ]]; then
      notes+="; StrataCI Linux gfx1150 integrated GPU prompt defaults enabled (unvalidated; STRATA_IGPU_PROMPT_SET=0 disables); HIP LTO partitions=$lto"
    fi
    if [[ "$VARIANT" == rx6000 ]]; then
      notes+=" (built, not tested on a real RX 6000 card)"
    fi
    python3 tools/packaging/package_engine.py --src "$stage" --backend hip --version "$pkgver" \
      --out "$PWD/work-$VARIANT/components/engine" "${arch_args[@]}" \
      --variant "$VARIANT" --build-id "$COMMIT+rocm" --tree "${shape_args[@]}" --notes "$notes"
    ;;
  sycl)
    cd strata
    ONEAPI=/opt/intel/oneapi \
      COMMIT="${COMMIT:?COMMIT is required}" \
      bash tools/packaging/build_sycl_linux.sh
    ;;
  *)
    echo "Unsupported Linux engine backend: $BACKEND" >&2
    exit 1
    ;;
esac
