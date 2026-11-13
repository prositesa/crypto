#!/bin/bash
# Trial: ordinary merge of origin/main into a lane head in its own worktree, then the static pre-gate. Nothing is pushed.
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/lanes-20261112/linux-runs
git fetch -q origin main
for lane in "$@"; do
  num=$(printf '%02d' $((10#${lane#p})))
  W=.claude/worktrees/c85-merge-$lane
  head=$(git rev-parse "origin/claude/p$num-lane")
  [ -d "$W" ] || git worktree add -q --detach "$W" "$head"
  if git -C "$W" -c core.editor=true merge --no-ff --no-edit -m "merge: current origin/main into claude/p$num-lane (lesson-6 subprocess calls fixed on main; Linux legs pre-gate RED)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" origin/main > "$OUT/merge-$lane.txt" 2>&1; then
    C:/Python314/python.exe -I _wf/claude-85437152/pregate.py "C:/Users/NSDAA/CRYPTO/$W" > "$OUT/pregate-merged-$lane.txt" 2>&1
    echo "$lane MERGED $(git -C "$W" rev-parse --short HEAD) $(grep -E '^PREGATE (GREEN|RED)' "$OUT/pregate-merged-$lane.txt" | cut -c1-90)"
  else
    echo "$lane CONFLICT: $(git -C "$W" diff --name-only --diff-filter=U | tr '\n' ' ')"
    git -C "$W" merge --abort
  fi
done
