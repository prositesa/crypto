#!/bin/bash
# Whole-suite router legs split into 3 shards (plan.json, exact coverage proof), each shard on its own test
# container at once (test, test2, test3); leg A first, then leg B. One frozen worktree, one receipt per shard run.
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/shard3-20261118; PY=C:/Python314/python.exe
W=C:/Users/NSDAA/CRYPTO/.claude/worktrees/run-main-shard
C=$(git -C $W rev-parse --short=8 HEAD)
TARGETS=(test test2 test3)
for leg in A B; do
  for i in 0 1 2; do
    paths=$($PY -I -c "import json,sys; print(' '.join(json.load(open(sys.argv[1]))['shards'][int(sys.argv[2])]['paths']))" $OUT/plan.json $i)
    t=${TARGETS[$i]}; label="SHARD3-$C-$leg-s$i-$t"
    ( echo "$label start $(date -u +%H:%M:%S)"; $PY -I _wf/claude-85437152/run_with_receipt.py "$W" "$label" router-pytest --leg $leg --target $t --label "$label" -- $paths; echo "$label end $(date -u +%H:%M:%S) exit=$?" ) > "$OUT/$label.txt" 2>&1 &
    sleep 15
  done
  wait
  for i in 0 1 2; do t=${TARGETS[$i]}; label="SHARD3-$C-$leg-s$i-$t"; [ -d "$W/.cache/linux-gate/$label" ] && cp -r "$W/.cache/linux-gate/$label" "$OUT/"; grep -hE "start|end|^GREEN|^RED|^INFRA|^RECEIPT" "$OUT/$label.txt" | tr '\n' ' ' | cut -c1-400; echo; done >> $OUT/summary.txt
done
