#!/usr/bin/env bash
# Throwaway: the optional ui-shell lock (PySide6, 687 MB) in its own clean venv, PyPI wheels only.
cd C:/Users/NSDAA/CRYPTO || exit 2
OUT=.cache/reporter/groups
mkdir -p "$OUT"
venv=.cache/reporter/grp-ui-shell
rm -rf "$venv"
C:/Python314/python.exe -m venv "$venv" || exit 3
py="$venv/Scripts/python.exe"
"$py" -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r deps/locks/ui-shell.lock > "$OUT/ui-shell-install.log" 2>&1
echo "ui-shell install_exit=$?"
"$py" -m pip check --disable-pip-version-check > "$OUT/ui-shell-pipcheck.log" 2>&1
echo "ui-shell pip_check_exit=$?"
"$py" -m pip list --format=freeze --disable-pip-version-check | wc -l
"$py" -I .cache/reporter/uishell_import.py > "$OUT/ui-shell-imports.json" 2>&1
echo "ui-shell import_exit=$?"
echo "UISHELL DONE"
