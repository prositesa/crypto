#!/bin/bash
# CHECKS-ALL-PHASES-BEFORE-RESET-20261117: native router leg B (trader-test .3, the PR tree's own runner) of the PRs
# whose sweep pre-gate is GREEN, one at a time, on the exact checked commit; measurement only.
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/checks-sweep-20261117; LOG=$OUT/router.log; PY=C:/Python314/python.exe; mkdir -p $OUT/router
for n in "$@"; do
  commit=$(grep " #$n " $OUT/sweep.log | grep PREGATE | tail -1 | grep -oE 'commit=[0-9a-f]+' | cut -d= -f2); full=$(git rev-parse "$commit")
  paths=$($PY -I -c "
import json,sys
for l in open(sys.argv[1],encoding='utf-8'):
    if l.startswith('PREGATE-AFFECTED '): print(' '.join(json.loads(l[17:]))); break
" $OUT/pregate/pr$n.txt)
  [ -z "$paths" ] && { echo "$(date -u +%H:%M) #$n empty affected set, skipped" >> $LOG; continue; }
  [ -f "$OUT/router.stop" ] && { echo "$(date -u +%H:%M) stop file found, queue ends before #$n" >> $LOG; break; }
  W=C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-sweepr-pr$n
  git worktree remove --force "$W" 2>/dev/null; git worktree add -q --detach "$W" "$full" || { echo "#$n worktree failed" >> $LOG; continue; }
  label="SWEEP-ROUTER-PR$n-${full:0:8}-B"
  echo "$(date -u +%H:%M) start #$n ${full:0:10}" >> $LOG
  $PY -I _wf/claude-85437152/run_with_receipt.py "$W" "$label" --diagnostic router-pytest --leg B --label "$label" -- $paths > "$OUT/router/pr$n.txt" 2>&1
  [ -d "$W/.cache/linux-gate/$label" ] && cp -r "$W/.cache/linux-gate/$label" "$OUT/router/"
  echo "$(date -u +%H:%M) #$n: $(grep -E '^(GREEN|RED|INFRA|RECEIPT)' "$OUT/router/pr$n.txt" | tr '\n' ' ' | cut -c1-280)" >> $LOG
  git worktree remove --force "$W" 2>/dev/null
done
echo "$(date -u +%H:%M) router sweep done" >> $LOG
