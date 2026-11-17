#!/bin/bash
# Run the standalone selector's focused legs only after the running full gate releases Docker (parallel-work law rule 5).
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
W=C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-frozen
OUT=.cache/claude-85437152/lanes-20261112/linux-runs
paths=$(cat "$TEMP/c85/targets_affected.txt")
while docker ps --format '{{.Labels}}' 2>/dev/null | grep -q "GATE-"; do sleep 120; done
echo "$(date -u +%H:%M) no full gate running; starting PRE-targets-standalone-A/B" > $OUT/targets-legs.log
C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py $W PRE-targets-standalone-A --delta-base=0a063a6629feb3bd5148e29b2c4b449602d4a766 pytest --leg A --label PRE-targets-standalone-A -- $paths > $OUT/targets-A.txt 2>&1 &
sleep 5
C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py $W PRE-targets-standalone-B --delta-base=0a063a6629feb3bd5148e29b2c4b449602d4a766 pytest --leg B --label PRE-targets-standalone-B -- $paths > $OUT/targets-B.txt 2>&1 &
wait
for leg in A B; do cp -r $W/.cache/linux-gate/PRE-targets-standalone-$leg $OUT/ 2>/dev/null; echo "$leg: $(grep -E '^(GREEN|RED) |^RECEIPT' $OUT/targets-$leg.txt | tr '\n' ' ')" >> $OUT/targets-legs.log; done
cat $OUT/targets-legs.log
