#!/bin/bash
cd /c/Users/NSDAA/CRYPTO
PY=.venv/Scripts/python.exe
echo "== run A: PYTHONUTF8 unset, RUN_REQUIRE_CREDMAN=1 start $(date)" > .cache/reporter/suite-unset.log
env -u PYTHONUTF8 RUN_REQUIRE_CREDMAN=1 $PY -m pytest -p no:cacheprovider -q -rs >> .cache/reporter/suite-unset.log 2>&1
echo "exit=$? end $(date)" >> .cache/reporter/suite-unset.log
echo "== run B: PYTHONUTF8=1, RUN_REQUIRE_CREDMAN=1 start $(date)" > .cache/reporter/suite-utf8.log
env PYTHONUTF8=1 RUN_REQUIRE_CREDMAN=1 $PY -m pytest -p no:cacheprovider -q -rs >> .cache/reporter/suite-utf8.log 2>&1
echo "exit=$? end $(date)" >> .cache/reporter/suite-utf8.log
echo DONE > .cache/reporter/suites.done
