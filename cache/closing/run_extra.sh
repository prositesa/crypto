#!/usr/bin/env bash
# Throwaway (git-ignored .cache): ui-shell clean venv, hash negative test, suite inside clean dev venv and private venv.
cd C:/Users/NSDAA/CRYPTO || exit 2
OUT=.cache/closing/venvs
PROJ=C:/Users/NSDAA/CRYPTO
unset PYTHONUTF8
echo "start $(date -u +%FT%TZ)"
# --- ui-shell
venv=.cache/closing/venv-ui-shell
rm -rf "$venv"
C:/Python314/python.exe -m venv "$venv" || exit 3
py="$PROJ/$venv/Scripts/python.exe"
t0=$(date +%s)
"$py" -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r deps/locks/ui-shell.lock > "$OUT/ui-shell-install.log" 2>&1
inst=$?
t1=$(date +%s)
"$py" -m pip check --disable-pip-version-check > "$OUT/ui-shell-pipcheck.log" 2>&1
chk=$?
echo "ui-shell: install_exit=$inst ($((t1-t0)) s) pip_check_exit=$chk wheel_lines=$(grep -c -E '^\s*(Downloading|Using cached) .*\.whl' $OUT/ui-shell-install.log) non_wheel_lines=$(grep -c -E '\.tar\.gz|\.zip' $OUT/ui-shell-install.log)"
.venv/Scripts/python.exe .cache/reporter/freeze_vs_lock.py "$py" deps/locks/ui-shell.lock 2>&1 | sed 's/^/ui-shell: /'
"$py" -I .cache/reporter/uishell_import.py > "$OUT/ui-shell-imports.json" 2>&1
echo "ui-shell: import check exit=$?"
echo "ui-shell: installed size MB: $(du -sm $venv | cut -f1)"
# --- hash negative test (real download, dry run, ignore installed)
.venv/Scripts/python.exe .cache/closing/make_tampered.py
cy="$PROJ/.cache/closing/venv-ctl/Scripts/python.exe"
"$cy" -m pip install --isolated --no-cache-dir --no-deps --ignore-installed --dry-run --disable-pip-version-check -r .cache/closing/tampered.lock > "$OUT/neg-tampered.log" 2>&1
echo "negative test tampered lock: exit=$?  $(grep -E 'DO NOT MATCH|HASH' $OUT/neg-tampered.log | head -1)"
"$cy" -m pip install --isolated --no-cache-dir --no-deps --ignore-installed --dry-run --disable-pip-version-check -r .cache/closing/genuine.lock > "$OUT/neg-genuine.log" 2>&1
echo "control genuine lock: exit=$?  $(grep -E 'Would install' $OUT/neg-genuine.log | head -1)"
# --- suite inside the clean dev venv
echo "pytest clean-dev start $(date -u +%FT%TZ)"
"$PROJ/.cache/closing/venv-dev/Scripts/python.exe" -m pytest -p no:cacheprovider -q > .cache/closing/pytest-clean-dev.log 2>&1
echo "pytest in clean dev venv exit=$?  $(tail -1 .cache/closing/pytest-clean-dev.log)"
# --- private runtime venv
.venv/Scripts/python.exe .cache/reporter/freeze_vs_lock.py "$PROJ/.cache/venv-private/Scripts/python.exe" requirements-dev.lock 2>&1 | sed 's/^/venv-private: /'
echo "pytest private start $(date -u +%FT%TZ)"
"$PROJ/.cache/venv-private/Scripts/python.exe" -m pytest -p no:cacheprovider -q > .cache/closing/pytest-private.log 2>&1
echo "pytest in private-runtime venv exit=$?  $(tail -1 .cache/closing/pytest-private.log)"
echo "ALL EXTRA DONE $(date -u +%FT%TZ)"
