#!/usr/bin/env bash
# Throwaway (git-ignored .cache): the fresh toolchain run of the Step 1b closing reporter.
cd C:/Users/NSDAA/CRYPTO || exit 2
PY=C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe
OUT=.cache/closing
unset PYTHONUTF8
echo "start $(date -u +%FT%TZ)"
$PY scripts/lock.py verify > $OUT/lock-verify.log 2>&1; echo "lock verify exit=$?  $(tail -1 $OUT/lock-verify.log)"
$PY -m ruff check src tests scripts tools --no-cache > $OUT/ruff-check.log 2>&1; echo "ruff check exit=$?  $(tail -1 $OUT/ruff-check.log)"
$PY -m ruff format --check src tests scripts tools --no-cache > $OUT/ruff-format.log 2>&1; echo "ruff format exit=$?  $(tail -1 $OUT/ruff-format.log)"
rm -rf .cache/mypy-closing-reporter .cache/import-linter-closing-reporter
$PY -m mypy --strict --cache-dir .cache/mypy-closing-reporter src tests scripts tools > $OUT/mypy.log 2>&1; echo "mypy exit=$?  $(tail -1 $OUT/mypy.log)"
.venv/Scripts/lint-imports.exe --cache-dir .cache/import-linter-closing-reporter > $OUT/lint-imports.log 2>&1; echo "lint-imports exit=$?  $(grep -E 'Contracts:' $OUT/lint-imports.log | tail -1)"
$PY -m pip check --disable-pip-version-check > $OUT/pip-check-venv.log 2>&1; echo "pip check exit=$?  $(tail -1 $OUT/pip-check-venv.log)"
$PY .cache/reporter/freeze_vs_lock.py $PY requirements-dev.lock > $OUT/freeze-vs-lock-venv.log 2>&1; echo "freeze_vs_lock: $(tail -1 $OUT/freeze-vs-lock-venv.log)"
echo "pytest utf8-unset start $(date -u +%FT%TZ)"
unset PYTHONUTF8
$PY -m pytest -p no:cacheprovider -q --junitxml=$OUT/junit-utf8-unset.xml > $OUT/pytest-utf8-unset.log 2>&1; echo "pytest PYTHONUTF8 unset exit=$?  $(tail -1 $OUT/pytest-utf8-unset.log)"
echo "pytest utf8=1 start $(date -u +%FT%TZ)"
PYTHONUTF8=1 $PY -m pytest -p no:cacheprovider -q --junitxml=$OUT/junit-utf8-1.xml > $OUT/pytest-utf8-1.log 2>&1; echo "pytest PYTHONUTF8=1 exit=$?  $(tail -1 $OUT/pytest-utf8-1.log)"
echo "end $(date -u +%FT%TZ)"
echo "TOOLCHAIN DONE"
