#!/usr/bin/env bash
set -euo pipefail

family=${FAMILY:-qwen}
if [[ "$family" == q4-lite ]]; then
  if [[ "${BACKEND:?BACKEND is required}" != hip || "${PLATFORM:?PLATFORM is required}" != linux-x86_64 ||
        "${VARIANT:-}" != gfx1150 || "${ARCHS:-}" != gfx1150 ]]; then
    echo "Qwen4 helper supports only Linux x86_64 HIP gfx1150" >&2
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
    python3 -c '
from pathlib import Path
path = Path("tools/packaging/lib_notices.py")
text = path.read_text(encoding="utf-8")
needle = "\"libllvm*\", \"libclang-cpp*\""
if "\"libomp*\"" not in text:
    if needle not in text:
        raise SystemExit("Unexpected upstream lib_notices.py: LLVM library rule not found")
    text = text.replace(needle, needle + ", \"libomp*\"", 1)
    path.write_text(text, encoding="utf-8")
'
    if [[ -n "${STRATA_REQUIRED_TUNING_ARCHS?ROCm toolchain setup must run before the HIP build}" ]]; then
      mkdir -p "$RUNNER_TEMP/strata-tuning-check"
      python3 tools/packaging/stage_tuning.py \
        --stage "$RUNNER_TEMP/strata-tuning-check" \
        --archs "$STRATA_REQUIRED_TUNING_ARCHS" --rocm "${HP:?HP is required}" \
        --expect "$STRATA_REQUIRED_TUNING_ARCHS"
    fi
    jobs=${JOBS:-$(nproc)}
    shape=""
    package_version=${STRATA_QWEN_PACKAGE_VERSION:-0.1.83}
    shape_args=()
    if [[ "$family" == q4-lite ]]; then
      shape=q4_lite
      package_version=$(sed -n 's/^[[:space:]]*project([^)]*VERSION[[:space:]]*\([0-9][0-9.]*\).*/\1/p' engine/CMakeLists.txt | head -1)
      [[ "$package_version" =~ ^[0-9]+(\.[0-9]+)+$ ]] || {
        echo "Invalid Qwen4 source version: $package_version" >&2; exit 1;
      }
      recipe=tools/packaging/build_hip_linux.sh
      standalone='if [ -z "${VISION_ONLY:-}" ] && [ "${SHAPE:-}" = q4_lite ] && [ -f engine/src/q4lite/CMakeLists.txt ]; then'
      [[ $(grep -Fxc "$standalone" "$recipe") == 1 ]] || {
        echo "Unexpected upstream HIP recipe: standalone Qwen4 build rule not found" >&2; exit 1;
      }
      sed -i 's|^if \[ -z "${VISION_ONLY:-}" \] && \[ "${SHAPE:-}" = q4_lite \] && \[ -f engine/src/q4lite/CMakeLists.txt \]; then$|if false; then|' "$recipe"
      if grep -Fqx "$standalone" "$recipe"; then
        echo "Failed to disable upstream standalone Qwen4 build" >&2; exit 1
      fi
      shape_args=(--shape "$shape")
    fi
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
    stage="$PWD/work-$VARIANT/stage"
    if [[ "$family" == q4-lite ]]; then
      [[ -x "$stage/strata" ]] || { echo "Missing Qwen4 executable: $stage/strata" >&2; exit 1; }
      [[ ! -e "$stage/strata-q4-lite" ]] || { echo "Unexpected standalone Qwen4 executable" >&2; exit 1; }
      geometry=$("$stage/strata" --geometry)
      [[ "$geometry" == q4_lite ]] || { echo "Unexpected Qwen4 geometry: $geometry" >&2; exit 1; }
    fi
    pkgver=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' "$stage/BUILD.json")
    [[ "$pkgver" =~ ^[0-9]+(\.[0-9]+)+$ ]] || { echo "Invalid engine package version in $stage/BUILD.json: $pkgver" >&2; exit 1; }
    python3 "$scripts/prepare_linux_hip_package.py" --stage "$stage" --sdk "$HP"
    arch_list=$(python3 -c 'import json, sys; print("\n".join(json.load(open(sys.argv[1]))["archs"]))' "$stage/BUILD.json")
    arch_args=()
    while IFS= read -r arch; do
      arch_args+=(--arch "$arch")
    done <<< "$arch_list"
    notes="AMD $VARIANT build: engine, CPU picture reader, GPU picture reader"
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
