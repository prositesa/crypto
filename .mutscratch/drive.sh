#!/bin/sh
# Run every mutant of mutants.py through the Docker leg B on the two linux_gate test files.
MUT=/c/Users/NSDAA/CRYPTO/.claude/worktrees/wf_a61c7dd6-24d-2/.mutscratch
PY=/c/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe
WT=/c/Users/NSDAA/CRYPTO/.claude/worktrees/wf_a61c7dd6-24d-2
OUT="$MUT/results.txt"
TESTS="tests/unit/scaffold/test_linux_gate_router.py tests/unit/scaffold/test_linux_gate.py"
cd "$WT" || exit 1
: > "$OUT"
n=$("$PY" -I "$MUT/mutants.py" count)
for i in $(seq 0 "$n"); do
  if [ "$i" -eq 0 ]; then
    name="M00 baseline"
    "$PY" -I "$MUT/mutants.py" restore > /dev/null || { echo "restore failed" >> "$OUT"; exit 1; }
  else
    name=$("$PY" -I "$MUT/mutants.py" apply "$i") || { echo "M$i apply failed" >> "$OUT"; continue; }
  fi
  log="$MUT/run-$i.log"
  timeout 900 C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B --label "rvmut-$i" -- $TESTS > "$log" 2>&1
  code=$?
  summary=$(grep -E "^[0-9]+ (passed|failed)|^=+ .*(passed|failed)|passed in|failed" "$log" | tail -1)
  verdict=$(grep -E "^(GREEN|RED) rvmut" "$log" | tail -1)
  echo "$name | exit $code | $verdict | $summary" >> "$OUT"
  "$PY" -I "$MUT/mutants.py" restore >> "$OUT" || { echo "RESTORE FAILED" >> "$OUT"; exit 1; }
done
echo "DONE" >> "$OUT"
