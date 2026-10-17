#!/bin/bash
cd /c/Users/NSDAA/CRYPTO
export PYTHONPATH="C:/Users/NSDAA/CRYPTO/.cache/verify"
export PYTEST_PLUGINS=netguard
env -u PYTHONUTF8 .venv/Scripts/python.exe -m pytest -p no:cacheprovider -q > .cache/verify/final-unset.log 2>&1
echo "exit $?" >> .cache/verify/final-unset.log
cat .cache/verify/netguard-*.log > .cache/verify/netguard-unset-merged.txt 2>/dev/null
rm -f .cache/verify/netguard-*.log
PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest -p no:cacheprovider -q > .cache/verify/final-utf8.log 2>&1
echo "exit $?" >> .cache/verify/final-utf8.log
cat .cache/verify/netguard-*.log > .cache/verify/netguard-utf8-merged.txt 2>/dev/null
rm -f .cache/verify/netguard-*.log
