#!/usr/bin/env bash
# Throwaway: one clean venv per lock (PyPI wheels only, hash-pinned), pip check, import check. D2 re-lock.
cd C:/Users/NSDAA/CRYPTO || exit 2
W=.cache/lockwork/vp08-d2
OUT=docs/evidence/step-1b/vp08-d2
mkdir -p "$OUT"
status=0
run_one() {
  name="$1"; lock="$2"
  venv="$W/venv-$name"
  rm -rf "$venv"
  C:/Python314/python.exe -m venv "$venv" || { echo "$name: venv FAILED"; status=1; return; }
  py="$venv/Scripts/python.exe"
  "$py" -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r "$lock" > "$W/$name-install.log" 2>&1
  inst=$?
  "$py" -m pip check --disable-pip-version-check > "$W/$name-pipcheck.log" 2>&1
  chk=$?
  n=$("$py" -m pip list --format=freeze --disable-pip-version-check | wc -l)
  wheels=$(grep -c "Downloading .*\.whl" "$W/$name-install.log")
  other=$(grep -ci "\.tar\.gz\|\.zip" "$W/$name-install.log")
  echo "$name: lock=$lock install_exit=$inst pip_check_exit=$chk packages_incl_pip=$n whl_downloads=$wheels non_wheel_mentions=$other"
  case "$name" in
    runtime) "$py" -I scripts/vp08_import_check.py > "$OUT/$name.json" 2>&1 ;;
    ui-shell) "$py" -I "$W/uishell_import.py" > "$OUT/$name.json" 2>&1 ;;
    *) "$py" -I "$W/group_check.py" "$name" > "$OUT/$name.json" 2>&1 ;;
  esac
  echo "$name: import check exit=$?"
  [ "$inst" -ne 0 ] && status=1
  [ "$chk" -ne 0 ] && status=1
}
run_one runtime requirements.lock
for g in shim harness ctl lab dash core; do
  run_one "$g" "deps/locks/$g.lock"
done
run_one ui-shell deps/locks/ui-shell.lock
echo "ALL DONE status=$status"
