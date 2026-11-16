#!/bin/bash
# User decision ROUTER-WHILE-CODEX-STOPPED-20261116: native router legs of the GREEN lanes, one at a time, then return .3.
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
T=_wf/claude-85437152/lanes-20261112
OUT=.cache/claude-85437152/lanes-20261112
LOG=$OUT/router-queue.log
for lane in "$@"; do
  W=.claude/worktrees/c85-lane-$lane; [ "$lane" = p14 ] && W=.claude/worktrees/c85-fix2-p14
  head=$(git -C "$W" rev-parse HEAD)
  echo "$(date -u +%H:%M) start $lane $head" >> $LOG
  C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py "C:/Users/NSDAA/CRYPTO/$W" "ROUTER-lane-$lane-B" --diagnostic router-pytest --leg B --label "ROUTER-lane-$lane-B" -- $(cat "$OUT/linux-runs/router-args-$lane.txt") > "$OUT/linux-runs/router-run-$lane.txt" 2>&1
  [ -d "$W/.cache/linux-gate/ROUTER-lane-$lane-B" ] && cp -r "$W/.cache/linux-gate/ROUTER-lane-$lane-B" "$OUT/linux-runs/"
  line=$(C:/Python314/python.exe -I $T/router_report.py "$lane" "$head" "C:/Users/NSDAA/CRYPTO/$W" 2>>$LOG)
  echo "$(date -u +%H:%M) $line" >> $LOG
  LANE_LINE="$line" bash "$TEMP/c85/ho_push.sh" $T/ho_lane_line.py "docs(handoff): router leg of lane $lane (measurement only)" >> $LOG 2>&1
  timeout 600 bash $T/push_record_once.sh >> $LOG 2>&1
  if grep -qiE "stopped|not running|unreachable|Connection refused|timed out" "$OUT/linux-runs/router-run-$lane.txt" && [ ! -d "$W/.cache/linux-gate/ROUTER-lane-$lane-B/run-0001" ]; then
    echo "$(date -u +%H:%M) router unreachable; queue stops" >> $LOG; break
  fi
done
LANE_LINE="ROUTER RETURNED: Claude's router queue ended; trader-test .3 is returned to Root (user instruction). Every leg above names its run directory removal and lock state in ROUTER_LEGS.md" bash "$TEMP/c85/ho_push.sh" $T/ho_lane_line.py "docs(handoff): Claude returns trader-test .3 to Root" >> $LOG 2>&1
timeout 600 bash $T/push_record_once.sh >> $LOG 2>&1
echo "$(date -u +%H:%M) queue done" >> $LOG
