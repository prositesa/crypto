#!/bin/bash
# User 2026-11-13: run the Linux legs of every phase 7-20 lane branch, one lane at a time (legs A and B together on
# Claude's two Docker slots), and document each result. No agent, no commit to a lane branch.
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
T=_wf/claude-85437152/lanes-20261112
OUT=.cache/claude-85437152/lanes-20261112
LOG=$OUT/linux-legs-queue.log
PY=C:/Python314/python.exe
wait_receipts() { while [ ! -f ".cache/integration/receipts/$1-A.json" ] || [ ! -f ".cache/integration/receipts/$1-B.json" ]; do sleep 60; done; sleep 20; }
for lane in "$@"; do
  num=${lane#p}; num=$(printf '%02d' $((10#$num)))
  W=.claude/worktrees/c85-lane-$lane
  echo "$(date -u +%H:%M) start $lane" >> $LOG
  [ "$lane" = p15 ] && wait_receipts PRE-lane-p15
  git fetch -q origin "refs/heads/claude/p$num-lane" 2>>$LOG
  head=$(git rev-parse "origin/claude/p$num-lane" 2>>$LOG) || { echo "$(date -u +%H:%M) $lane: no branch" >> $LOG; continue; }
  if [ ! -d "$W" ]; then git worktree add -q --detach "$W" "$head" 2>>$LOG || { echo "$lane: worktree failed" >> $LOG; continue; }; fi
  head=$(git -C "$W" rev-parse HEAD)
  if [ -f ".cache/integration/receipts/PRE-lane-$lane-A.json" ] && [ -f ".cache/integration/receipts/PRE-lane-$lane-B.json" ]; then
    pre=GREEN; n=$(wc -w < "$TEMP/c85/lane_${lane}_affected.txt" 2>/dev/null || echo 0)
  else
    $PY -I _wf/claude-85437152/pregate.py "C:/Users/NSDAA/CRYPTO/$W" > "$OUT/linux-runs/pregate-$lane.txt" 2>&1
    if grep -q '^PREGATE GREEN' "$OUT/linux-runs/pregate-$lane.txt"; then pre=GREEN; else pre=RED; fi
    $PY -I -c "
import json,sys
for l in open(sys.argv[1],encoding='utf-8'):
    if l.startswith('PREGATE-AFFECTED '):
        open(sys.argv[2],'w',encoding='utf-8').write(' '.join(json.loads(l[len('PREGATE-AFFECTED '):])))
" "$OUT/linux-runs/pregate-$lane.txt" "$OUT/linux-runs/affected-$lane.txt"
    n=$(wc -w < "$OUT/linux-runs/affected-$lane.txt" 2>/dev/null || echo 0)
    if [ "$pre" = GREEN ] && [ "$n" -gt 0 ]; then
      paths=$(cat "$OUT/linux-runs/affected-$lane.txt")
      $PY -I _wf/claude-85437152/run_with_receipt.py "C:/Users/NSDAA/CRYPTO/$W" "PRE-lane-$lane-A" pytest --leg A --label "PRE-lane-$lane-A" -- $paths > "$OUT/linux-runs/run-$lane-A.txt" 2>&1 &
      sleep 5
      $PY -I _wf/claude-85437152/run_with_receipt.py "C:/Users/NSDAA/CRYPTO/$W" "PRE-lane-$lane-B" pytest --leg B --label "PRE-lane-$lane-B" -- $paths > "$OUT/linux-runs/run-$lane-B.txt" 2>&1 &
      wait
    fi
  fi
  for leg in A B; do [ -d "$W/.cache/linux-gate/PRE-lane-$lane-$leg" ] && cp -r "$W/.cache/linux-gate/PRE-lane-$lane-$leg" "$OUT/linux-runs/" ; done
  line=$($PY -I $T/lane_legs_report.py "$lane" "$head" "$n" "$pre" "C:/Users/NSDAA/CRYPTO/$W" 2>>$LOG)
  echo "$(date -u +%H:%M) $line" >> $LOG
  LANE_LINE="$line" bash "$TEMP/c85/ho_push.sh" $T/ho_lane_line.py "docs(handoff): Linux legs of lane $lane (measurement only)" >> $LOG 2>&1
  timeout 400 bash $T/push_record_once.sh >> $LOG 2>&1
done
echo "$(date -u +%H:%M) queue done" >> $LOG
