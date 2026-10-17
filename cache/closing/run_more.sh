#!/usr/bin/env bash
# Throwaway (git-ignored .cache): the variants of the suite and the mutation replay that section 14.3 listed as not repeated.
cd C:/Users/NSDAA/CRYPTO || exit 2
PY=C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe
OUT=.cache/closing
unset PYTHONUTF8
echo "start $(date -u +%FT%TZ)"
HYPOTHESIS_PROFILE=gate $PY -m pytest -p no:cacheprovider -q > $OUT/pytest-gate.log 2>&1; echo "pytest HYPOTHESIS_PROFILE=gate exit=$?  $(tail -1 $OUT/pytest-gate.log)"
$PY -X dev -m pytest -p no:cacheprovider -q > $OUT/pytest-xdev.log 2>&1; echo "pytest -X dev exit=$?  $(tail -1 $OUT/pytest-xdev.log)"
$PY -X warn_default_encoding -m pytest -p no:cacheprovider -q -W default::EncodingWarning -o filterwarnings= > $OUT/pytest-encodingwarning.log 2>&1; echo "pytest -X warn_default_encoding exit=$?  $(tail -1 $OUT/pytest-encodingwarning.log)  EncodingWarning lines: $(grep -c EncodingWarning $OUT/pytest-encodingwarning.log)"
$PY -m pytest -p no:cacheprovider -q --cov --cov-report=term-missing:skip-covered > $OUT/pytest-cov.log 2>&1; echo "pytest --cov exit=$?  $(tail -1 $OUT/pytest-cov.log)"
grep -E "^TOTAL|Required test coverage|coverage:" $OUT/pytest-cov.log | head -3
$PY .cache/reporter/mutate.py > $OUT/mutation-results.txt 2>&1; echo "mutation replay exit=$?  $(tail -1 $OUT/mutation-results.txt)"
echo "ALL MORE DONE $(date -u +%FT%TZ)"
