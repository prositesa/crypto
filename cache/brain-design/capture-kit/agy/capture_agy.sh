#!/usr/bin/env bash
# O2 capture kit for agy (PLAN.md 3.5 + 5.2). Runs on trader-vps as user trader via `bash -s`.
# Prints ONLY redacted text, framed as @@@FILE <name> ... @@@END blocks; split locally by split_capture.sh.
# Never reads credential files, never writes CLI config, never signs in/out, never updates.
# Model-call budget: 5. No tool/shell/web/write flags (no --sandbox, no --yolo).
set -u
. ~/.config/ai-tools/env.sh

EMPTY="$HOME/ai-probe/empty"
RUN="$(mktemp -d "/tmp/agy-o2.XXXXXX")"
mkdir -p "$RUN/in" "$RUN/out" "$RUN/tmp"
trap 'rm -rf "$RUN"' EXIT
MAX_CALLS=5
MODEL_CALLS=0
OUTER_MODEL=120                      # outer timeout for model calls
PRINT_TIMEOUT="$((OUTER_MODEL-15))s" # PLAN 5.2: --print-timeout <outer-15>s
OUTER_LOCAL=30                       # outer timeout for --version / --help
IO_MODE=pipe
AGY_BIN="$(command -v agy || true)"
STOP_MODEL_CALLS=""

# ---------- redaction (perl-base is Essential on Debian; sed fallback) ----------
redact() {
  if command -v perl >/dev/null 2>&1; then
    perl -pe '
      s/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<redacted:email>/g;
      s/\bBearer\s+[A-Za-z0-9._~+\/=-]+/Bearer <redacted:bearer>/gi;
      s/eyJ[A-Za-z0-9_-]{6,}(?:\.[A-Za-z0-9_-]*){0,2}/<redacted:jwt>/g;
      s/\b(?:sk-|gh[opsu]_|github_pat_|ya29\.|AIza|xai-)[A-Za-z0-9._-]{8,}/<redacted:token>/g;
      s/\b1\/\/[A-Za-z0-9_-]{20,}/<redacted:token>/g;
      s/("?[A-Za-z_]*(?:account|org|organi[sz]ation|project|tenant|customer|user|subscription|workspace)[_-]?id"?\s*[:=]\s*"?)[^",}\s]+/$1<redacted:account-id>/gi;
      s/("?[A-Za-z_]*(?:api[_-]?key|access[_-]?token|refresh[_-]?token|id[_-]?token|client[_-]?secret|secret|password|authorization|cookie)"?\s*[:=]\s*"?)[^",}\s]+/$1<redacted:key>/gi;
      s/("?(?:displayName|display_name|fullName|full_name|given_name|family_name|userName|username)"?\s*[:=]\s*")[^"]*/$1<redacted:name>/gi;
      s/([?&][A-Za-z0-9_.\-]+=)[^&\s"<>]+/$1<redacted:qv>/g;
      s/(?<![A-Za-z0-9_-])([A-Za-z0-9_-]{40,})(?![A-Za-z0-9_-])/ my $t = $1; ($t =~ m{^[0-9a-fA-F]{64}$}) ? $t : "<redacted:long-token>" /ge;
    '
  else
    sed -E -e 's/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<redacted:email>/g' \
      -e 's/Bearer[[:space:]]+[A-Za-z0-9._~+\/=-]+/Bearer <redacted:bearer>/g' \
      -e 's/eyJ[A-Za-z0-9_-]{6,}(\.[A-Za-z0-9_-]*){0,2}/<redacted:jwt>/g' \
      -e 's/(sk-|gh[opsu]_|github_pat_|ya29\.|AIza|xai-)[A-Za-z0-9._-]{8,}/<redacted:token>/g' \
      -e 's/([?&][A-Za-z0-9_.-]+=)[^&[:space:]"<>]+/\1<redacted:qv>/g' \
      -e 's/[A-Za-z0-9_-]{40,}/<redacted:long-token>/g'
  fi
}

emit() { echo "@@@FILE $1"; cat; echo; echo "@@@END"; }

empty_state() { if [ -d "$EMPTY" ] && [ -z "$(ls -A "$EMPTY")" ]; then echo yes; else echo "NO: $(ls -A "$EMPTY" 2>&1 | tr '\n' ' ')"; fi; }

ENVV=(PATH="$(dirname "${AGY_BIN:-/usr/bin/agy}"):/usr/local/bin:/usr/bin:/bin" HOME="$HOME"
      LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC TERM=dumb NO_COLOR=1 TMPDIR="$RUN/tmp"
      AGY_CLI_DISABLE_AUTO_UPDATE=1)

# ---------- process-tree RSS sampler (used only when /usr/bin/time is absent) ----------
tree_sample() { # $1 root pid -> "max_vmhwm_kb sum_vmrss_kb"
  local root=$1 s p line rest st ppid
  declare -A kids=()
  for s in /proc/[0-9]*/stat; do
    p=${s#/proc/}; p=${p%/stat}
    read -r line 2>/dev/null < "$s" || continue
    rest=${line##*) }; read -r st ppid _ <<<"$rest"
    kids[$ppid]+=" $p"
  done
  local queue=("$root") all=() cur
  while [ ${#queue[@]} -gt 0 ]; do
    cur=${queue[0]}; queue=("${queue[@]:1}"); all+=("$cur")
    for p in ${kids[$cur]:-}; do queue+=("$p"); done
  done
  local hwm=0 sum=0 k v _u
  for p in "${all[@]}"; do
    while read -r k v _u; do
      case "$k" in
        VmHWM:) [ "$v" -gt "$hwm" ] && hwm=$v ;;
        VmRSS:) sum=$((sum+v)) ;;
      esac
    done 2>/dev/null < "/proc/$p/status"
  done
  echo "$hwm $sum"
}

# ---------- one case ----------
# run_case <file> <title> <model_call 0|1> <outer_s> <argv...>   (argv starts with agy)
run_case() {
  local file="$1" title="$2" mc="$3" outer="$4"; shift 4
  if [ "$mc" = 1 ]; then
    if [ -n "$STOP_MODEL_CALLS" ]; then
      printf '# %s\nSKIPPED: %s\n' "$title" "$STOP_MODEL_CALLS" | redact | emit "$file"; return 0; fi
    if [ "$MODEL_CALLS" -ge "$MAX_CALLS" ]; then
      printf '# %s\nSKIPPED: model-call budget (%s) used up\n' "$title" "$MAX_CALLS" | redact | emit "$file"; return 0; fi
    MODEL_CALLS=$((MODEL_CALLS+1))
  fi
  local so="$RUN/out/$file.stdout" se="$RUN/out/$file.stderr" tv="$RUN/out/$file.time"
  : >"$so"; : >"$se"; : >"$tv"
  local before after rc t0 t1 wall peak method
  before=$(empty_state)
  local inner=(env -i "${ENVV[@]}" timeout -k 5 "$outer" "$@")
  local cmd=("${inner[@]}")
  if [ "$IO_MODE" = pty ]; then
    cmd=(script -qec "$(printf '%q ' "${inner[@]}")" /dev/null)
  fi
  t0=$(date +%s.%N)
  if [ -x /usr/bin/time ]; then
    ( cd "$EMPTY" && exec /usr/bin/time -v -o "$tv" "${cmd[@]}" ) </dev/null >"$so" 2>"$se"
    rc=$?
    t1=$(date +%s.%N)
    peak=$(sed -n 's/.*Maximum resident set size (kbytes): *//p' "$tv")
    method="/usr/bin/time -v (Maximum resident set size of the largest process)"
    [ -z "$peak" ] && { peak=UNMEASURED; method="time -v gave no value"; }
  else
    ( cd "$EMPTY" && exec "${cmd[@]}" ) </dev/null >"$so" 2>"$se" &
    local pid=$! h s ph=0 ps=0 n=0
    while kill -0 "$pid" 2>/dev/null; do
      read -r h s < <(tree_sample "$pid")
      [ "${h:-0}" -gt "$ph" ] && ph=$h; [ "${s:-0}" -gt "$ps" ] && ps=$s; n=$((n+1))
      sleep 0.2
    done
    wait "$pid"; rc=$?
    t1=$(date +%s.%N)
    if [ "$ph" -gt 0 ]; then peak="$ph"; method="VmHWM sampling of /proc/<pid>/status every 0.2 s over the process tree ($n samples; max per-process VmHWM; max tree VmRSS sum ${ps} kB)"
    else peak=UNMEASURED; method="process exited before the first /proc sample"; fi
  fi
  after=$(empty_state)
  wall=$(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.3f", b-a}')
  {
    echo "# agy O2 capture: $title"
    echo "command: $(printf '%q ' "$@")"
    echo "wrapper: env -i <allow-list: PATH HOME LANG LC_ALL TZ TERM NO_COLOR TMPDIR AGY_CLI_DISABLE_AUTO_UPDATE> timeout -k 5 $outer"
    echo "io_mode: $IO_MODE (stdin /dev/null$( [ "$IO_MODE" = pty ] && echo '; util-linux script PTY, stderr merged into stdout'))"
    echo "cwd: ~/ai-probe/empty  empty_before: $before  empty_after: $after"
    echo "model_call: $( [ "$mc" = 1 ] && echo "counted ($MODEL_CALLS of $MAX_CALLS)" || echo no)"
    echo "exit_code: $rc$( [ "$rc" = 124 ] && echo ' (outer timeout fired)')"
    echo "wall_time_s: $wall"
    echo "peak_rss_kb: $peak"
    echo "peak_rss_method: $method"
    echo "----- STDOUT ($(wc -c <"$so") bytes) -----"; cat "$so"; echo
    echo "----- STDERR ($(wc -c <"$se") bytes) -----"; cat "$se"; echo
    if [ -s "$tv" ]; then echo "----- /usr/bin/time -v -----"; cat "$tv"; fi
  } | redact | emit "$file"
  LAST_RC=$rc; LAST_SO="$so"; LAST_SE="$se"
  case "$after" in yes) ;; *) STOP_MODEL_CALLS="empty dir no longer empty after $file";; esac
}

# ---------- 00: environment facts (no model call, no config write) ----------
{
  echo "# agy O2 capture: environment"
  echo "date_utc: $(date -u +%FT%TZ)"
  echo "host: $(uname -srm)  debian: $(cat /etc/debian_version 2>/dev/null)"
  echo "user: $(id -un)"
  echo "agy_path: ${AGY_BIN:-NOT FOUND}"
  [ -n "$AGY_BIN" ] && echo "agy_realpath: $(readlink -f "$AGY_BIN")"
  [ -n "$AGY_BIN" ] && echo "agy_sha256: $(sha256sum "$(readlink -f "$AGY_BIN")" | cut -d' ' -f1)"
  [ -n "$AGY_BIN" ] && echo "agy_file_type: $(head -c 4 "$(readlink -f "$AGY_BIN")" | od -An -c | tr -s ' ')"
  echo "usr_bin_time: $( [ -x /usr/bin/time ] && echo present || echo absent)"
  echo "script(1): $(command -v script || echo absent)  setpriv: $(command -v setpriv || echo absent)  prlimit: $(command -v prlimit || echo absent)  perl: $(command -v perl || echo absent)"
  echo "empty_dir_empty: $(empty_state)"
  echo "forbidden env NAMES present after sourcing env.sh (values never printed):"
  fb=$(env | cut -d= -f1 | grep -E '(_API_KEY|_AUTH_TOKEN|_OAUTH_TOKEN)$|^(ANTHROPIC_|OPENAI_|CLAUDE_CODE_USE_|XDG_|TRADER_VAULT_KEY)|^(GEMINI_API_KEY|GOOGLE_API_KEY|GOOGLE_APPLICATION_CREDENTIALS|GH_TOKEN|GITHUB_TOKEN|COPILOT_GITHUB_TOKEN|HTTP_PROXY|HTTPS_PROXY|ALL_PROXY|NODE_OPTIONS|LD_PRELOAD|LD_LIBRARY_PATH|PYTHONPATH|SSH_AUTH_SOCK|DISPLAY|DBUS_SESSION_BUS_ADDRESS)$')
  if [ -n "$fb" ]; then printf '%s\n' "$fb" | sed 's/^/  /'; else echo "  none"; fi
  echo "(the child env is built with env -i from the allow-list, so none of these reach agy)"
  echo "settings.json keys from PLAN 5.2 (read-only check; this capture does NOT merge-write settings):"
  for f in "$HOME/.gemini/antigravity-cli/settings.json" "$HOME/.gemini/settings.json"; do
    if [ -f "$f" ]; then
      echo "  $f:"
      kv=$(grep -oE '"(enableTelemetry|toolPermission|useG1Credits)"[[:space:]]*:[[:space:]]*("[^"]*"|true|false)' "$f")
      if [ -n "$kv" ]; then printf '%s\n' "$kv" | sed 's/^/    /'; else echo "    none of the three keys set"; fi
    else echo "  $f: absent"; fi
  done
} 2>&1 | redact | emit 00-environment.txt

if grep -qsE '"useG1Credits"[[:space:]]*:[[:space:]]*true' "$HOME/.gemini/antigravity-cli/settings.json" "$HOME/.gemini/settings.json"; then
  STOP_MODEL_CALLS="useG1Credits is true in settings.json (calls could spend paid credits); not changed by this capture"
fi
[ -z "$AGY_BIN" ] && { echo "agy not on PATH" | emit 99-abort.txt; exit 0; }

# schemas live in $RUN/in, never in the empty cwd
printf '%s\n' '{"type":"object","properties":{"ok":{"type":"boolean"},"n":{"type":"integer"}},"required":["ok","n"],"additionalProperties":false}' >"$RUN/in/schema.json"
printf '%s\n' '{"type":"object","properties":{"ok":{"type":"boolean"},"n":{"type":"integer","minimum":100,"maximum":200}},"required":["ok","n"],"additionalProperties":false}' >"$RUN/in/schema_unsat.json"
{ echo "# schemas used (written to <run>/in/, outside the empty cwd)"; echo "schema.json:"; cat "$RUN/in/schema.json"; echo "schema_unsat.json:"; cat "$RUN/in/schema_unsat.json"; } | emit 00-schemas.txt

MODEL_ARGS=()
[ -n "${AGY_MODEL:-}" ] && MODEL_ARGS=(--model "$AGY_MODEL")

# ---------- case 5: version (no model call) ----------
run_case 05-version.txt "case 5: version command" 0 "$OUTER_LOCAL" agy --version

# ---------- case 1: status command (agy documents none; capture --help to look for one) ----------
run_case 01-status.txt "case 1: status/auth-status (none documented for agy; --help captured to check)" 0 "$OUTER_LOCAL" agy --help
{
  echo "# help-text check for PLAN 5.2 production flags and any status/auth subcommand"
  for fl in -p --output-format --json-schema --print-timeout --model --sandbox; do
    if grep -qE -- "(^|[[:space:],])$fl([[:space:]=,]|$)" "$LAST_SO" "$LAST_SE"; then echo "flag $fl: listed in --help"; else echo "flag $fl: NOT listed in --help"; fi
  done
  echo "lines mentioning status/auth/login/logout/whoami/account/models:"
  hl=$(grep -hiE 'status|auth|login|logout|whoami|account|models?' "$LAST_SO" "$LAST_SE")
  if [ -n "$hl" ]; then printf '%s\n' "$hl" | sed 's/^/  /'; else echo "  none"; fi
} | redact | emit 01-help-flag-check.txt

# ---------- case 2: success call with production flags + 2-field schema ----------
P2='Reply with a JSON object only. Set ok to true and set n to the integer 7. Do not use any tools.'
run_case 02-success.txt "case 2: success call, production flags, schema {ok:boolean,n:integer}" 1 "$OUTER_MODEL" \
  agy -p "$P2" --output-format json --json-schema "$RUN/in/schema.json" "${MODEL_ARGS[@]}" --print-timeout "$PRINT_TIMEOUT"
# stop if a production flag was rejected (do not burn the budget)
if grep -qiE 'unknown (flag|option)|flag provided but not defined|unrecognized (argument|option)|invalid (flag|option)' "$LAST_SE" "$LAST_SO"; then
  STOP_MODEL_CALLS="case 2 shows a production flag was rejected; see 02-success.txt"
fi
# no-TTY hang (THIRD-PARTY issue 318): retry once under a PTY
if [ -z "$STOP_MODEL_CALLS" ] && [ "$LAST_RC" = 124 ] && [ ! -s "$LAST_SO" ] && command -v script >/dev/null 2>&1; then
  IO_MODE=pty
  run_case 02b-success-pty.txt "case 2b: same as case 2 under a PTY (case 2 timed out with no stdout)" 1 "$OUTER_MODEL" \
    agy -p "$P2" --output-format json --json-schema "$RUN/in/schema.json" "${MODEL_ARGS[@]}" --print-timeout "$PRINT_TIMEOUT"
  [ "$LAST_RC" = 124 ] && IO_MODE=pipe
fi

# ---------- case 3: schema the prompt cannot satisfy ----------
P3='Reply with a JSON object only. Set ok to true and set n to exactly the integer 7; never use any other number. Do not use any tools.'
run_case 03-schema-unsatisfiable.txt "case 3: prompt demands n=7, schema requires 100<=n<=200" 1 "$OUTER_MODEL" \
  agy -p "$P3" --output-format json --json-schema "$RUN/in/schema_unsat.json" "${MODEL_ARGS[@]}" --print-timeout "$PRINT_TIMEOUT"

# ---------- case 4: invalid flag (counted as a model call in case the CLI ignores it) ----------
run_case 04-invalid-flag.txt "case 4: invalid flag --o2-no-such-flag" 1 "$OUTER_MODEL" \
  agy --o2-no-such-flag -p 'Reply with the word ok.' --output-format json --print-timeout "$PRINT_TIMEOUT"

{ echo "model_calls_used: $MODEL_CALLS of $MAX_CALLS"; echo "final_io_mode: $IO_MODE"; echo "stop_reason: ${STOP_MODEL_CALLS:-none}"; echo "empty_dir_empty_at_end: $(empty_state)"; } | redact | emit 00-summary.txt
