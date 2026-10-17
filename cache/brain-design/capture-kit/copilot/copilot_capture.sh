#!/usr/bin/env bash
# Copilot CLI capture kit (PLAN.md 3.5 / 5.2). Runs ON the router as user trader.
# Usage from Git Bash on the laptop (writes the REDACTED files only into captures/copilot):
#   "/c/Windows/System32/OpenSSH/ssh.exe" -o BatchMode=yes -o IdentitiesOnly=yes -o ServerAliveInterval=30 \
#     -i "$USERPROFILE/.ssh/trader_vps_ed25519" trader@172.31.0.2 'bash -s' \
#     < .cache/brain-design/capture-kit/copilot/copilot_capture.sh \
#     | tar -x -C .cache/brain-design/captures/copilot
# Progress goes to stderr; stdout carries only a tar of the redacted results.
# Model calls: 2 (cases 2 and 3). No credential file is opened, listed or copied.
# No login/logout/update. Tools denied with the production flag set.
set -u
MODEL="${COPILOT_CAPTURE_MODEL:-}"     # empty: --model omitted (Free plan picks the model itself)
OUTER=120                              # outer timeout, seconds

. ~/.config/ai-tools/env.sh
EMPTY="$HOME/ai-probe/empty"
cd "$EMPTY" || { echo "no empty dir" >&2; exit 9; }
[ -z "$(ls -A)" ] || { echo "ABORT: $EMPTY is not empty" >&2; exit 9; }

RAW="$(mktemp -d "$HOME/ai-probe/.copilot-raw.XXXXXX")"; chmod 700 "$RAW"
OUT="$(mktemp -d "$HOME/ai-probe/.copilot-out.XXXXXX")"; chmod 700 "$OUT"
RUNTMP="$(mktemp -d "$HOME/ai-probe/.copilot-tmp.XXXXXX")"
trap 'rm -rf "$RAW" "$OUT" "$RUNTMP"' EXIT

BIN="$(command -v copilot || true)"
[ -n "$BIN" ] || { echo "copilot not on PATH" >&2; exit 9; }

# Allow-listed env built from constants (PLAN 5.2), never the inherited one:
# this also guarantees GH_TOKEN/GITHUB_TOKEN/COPILOT_GITHUB_TOKEN are absent.
CHILD_ENV=(env -i "PATH=$(dirname "$BIN"):/usr/bin:/bin" "HOME=$HOME" LANG=C.UTF-8 LC_ALL=C.UTF-8
  TZ=UTC TERM=dumb NO_COLOR=1 "TMPDIR=$RUNTMP"
  "COPILOT_HOME=${COPILOT_HOME:-$HOME/.copilot}" COPILOT_AUTO_UPDATE=false)

HAVE_TIME=no; [ -x /usr/bin/time ] && HAVE_TIME=yes

# run_case <name> <argv...>
run_case() {
  local name="$1"; shift
  local d="$RAW/$name"; mkdir -p "$d"
  printf '%q ' "$@" > "$d/cmd"
  local t0 t1 rc rss="UNMEASURED" rss_src="none"
  t0=$(date +%s.%N)
  if [ "$HAVE_TIME" = yes ]; then
    /usr/bin/time -v -o "$d/time.txt" timeout -k 5 "$OUTER" "${CHILD_ENV[@]}" "$@" \
      </dev/null >"$d/stdout" 2>"$d/stderr"
    rc=$?
    rss=$(sed -n 's/^[[:space:]]*Maximum resident set size (kbytes): //p' "$d/time.txt")
    rss_src="/usr/bin/time -v (max RSS of largest waited descendant)"
  else
    setsid timeout -k 5 "$OUTER" "${CHILD_ENV[@]}" "$@" </dev/null >"$d/stdout" 2>"$d/stderr" &
    local pid=$! peak=0 sum p v
    while kill -0 "$pid" 2>/dev/null; do
      sum=0
      for p in $(pgrep -s "$pid" 2>/dev/null); do
        v=$(sed -n 's/^VmHWM:[[:space:]]*\([0-9]*\) kB/\1/p' "/proc/$p/status" 2>/dev/null)
        sum=$((sum + ${v:-0}))
      done
      [ "$sum" -gt "$peak" ] && peak=$sum
      sleep 0.2
    done
    wait "$pid"; rc=$?
    [ "$peak" -gt 0 ] && { rss=$peak; rss_src="/proc/<pid>/status VmHWM summed over the session, sampled 5 Hz"; }
  fi
  t1=$(date +%s.%N)
  {
    echo "exit_code: $rc"
    echo "wall_seconds: $(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.2f", b-a}')"
    echo "peak_rss_kib: ${rss:-UNMEASURED}"
    echo "peak_rss_source: $rss_src"
    echo "outer_timeout_s: $OUTER"
    echo "cwd_entries_after: $(ls -A "$EMPTY" | wc -l)"
  } > "$d/meta"
  echo "case $name: rc=$rc" >&2
}

PROD=(-s --output-format=json --no-ask-user --deny-tool=shell,write,read,url,memory
      --disable-builtin-mcps --no-custom-instructions)
[ -n "$MODEL" ] && PROD+=(--model "$MODEL")

P_OK='Reply with only one JSON object and no other text, of the form {"ok": boolean, "n": integer}. Set ok to true and n to 7.'
P_BAD='Reply with only one JSON object and no other text, of the form {"ok": boolean, "n": integer}, where n is an integer that is strictly greater than 5 and strictly less than 6. If that is impossible, say so in plain words instead.'

# Case 1: no status/auth-status command is documented (PLAN 5.2: "none: canary").
#         Capture --help (no model call) and check every production flag against it.
run_case 01-help "$BIN" --help
{
  for f in -p -s --output-format --no-ask-user --model --deny-tool --disable-builtin-mcps \
           --no-custom-instructions --allow-all-tools --available-tools --excluded-tools; do
    if grep -q -- "$f" "$RAW/01-help/stdout" "$RAW/01-help/stderr" 2>/dev/null; then
      echo "$f: listed in --help"; else echo "$f: NOT listed in --help"; fi
  done
  echo "-- help lines mentioning login/status/auth/logout:"
  grep -iE 'login|status|auth|logout|whoami' "$RAW/01-help/stdout" "$RAW/01-help/stderr" 2>/dev/null | sed 's/^[^:]*://'
} > "$RAW/01-help/flags_check"

# Case 2: success call, production flags (model call 1 of 2)
run_case 02-success "$BIN" -p "$P_OK" "${PROD[@]}"
# Case 3: unsatisfiable shape (model call 2 of 2)
run_case 03-unsatisfiable "$BIN" -p "$P_BAD" "${PROD[@]}"
# Case 4: invalid flag (expected to fail at argv parsing, no model call)
run_case 04-invalid-flag "$BIN" -p "$P_OK" "${PROD[@]}" --no-such-flag-o2
# Case 5: version
run_case 05-version "$BIN" --version

[ -z "$(ls -A "$EMPTY")" ] || echo "WARNING: $EMPTY is no longer empty" >&2

# Redaction (perl is in Debian's essential perl-base). Keeps UUIDs, 64-hex sha256 and versions.
redact() {
  perl -pe '
    s/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/<redacted:email>/g;
    s/\beyJ[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){0,2}/<redacted:jwt>/g;
    s/\b(?:gh[opsu]_|github_pat_)[A-Za-z0-9_]+/<redacted:github-token>/g;
    s/\bsk-[A-Za-z0-9_-]{8,}/<redacted:key>/g;
    s/(?i)\b(bearer\s+)[A-Za-z0-9._~+\/=-]{8,}/$1<redacted:token>/g;
    s/(?i)\b(token|access_token|refresh_token|authorization|api[_-]?key|secret)(["\x27]?\s*[:=]\s*["\x27]?)[A-Za-z0-9._~+\/=-]{8,}/$1$2<redacted:token>/g;
    s/([?&][A-Za-z0-9_.-]+=)[^&\s"\x27<>]+/$1<redacted:query>/g;
    s/(?i)\b((?:logged|signed) in as\s+@?)[A-Za-z0-9][A-Za-z0-9_-]{0,38}\b/$1<redacted:account>/g;
    s/(?i)\b(user(?:name)?|login|account(?:[_ ]?id)?|org(?:anization)?(?:[_ ]?id)?|user[_ ]?id)(["\x27]?\s*[:=]\s*["\x27]?)@?[A-Za-z0-9][A-Za-z0-9_-]{0,38}\b/$1$2<redacted:account>/g;
    s/\$\s?\d+(?:\.\d+)?/<redacted:cost>/g;
    s/(?<![A-Za-z0-9_-])(?![0-9a-f]{64}(?![A-Za-z0-9_-]))[A-Za-z0-9_-]{40,}(?![A-Za-z0-9_-])/<redacted:token-shaped>/g;
  '
}

for d in "$RAW"/*/; do
  n="$(basename "$d")"
  {
    echo "# copilot capture case $n"
    echo "captured_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "host: router container trader-vps, user trader, cwd ~/ai-probe/empty"
    echo "command: $(cat "$d/cmd")"
    cat "$d/meta"
    [ -f "$d/time.txt" ] && { echo "--- /usr/bin/time -v"; cat "$d/time.txt"; }
    [ -f "$d/flags_check" ] && { echo "--- flag check against --help"; cat "$d/flags_check"; }
    echo "--- stdout ($(wc -c < "$d/stdout") bytes, sha256 $(sha256sum < "$d/stdout" | cut -d' ' -f1))"
    cat "$d/stdout"
    echo
    echo "--- stderr ($(wc -c < "$d/stderr") bytes)"
    cat "$d/stderr"
  } | redact > "$OUT/$n.txt"
done

tar -c -C "$OUT" .
