#!/usr/bin/env bash
# Throwaway: one clean venv per lock (PyPI wheels only, hash-pinned), pip check, import check.
cd C:/Users/NSDAA/CRYPTO || exit 2
OUT=.cache/reporter/groups
mkdir -p "$OUT"
status=0
run_one() {
  name="$1"; lock="$2"
  venv=".cache/reporter/grp-$name"
  rm -rf "$venv"
  C:/Python314/python.exe -m venv "$venv" || { echo "$name: venv FAILED"; status=1; return; }
  py="$venv/Scripts/python.exe"
  "$py" -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r "$lock" > "$OUT/$name-install.log" 2>&1
  inst=$?
  "$py" -m pip check --disable-pip-version-check > "$OUT/$name-pipcheck.log" 2>&1
  chk=$?
  n=$("$py" -m pip list --format=freeze --disable-pip-version-check | wc -l)
  echo "$name: lock=$lock install_exit=$inst pip_check_exit=$chk installed_incl_pip=$n"
  if [ "$name" = "runtime" ]; then
    "$py" -I scripts/vp08_import_check.py > "$OUT/$name-imports.json" 2>&1
    echo "$name: vp08 import exit=$?"
  else
    "$py" -I .cache/reporter/group_check.py "$name" > "$OUT/$name-imports.json" 2>&1
    echo "$name: group import check exit=$?"
  fi
  [ "$inst" -ne 0 ] && status=1
  [ "$chk" -ne 0 ] && status=1
}
run_one runtime requirements.lock
for g in shim harness ctl lab dash core; do
  run_one "$g" "deps/locks/$g.lock"
done
echo "ALL DONE status=$status"
