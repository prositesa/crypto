#!/usr/bin/env bash
# KR0 scratch runner: the Windows pytest suite in parallel chunks (no xdist in the venv).
# Usage: run_parallel.sh <out-dir> [extra pytest args]
set -u
ROOT="C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
PY="C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
OUT="$1"; shift
mkdir -p "$OUT"
export PYTHONPATH="C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\project-status-remaining-dd262f\\src"
cd "$ROOT" || exit 2

risk_files=( $(cd tests/unit/risk && ls -S test_*.py) )
declare -a chunks
chunks+=("tests/architecture")
chunks+=("tests/unit/domain tests/unit/venues tests/unit/boundary tests/unit/scaffold tests/unit/clock tests/unit/exchange_core tests/unit/adapters")
chunks+=("tests/unit/marketdata")
chunks+=("tests/unit/ctl")
chunks+=("tests/unit/brain tests/unit/store tests/unit/config")
chunks+=("tests/unit/binance_read tests/unit/vault tests/unit/binance_market tests/unit/transport tests/unit/marketcheck")
chunks+=("tests/contract tests/integration tests/safebox tests/probes tests/sim tests/soak tests/security tests/invariants")
# unit/risk: 8 interleaved groups by file size
for g in 0 1 2 3 4 5 6 7; do
  list=""
  for i in "${!risk_files[@]}"; do
    if (( i % 8 == g )); then list="$list tests/unit/risk/${risk_files[$i]}"; fi
  done
  chunks+=("$list")
done
# any test file directly under tests/unit
chunks+=("$(ls tests/unit/test_*.py 2>/dev/null | tr '\n' ' ')")

pids=()
for i in "${!chunks[@]}"; do
  c="${chunks[$i]}"
  [ -z "${c// /}" ] && continue
  (
    "$PY" -m pytest -q -p no:cacheprovider --basetemp="$ROOT/.cache/claude-85437152/pt/kr0-$i" $c "$@" \
      > "$OUT/chunk-$i.log" 2>&1
    echo "exit=$?" >> "$OUT/chunk-$i.log"
  ) &
  pids+=($!)
  echo "chunk $i: $c" >> "$OUT/chunks.txt"
done
for p in "${pids[@]}"; do wait "$p"; done
for f in "$OUT"/chunk-*.log; do
  echo "== $f: $(tail -n 2 "$f" | tr '\n' ' ')"
done > "$OUT/summary.txt"
cat "$OUT/summary.txt"
