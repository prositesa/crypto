#!/bin/bash
# Rerun the lost sharded runs of main ef714de8a0 (A-s2 and B-s0..s2) on trader-test2/test3 (trader-test is busy
# with the PR router queue): round 1 B-s0 (test2) + B-s1 (test3); round 2 A-s2 (test2) + B-s2 (test3).
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/shard3-20261118; PY=C:/Python314/python.exe
W=C:/Users/NSDAA/CRYPTO/.claude/worktrees/run-main-shard2
[ -d "$W/.git" ] || [ -f "$W/.git" ] || { echo "worktree missing" >> $OUT/rerun.log; exit 1; }
run() { leg=$1; i=$2; t=$3; label="SHARD3R-ef714de8-$leg-s$i-$t"
  paths=$($PY -I -c "import json,sys; print(' '.join(json.load(open(sys.argv[1]))['shards'][int(sys.argv[2])]['paths']))" $OUT/plan.json $i)
  echo "$label start $(date -u +%H:%M:%S)" > "$OUT/$label.txt"
  $PY -I _wf/claude-85437152/run_with_receipt.py "$W" "$label" router-pytest --leg $leg --target $t --label "$label" -- $paths >> "$OUT/$label.txt" 2>&1
  echo "$label end $(date -u +%H:%M:%S) exit=$?" >> "$OUT/$label.txt"
  [ -d "$W/.cache/linux-gate/$label" ] && cp -r "$W/.cache/linux-gate/$label" "$OUT/"
  echo "$(grep -E '^(GREEN|RED|INFRA)' "$OUT/$label.txt" | cut -c1-230) | $(grep -h 'end ' "$OUT/$label.txt")" >> $OUT/rerun.log; }
run B 0 test2 & sleep 15; run B 1 test3 & wait
run B 2 test2
echo "rerun done $(date -u +%H:%M)" >> $OUT/rerun.log
