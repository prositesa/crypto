#!/bin/bash
# Push Claude's lanes record (read-only copies of the cache record) to its own branch on origin, so it does not
# depend on the cache mirror. Never touches main or any working tree; uses a private index and git plumbing only.
set -e
cd C:/Users/NSDAA/CRYPTO
OUT=.cache/claude-85437152/lanes-20261112
P5=.cache/claude-85437152/p5-primary-receiver
REF=refs/heads/claude/lanes-record-20261112
export GIT_INDEX_FILE="$TEMP/c85/idx-record-$$"; trap 'rm -f "$TEMP/c85/idx-record-$$" "$TEMP/c85/idx-record-$$.lock"' EXIT
rm -f "$GIT_INDEX_FILE"
add() { blob=$(git hash-object -w "$1"); git update-index --add --cacheinfo 100644,"$blob","$2"; }
for f in README.md LANES_STATE.md LANES_STATE.json; do add "$OUT/$f" "lanes-record/$f"; done
for f in "$OUT"/results/*.json; do add "$f" "lanes-record/results/$(basename "$f")"; done
for f in "$OUT"/wip/*/*; do [ -f "$f" ] && add "$f" "lanes-record/wip/$(basename "$(dirname "$f")")/$(basename "$f")"; done
add "$OUT/last_refresh.txt" "lanes-record/last_refresh.txt" 2>/dev/null || true
# SAVE-EVERY-LETTER-20261113: Claude's own PRIMARY files (top level: designs, Root decisions; diag-runs: run logs);
# Root's subfolders there are Root's and are not carried, the handover file, the notes,
# Claude's own receipts and the session workflow scripts; nothing here holds a secret.
while IFS= read -r f; do add "$f" "lanes-record/p5-primary-receiver/${f#$P5/}"; done < <(find "$P5" -maxdepth 1 -type f; find "$P5/diag-runs" -type f)
for f in HANDOVER_TO_CODEX.md COORDINATOR_NOTES.md LINUX_LEGS.md LINUX_LEGS.json linux-legs-queue.log ROUTER_LEGS.md ROUTER_LEGS.json router-queue.log; do [ -f "$OUT/$f" ] && add "$OUT/$f" "lanes-record/$f"; done
for f in .cache/integration/receipts/DIAG-*.json .cache/integration/receipts/PRE-prim-*.json; do [ -f "$f" ] && add "$f" "lanes-record/receipts/$(basename "$f")"; done
for f in _wf/claude-85437152/lanes-20261112/session-workflow-scripts/*.js; do [ -f "$f" ] && add "$f" "lanes-record/session-workflow-scripts/$(basename "$f")"; done
[ -f .cache/p8-cli-artifacts/PROVENANCE.json ] && add .cache/p8-cli-artifacts/PROVENANCE.json "lanes-record/p8-cli-artifacts/PROVENANCE.json"
for f in _wf/claude-85437152/lanes-20261112/*.sh _wf/claude-85437152/lanes-20261112/*.py _wf/claude-85437152/lanes-20261112/*.json _wf/claude-85437152/lanes-20261112/*.txt _wf/claude-85437152/lanes-20261112/*.js; do [ -f "$f" ] && add "$f" "lanes-record/tools/$(basename "$f")"; done
while IFS= read -r f; do add "$f" "lanes-record/linux-runs/${f#$OUT/linux-runs/}"; done < <(find "$OUT/linux-runs" -type f 2>/dev/null)
tree=$(git write-tree)
unset GIT_INDEX_FILE
parent=$(git ls-remote origin "$REF" | cut -f1)
if [ -n "$parent" ]; then
  git cat-file -e "$parent" 2>/dev/null || git fetch -q origin "$REF"
  [ "$(git rev-parse "$parent^{tree}")" = "$tree" ] && { echo "record unchanged $parent"; exit 0; }
  c=$(git commit-tree "$tree" -p "$parent" -m "record: Claude lanes state $(date -u +'%Y-%m-%d %H:%M UTC')" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
else
  c=$(git commit-tree "$tree" -m "record: Claude lanes state $(date -u +'%Y-%m-%d %H:%M UTC')" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
fi
git push -q origin "$c:$REF"
echo "record pushed $c"
