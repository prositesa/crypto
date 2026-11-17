#!/bin/bash
# User decision CHECKS-ALL-PHASES-BEFORE-RESET-20261117: native router legs (leg B, trader-test .3, the lane's own
# runner) of lanes not run yet or changed since their last run; one job at a time; measurement only.
# usage: router_queue2.sh lane:worktree ...
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
T=_wf/claude-85437152/lanes-20261112
OUT=.cache/claude-85437152/lanes-20261112
LOG=$OUT/router-queue2.log
PY=C:/Python314/python.exe
for spec in "$@"; do
  lane=${spec%%:*}; W=${spec#*:}
  head=$(git -C "$W" rev-parse HEAD)
  aff="$OUT/linux-runs/affected-$lane.txt"
  if [ ! -s "$aff" ]; then echo "$(date -u +%H:%M) $lane: no affected list, skipped" >> $LOG; continue; fi
  label="ROUTER-lane-$lane-B"
  echo "$(date -u +%H:%M) start $lane $head" >> $LOG
  $PY -I _wf/claude-85437152/run_with_receipt.py "C:/Users/NSDAA/CRYPTO/$W" "$label" --diagnostic router-pytest --leg B --label "$label" -- $(cat "$aff") > "$OUT/linux-runs/router-run-$lane.txt" 2>&1
  [ -d "$W/.cache/linux-gate/$label" ] && cp -r "$W/.cache/linux-gate/$label" "$OUT/linux-runs/"
  line=$($PY -I $T/router_report.py "$lane" "$head" "C:/Users/NSDAA/CRYPTO/$W" 2>>$LOG)
  echo "$(date -u +%H:%M) $line" >> $LOG
  if grep -qiE "stopped|not running|unreachable|Connection refused" "$OUT/linux-runs/router-run-$lane.txt" && [ ! -d "$W/.cache/linux-gate/$label/run-0001" ]; then
    echo "$(date -u +%H:%M) router unreachable; queue stops" >> $LOG; break
  fi
done
echo "$(date -u +%H:%M) queue2 done" >> $LOG
