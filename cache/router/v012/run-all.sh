#!/bin/bash
# Runs every 0.1.2 test script in turn (never in parallel: timings are measured).
cd "$(dirname "$0")" || exit 2
for s in run-tests.sh regress.sh strict.sh; do
    echo "=== $s $(date -u +%H:%M:%S)"
    bash "$s" > "logs/console-${s%.sh}.txt" 2>&1
    tail -1 "logs/console-${s%.sh}.txt"
done
echo "=== pid1-probe.sh $(date -u +%H:%M:%S)"
EP012=trader-vps:0.1.2 bash pid1-probe.sh > logs/console-pid1-probe.txt 2>&1
echo "=== done $(date -u +%H:%M:%S)"
