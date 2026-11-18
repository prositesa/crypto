#!/bin/bash
# Three-container heavy capacity probe: the same PR207 focused leg A (1981 tests) on test, test2 and test3 at once,
# each from its own frozen worktree of 58a437ce4a with its own receipt; start/end times logged.
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/probe3-20261117; mkdir -p $OUT; PY=C:/Python314/python.exe
P="tests/architecture tests/unit/scaffold/test_linux_gate_router.py tests/unit/scaffold/test_sync_state.py tests/unit/test_laptop_consolidation.py"
i=0
for spec in test:run-pr207-pin test2:run-pr207-pin-b test3:run-pr207-pin-c; do
  t=${spec%%:*}; w=C:/Users/NSDAA/CRYPTO/.claude/worktrees/${spec#*:}
  ( echo "$t start $(date -u +%H:%M:%S)"; $PY -I _wf/claude-85437152/run_with_receipt.py "$w" PROBE3-PR207-A-$t --diagnostic router-pytest --leg A --target $t --label PROBE3-PR207-A-$t -- $P; echo "$t end $(date -u +%H:%M:%S) exit=$?" ) > $OUT/$t.txt 2>&1 &
done
wait
for t in test test2 test3; do grep -E "start|end|^GREEN|^RED|^INFRA|^RECEIPT" $OUT/$t.txt | tr '\n' ' '; echo; done > $OUT/summary.txt
cat $OUT/summary.txt
