#!/bin/bash
# After the sharded main legs end: (1) the SI5 latency test alone on an idle trader-test2, (2) the router legs of
# PRs 169 87 91 53 on trader-test (one at a time), (3) remove the shard worktree.
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/shard3-20261118; PY=C:/Python314/python.exe
while [ "$(grep -c . $OUT/summary.txt 2>/dev/null)" -lt 6 ]; do sleep 120; done
W=C:/Users/NSDAA/CRYPTO/.claude/worktrees/run-main-shard
T="tests/safebox/gate/test_si5c_system.py::test_the_gate_adds_at_most_5_ms_p99_and_6_ms_p999"
for n in 1 2 3; do
  label="SI5-ALONE-ef714de8-r$n-test2"
  $PY -I _wf/claude-85437152/run_with_receipt.py "$W" "$label" --diagnostic router-pytest --leg A --target test2 --label "$label" -- "$T" > "$OUT/$label.txt" 2>&1
  [ -d "$W/.cache/linux-gate/$label" ] && cp -r "$W/.cache/linux-gate/$label" "$OUT/"
  echo "$label: $(grep -E '^(GREEN|RED|INFRA)' $OUT/$label.txt | cut -c1-200) $(grep -ho 'p999_ms=[0-9.]*' $OUT/$label/run-0001/*.log 2>/dev/null | head -1)" >> $OUT/si5-alone.txt
done
git worktree remove --force "$W" && echo "removed run-main-shard" >> $OUT/si5-alone.txt
rm -f .cache/claude-85437152/checks-sweep-20261117/router.stop
bash _wf/claude-85437152/lanes-20261112/sweep_router.sh 169 87 91 53
echo "after_shards done $(date -u +%H:%M)" >> $OUT/si5-alone.txt
