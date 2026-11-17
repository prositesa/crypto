#!/bin/bash
# CHECKS-ALL-PHASES-BEFORE-RESET-20261117: a lane head as a diagnostic commit with PR203's public bootstrap template
# and its test (so no checkout or snapshot carries the protected legacy blob 007735c8c2f6). Never merge.
# usage: derive_public_template.sh <lane> <lane-head-sha>   prints the derived commit and makes worktree c85-lane2-<lane>
set -e
cd C:/Users/NSDAA/CRYPTO
lane=$1; head=$2
M=ca17c2cd193bcecc2613697f897cb3c145985f14
TPL=deploy/router/bootstrap.example.toml; TST=tests/unit/deploy/test_wrappers_static.py
[ "$(git rev-parse "$head:$TPL")" = "$(git rev-parse "$M^1:$TPL")" ] || { echo "$lane: template not the pre-203 blob" >&2; exit 3; }
[ "$(git rev-parse "$head:$TST")" = "$(git rev-parse "$M^1:$TST")" ] || { echo "$lane: wrappers test differs from pre-203" >&2; exit 3; }
IDX="$TEMP/derive_${lane}_idx"; rm -f "$IDX"
GIT_INDEX_FILE="$IDX" git read-tree "$head"
GIT_INDEX_FILE="$IDX" git update-index --cacheinfo "100644,$(git rev-parse "$M:$TPL"),$TPL"
GIT_INDEX_FILE="$IDX" git update-index --cacheinfo "100644,$(git rev-parse "$M:$TST"),$TST"
TREE=$(GIT_INDEX_FILE="$IDX" git write-tree); rm -f "$IDX"
[ "$(git ls-tree -r "$TREE" | grep -c 007735c8c2f6)" = 0 ] || { echo "$lane: protected blob still present" >&2; exit 4; }
C=$(git commit-tree "$TREE" -p "$head" -m "diag: lane $lane with PR203's public bootstrap template for checks only (never merge)

Lane head ${head:0:10} with deploy/router/bootstrap.example.toml and tests/unit/deploy/test_wrappers_static.py taken
from PR203 (merge ca17c2cd19), so no checkout, Docker snapshot or router snapshot carries the protected legacy blob
007735c8c2f6. Measurement only under CHECKS-ALL-PHASES-BEFORE-RESET-20261117.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
git branch -f "claude/diag-lane-$lane-public-template" "$C" >/dev/null
W=".claude/worktrees/c85-lane2-$lane"
[ -d "$W" ] || git worktree add -q --detach "$W" "$C"
echo "$lane $C $W"
