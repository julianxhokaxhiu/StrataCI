#!/usr/bin/env bash
set -euo pipefail

root="$PWD"
work=$(mktemp -d "${RUNNER_TEMP:?RUNNER_TEMP is required}/strata-control.XXXXXX")
trap 'rm -rf "$work"' EXIT
python3 .github/workflows/scripts/patch_qwen4_control.py strata/terminal/strata_control/qwen4_fit.py
cd strata
version=$(sed -n 's/^[[:space:]]*project([^)]*VERSION[[:space:]]*\([0-9][0-9.]*\).*/\1/p' engine/CMakeLists.txt | head -1)
[[ "$version" =~ ^[0-9]+(\.[0-9]+)+$ ]] || { echo "Invalid Control version: $version" >&2; exit 1; }
python3 tools/packaging/package_terminal.py --out "$work/terminal" --target linux-x86_64 --commit "${COMMIT:?COMMIT is required}"
terminal="$work/terminal/strata-terminal-$version-linux-x86_64.tar.gz"
python3 tools/packaging/smoke_terminal.py "$terminal"
mkdir -p "$work/unpacked" "$root/dist"
tar -xzf "$terminal" -C "$work/unpacked"
bundle="$work/unpacked/strata-terminal-$version-linux-x86_64"
[[ "$(cat "$bundle/VERSION")" == "$version" && "$(cat "$bundle/COMMIT")" == "$COMMIT" ]] || {
  echo "Control bundle version or commit mismatch" >&2; exit 1;
}
check_control() (
  cd "$1"
  ./bin/strata --version
  ./python/bin/python3 -B -c '
from strata_control import qwen4_fit as q
from strata_control import qwen4_family as f
assert q.engine_pick("hip", "gfx1150:sramecc-:xnack-")["supported"]
assert q.engine_pick("hip", "gfx1150")["level"] == "compiled"
assert q.engine_pick("hip", "gfx1150")["unified"]
assert f.main_route_default("Compact", "hip", archs=["gfx1150"])
assert not f.has_q4lite("hip")
assert f.PACKAGE_PROGRAMS["hip"] == (f.GGUF_PROGRAM,)
assert f.program_for("Compact", "hip", env={"STRATA_QWEN4_ON_MAIN": "0"}, parallel=2) == f.GGUF_PROGRAM
assert not q.engine_pick("hip", "gfx1103")["supported"]
assert not q.engine_pick("hip", "gfx1152")["supported"]
assert q.engine_pick("hip", "gfx1151")["level"] == "tested"
'
)
check_control "$bundle"
printf 'Custom StrataCI Control: enables experimental Qwen4 gfx1150 main-engine-only routing; upstream source commit %s\n' "$COMMIT" > "$bundle/STRATACI.txt"
python3 tools/packaging/feed_tool.py pack-control "$bundle" --version "$version" \
  --platform linux-x86_64 --format tar.gz --out "$root/dist" --url-prefix ""
control="$root/dist/strata-control-$version-linux-x86_64.tar.gz"
test -s "$control"
mkdir "$work/control"
tar -xzf "$control" -C "$work/control"
check_control "$work/control"
