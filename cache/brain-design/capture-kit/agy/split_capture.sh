#!/usr/bin/env bash
# Local (Git Bash): split the redacted stream from capture_agy.sh into one file per case,
# then scan the results for anything still secret-shaped. Usage: split_capture.sh <raw-stream-file>
set -eu
RAW="$1"
OUT=/c/Users/NSDAA/CRYPTO/.cache/brain-design/captures/agy
mkdir -p "$OUT"
awk -v dir="$OUT" '
  /^@@@FILE / { f = dir "/" substr($0, 9); printf "" > f; inblk = 1; next }
  /^@@@END$/  { close(f); inblk = 0; next }
  inblk       { print >> f }
' "$RAW"
echo "written:"; ls -la "$OUT"
echo "residual secret-shaped strings (must be empty):"
grep -nE '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|eyJ[A-Za-z0-9_-]{6,}|(sk-|gh[opsu]_|ya29\.|AIza)[A-Za-z0-9._-]{8,}|1//[A-Za-z0-9_-]{20,}' "$OUT"/*.txt || echo "  none"
