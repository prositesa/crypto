#!/bin/bash
# Every 3 minutes: refresh the lane record, copy agents' unpushed work into it, push it to its own branch on origin.
# Each step's result goes to last_refresh.txt; a failed step is recorded and retried on the next turn, never silent.
W="C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO--claude-worktrees-project-status-remaining-dd262f/85437152-55c0-479b-ac80-6607b16cd72c/subagents/workflows"
OUT="C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/lanes-20261112"
T="C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/lanes-20261112"
cd C:/Users/NSDAA/CRYPTO || exit 1
while true; do
  {
    date -u +"%Y-%m-%d %H:%M:%S UTC"
    echo "state: $(PYTHONIOENCODING=utf-8 C:/Python314/python.exe -I "$T/lanes_state.py" "$W" "$T/lanes_tasks.txt" "$OUT" 2>&1 | tail -1)"
    echo "wip (seen with_work bytes): $(PYTHONIOENCODING=utf-8 C:/Python314/python.exe -I "$T/wip_snapshot.py" "$OUT" 2>&1 | tail -1)"
    push_out=$(timeout 420 bash "$T/push_record.sh" 2>&1); push_rc=$?
    echo "push: rc=$push_rc $(printf '%s' "$push_out" | tail -1)"
  } > "$OUT/last_refresh.tmp" 2>&1
  mv -f "$OUT/last_refresh.tmp" "$OUT/last_refresh.txt"
  sleep 180
done
