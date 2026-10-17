#!/bin/bash
cd /c/Users/NSDAA/CRYPTO
until [ -f .cache/reporter/suites.done ]; do sleep 5; done
export PYTHONPATH="C:/Users/NSDAA/CRYPTO/.cache/reporter-net"
export PYTEST_PLUGINS=netguard
echo "== run C: PYTHONUTF8 unset, RUN_REQUIRE_CREDMAN=1, netguard start $(date)" > .cache/reporter/suite-unset-net.log
env -u PYTHONUTF8 RUN_REQUIRE_CREDMAN=1 .venv/Scripts/python.exe -m pytest -p no:cacheprovider -q -rs >> .cache/reporter/suite-unset-net.log 2>&1
echo "exit=$? end $(date)" >> .cache/reporter/suite-unset-net.log
cat .cache/reporter-net/netguard-*.log > .cache/reporter/netguard-merged.txt 2>/dev/null
echo DONE > .cache/reporter/run_c.done
