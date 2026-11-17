#!/bin/bash
# CHECKS-ALL-PHASES-BEFORE-RESET-20261117: x86 legs A and B (2 Docker slots) of derived lane worktrees c85-lane2-<lane>,
# one lane at a time, as --diagnostic measurement (the pre-gate refused them; its findings are recorded separately).
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/lanes-20261112; LOG=$OUT/linux-legs-queue2.log; PY=C:/Python314/python.exe
for lane in "$@"; do
  W=C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-lane2-$lane; paths=$(cat "$OUT/linux-runs/affected-$lane.txt")
  echo "$(date -u +%H:%M) start $lane $(git -C $W rev-parse --short=10 HEAD)" >> $LOG
  for leg in A B; do
    $PY -I _wf/claude-85437152/run_with_receipt.py "$W" "DIAG-lane2-$lane-$leg" --diagnostic pytest --leg $leg --label "DIAG-lane2-$lane-$leg" -- $paths > "$OUT/linux-runs/run2-$lane-$leg.txt" 2>&1 &
    sleep 5
  done
  wait
  for leg in A B; do [ -d "$W/.cache/linux-gate/DIAG-lane2-$lane-$leg" ] && cp -r "$W/.cache/linux-gate/DIAG-lane2-$lane-$leg" "$OUT/linux-runs/"; echo "$(date -u +%H:%M) $lane $leg: $(grep -E '^(GREEN|RED|INFRA|RECEIPT)' "$OUT/linux-runs/run2-$lane-$leg.txt" | tr '\n' ' ' | cut -c1-260)" >> $LOG; done
done
echo "$(date -u +%H:%M) x86 queue2 done" >> $LOG
