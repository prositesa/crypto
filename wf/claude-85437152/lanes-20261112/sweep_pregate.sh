#!/bin/bash
# CHECKS-ALL-PHASES-BEFORE-RESET-20261117: pre-gate of every open PR head, one at a time, measurement only.
# A head whose tree holds the protected legacy blob 007735 is checked as a derived diagnostic tree: the
# example template and its wrappers test take PR203's public versions, any other alias name is dropped.
# usage: sweep_pregate.sh <file of "number branch head" lines>
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/checks-sweep-20261117; mkdir -p $OUT/pregate; LOG=$OUT/sweep.log; PY=C:/Python314/python.exe
M=ca17c2cd193bcecc2613697f897cb3c145985f14; TPL=deploy/router/bootstrap.example.toml; TST=tests/unit/deploy/test_wrappers_static.py
PROT=007735c8c2f6a76bc7e5788597dbf8b32228b47f
while read n branch head; do
  [ -z "$n" ] && continue
  commit=$head; derived=no
  if git ls-tree -r "$head" | grep -q "$PROT"; then
    IDX="$TEMP/sweep_idx_$n"; rm -f "$IDX"; GIT_INDEX_FILE="$IDX" git read-tree "$head"
    for p in $(git ls-tree -r "$head" | awk -v o="$PROT" '$3==o {print $4}'); do
      if [ "$p" = "$TPL" ]; then GIT_INDEX_FILE="$IDX" git update-index --cacheinfo "100644,$(git rev-parse "$M:$TPL"),$TPL"
      else GIT_INDEX_FILE="$IDX" git update-index --force-remove "$p"; fi
    done
    if [ "$(git rev-parse "$head:$TST" 2>/dev/null)" = "$(git rev-parse "$M^1:$TST")" ]; then
      GIT_INDEX_FILE="$IDX" git update-index --cacheinfo "100644,$(git rev-parse "$M:$TST"),$TST"; fi
    TREE=$(GIT_INDEX_FILE="$IDX" git write-tree); rm -f "$IDX"
    if git ls-tree -r "$TREE" | grep -q "$PROT"; then echo "$(date -u +%H:%M) #$n protected blob remains; skipped" >> $LOG; continue; fi
    commit=$(git commit-tree "$TREE" -p "$head" -m "diag: PR$n head ${head:0:10} without the protected legacy blob, checks only (never merge)")
    git branch -f "claude/diag-sweep/pr$n" "$commit" >/dev/null; derived=yes
  fi
  W=C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-sweep-pr$n
  git worktree remove --force "$W" 2>/dev/null; git worktree add -q --detach "$W" "$commit" || { echo "$(date -u +%H:%M) #$n worktree failed" >> $LOG; continue; }
  start=$(date +%s)
  timeout 1200 $PY -I -c "
import sys
p='C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py'
src=open(p,encoding='utf-8').read()
old='    if failures:\n        print(\"PREGATE RED:\")'
assert src.count(old)==1
src=src.replace(old,'    print(\"PREGATE-AFFECTED \" + json.dumps(affected))\n'+old,1)
sys.argv=[p,sys.argv[1]]
exec(compile(src,p,'exec'),{'__name__':'__main__','__file__':p})
" "$W" > "$OUT/pregate/pr$n.txt" 2>&1
  rc=$?; secs=$(( $(date +%s) - start ))
  verdict=$(grep -m1 -oE '^PREGATE (GREEN|RED)' "$OUT/pregate/pr$n.txt" || echo "PREGATE NONE rc=$rc")
  nf=$(grep -c '^ - ' "$OUT/pregate/pr$n.txt")
  echo "$(date -u +%H:%M) #$n $branch head=${head:0:10} derived=$derived commit=${commit:0:10} $verdict findings=$nf ${secs}s" >> $LOG
  git worktree remove --force "$W" 2>/dev/null
done < "$1"
echo "$(date -u +%H:%M) sweep done" >> $LOG
