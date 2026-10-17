#!/usr/bin/env bash
# Throwaway (git-ignored .cache): clean venvs, one per lock, PyPI wheels only, hash-pinned, then pip check and imports.
cd C:/Users/NSDAA/CRYPTO || exit 2
OUT=.cache/closing/venvs
mkdir -p "$OUT"
unset PYTHONUTF8
status=0
echo "start $(date -u +%FT%TZ)"
run_one() {
  name="$1"; lock="$2"
  venv=".cache/closing/venv-$name"
  rm -rf "$venv"
  C:/Python314/python.exe -m venv "$venv" || { echo "$name: venv FAILED"; status=1; return; }
  py="$venv/Scripts/python.exe"
  t0=$(date +%s)
  "$py" -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r "$lock" > "$OUT/$name-install.log" 2>&1
  inst=$?
  t1=$(date +%s)
  "$py" -m pip check --disable-pip-version-check > "$OUT/$name-pipcheck.log" 2>&1
  chk=$?
  whl=$(grep -c -E "^\s*(Downloading|Using cached) .*\.whl" "$OUT/$name-install.log")
  nonwhl=$(grep -c -E "\.tar\.gz|\.zip" "$OUT/$name-install.log")
  echo "$name: lock=$lock install_exit=$inst ($((t1-t0)) s) pip_check_exit=$chk downloaded_whl_lines=$whl non_wheel_lines=$nonwhl"
  python_version=$("$py" -I -c "import sys;print(sys.version.split()[0])")
  echo "$name: python in venv $python_version"
  .venv/Scripts/python.exe .cache/reporter/freeze_vs_lock.py "$py" "$lock" 2>&1 | sed "s/^/$name: /"
  [ "$inst" -ne 0 ] && status=1
  [ "$chk" -ne 0 ] && status=1
}
# dev lock + project editable + the project's VP-08 dev import check
run_one dev requirements-dev.lock
py=.cache/closing/venv-dev/Scripts/python.exe
"$py" -m pip install --isolated --no-cache-dir --no-deps --no-build-isolation --disable-pip-version-check -e . > "$OUT/dev-project-install.log" 2>&1
echo "dev: project editable install exit=$?"
"$py" -m pip check --disable-pip-version-check > "$OUT/dev-pipcheck-after-project.log" 2>&1; echo "dev: pip check after project exit=$?"
"$py" -I scripts/vp08_import_check.py --dev > "$OUT/dev-imports.json" 2>&1; echo "dev: vp08_import_check --dev exit=$?"
# runtime lock + the project's VP-08 import check
run_one runtime requirements.lock
"$OUT/../venv-runtime/Scripts/python.exe" -I scripts/vp08_import_check.py > "$OUT/runtime-imports.json" 2>&1; echo "runtime: vp08_import_check exit=$?"
for g in shim harness ctl lab dash core; do
  run_one "$g" "deps/locks/$g.lock"
  ".cache/closing/venv-$g/Scripts/python.exe" -I .cache/reporter/group_check.py "$g" > "$OUT/$g-imports.json" 2>&1
  echo "$g: group import check exit=$?"
done
echo "ALL DONE status=$status  $(date -u +%FT%TZ)"
