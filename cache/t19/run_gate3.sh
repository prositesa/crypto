#!/bin/bash
cd C:/Users/NSDAA/CRYPTO
unset PYTHONUTF8
.venv/Scripts/python.exe -m pytest -q > .cache/t19/gate3_unset.log 2>&1
echo "exit $?" >> .cache/t19/gate3_unset.log
PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -q > .cache/t19/gate3_utf8.log 2>&1
echo "exit $?" >> .cache/t19/gate3_utf8.log
echo done > .cache/t19/gate3_done.flag
