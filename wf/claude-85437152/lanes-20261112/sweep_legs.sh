#!/bin/bash
# CHECKS-ALL-PHASES-BEFORE-RESET-20261117: x86 focused legs A and B of the PRs whose sweep pre-gate is GREEN,
# one PR at a time (2 Docker slots), on the exact checked commit (derived diagnostic tree when the head holds the
# protected blob). Receipts qualify only that exact commit.
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/checks-sweep-20261117; LOG=$OUT/legs.log; PY=C:/Python314/python.exe; mkdir -p $OUT/legs
for n in "$@"; do
  line=$(grep " #$n " $OUT/sweep.log | grep PREGATE | tail -1); commit=$(echo "$line" | grep -oE 'commit=[0-9a-f]+' | cut -d= -f2)
  [ -z "$commit" ] && { echo "$(date -u +%H:%M) #$n no sweep commit" >> $LOG; continue; }
  full=$(git rev-parse "$commit"); paths=$($PY -I -c "
import json,sys
for l in open(sys.argv[1],encoding='utf-8'):
    if l.startswith('PREGATE-AFFECTED '): print(' '.join(json.loads(l[17:]))); break
" $OUT/pregate/pr$n.txt)
  [ -z "$paths" ] && { echo "$(date -u +%H:%M) #$n empty affected set" >> $LOG; continue; }
  W=C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-sweep-pr$n
  git worktree remove --force "$W" 2>/dev/null; git worktree add -q --detach "$W" "$full" || { echo "#$n worktree failed" >> $LOG; continue; }
  echo "$(date -u +%H:%M) start #$n ${full:0:10} paths=$(echo $paths | wc -w)" >> $LOG
  for leg in A B; do
    $PY -I _wf/claude-85437152/run_with_receipt.py "$W" "SWEEP-PR$n-${full:0:8}-$leg" pytest --leg $leg --label "SWEEP-PR$n-${full:0:8}-$leg" -- $paths > "$OUT/legs/pr$n-$leg.txt" 2>&1 &
    sleep 5
  done
  wait
  for leg in A B; do
    d="$W/.cache/linux-gate/SWEEP-PR$n-${full:0:8}-$leg"; [ -d "$d" ] && cp -r "$d" "$OUT/legs/"
    echo "$(date -u +%H:%M) #$n $leg: $(grep -E '^(GREEN|RED|INFRA|RECEIPT_REFUSED|RECEIPT)' "$OUT/legs/pr$n-$leg.txt" | tr '\n' ' ' | cut -c1-260)" >> $LOG
  done
  git worktree remove --force "$W" 2>/dev/null
done
echo "$(date -u +%H:%M) legs done" >> $LOG
