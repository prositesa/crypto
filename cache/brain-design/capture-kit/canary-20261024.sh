#!/usr/bin/env bash
# provider canaries 2026-10-24 (brain plan O2/B6; ai-tools ai-probe verdicts).
# One minimal headless call per signed-in provider, from the empty dir, with the runbook's exact
# probe argv. Writes stay under ~/ai-probe/runs/<UTC>/; only redacted tails are printed.
# codex is skipped: proven by capture case2 today (a real schema-valid answer).
set -u
umask 077
BASE=$HOME/ai-probe
EMPTY=$BASE/empty
RUN=$BASE/runs/$(date -u +%Y%m%dT%H%M%SZ)-canary
mkdir -p "$RUN"
chmod 700 "$RUN"
N=$(($(od -An -N2 -tu2 /dev/urandom | tr -d ' ') % 9000 + 1000))
PROMPT="Reply with only a JSON object that has exactly two keys: \"ok\" with the boolean value true, and \"n\" with the integer $N. Do not use any tool and do not read or write files. No other text."
SCHEMA='{"type":"object","properties":{"ok":{"type":"boolean"},"n":{"type":"integer"}},"required":["ok","n"],"additionalProperties":false}'

BASEENV="PATH=$HOME/.local/bin:/usr/bin:/bin HOME=$HOME LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC TERM=dumb NO_COLOR=1 TMPDIR=$RUN/tmp"
mkdir -p "$RUN/tmp"

redact() {  # redact <file>: emails, JWT-ish, key-ish, account ids, long token runs
  sed -E \
    -e 's/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<redacted:email>/g' \
    -e 's/eyJ[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+){0,2}/<redacted:jwt>/g' \
    -e 's/\b(sk|rk|pk)-[A-Za-z0-9_-]{8,}/<redacted:key>/g' \
    -e 's/\b(gh[opsu]_|xai-)[A-Za-z0-9_-]{8,}/<redacted:key>/g' \
    -e 's/(account|org|workspace|user)[_-]?id["'"'"' :=]+[A-Za-z0-9_-]{6,}/\1_id=<redacted>/gi' \
    -e 's/([?&][A-Za-z0-9_.-]+=)[^&"'"'"' <>]+/\1<redacted:query>/g' \
    "$1" | head -c 900
}

canary() {  # name timeout outfile -- command...
  name=$1; secs=$2; out=$RUN/$name.out; err=$RUN/$name.err; shift 2
  t0=$(date +%s)
  timeout -k 5 "$secs" "$@" </dev/null >"$out" 2>"$err"
  rc=$?
  wall=$(( $(date +%s) - t0 ))
  verdict=FAIL
  if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ] || [ "$rc" -eq 143 ]; then verdict=TIMEOUT; fi
  if [ "$rc" -eq 0 ]; then
    if grep -Eq '"ok":[[:space:]]*true' "$out" && grep -Eq '"n":[[:space:]]*'"$N"'([^0-9]|$)' "$out"; then
      verdict=PASS
    fi
  fi
  # tool-use and sign-in indicators override
  if grep -Eq 'tool_use|"tool_calls"|"type":"command_execution"|"type":"file_change"' "$out"; then
    verdict=TOOLUSE
  fi
  if grep -Eiq 'not logged in|login required|unauthorized|401|sign.?in|authentication' "$out" "$err"; then
    [ "$verdict" = PASS ] || verdict="SIGN-IN?"
  fi
  echo "===== $name: $verdict (exit $rc, ${wall}s, out $(stat -c %s "$out")B, err $(stat -c %s "$err")B)"
  echo "--- ${name} out tail (redacted):"; redact "$out"; echo
  echo "--- ${name} err tail (redacted):"; redact "$err"; echo
}

canary claude 170 env -i $BASEENV DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  claude -p "$PROMPT" --output-format stream-json --verbose --tools '' \
  --strict-mcp-config --permission-mode dontAsk --no-session-persistence
canary agy 170 env -i $BASEENV AGY_CLI_DISABLE_AUTO_UPDATE=true \
  agy -p "$PROMPT" --output-format json --print-timeout 2m
canary grok 170 env -i $BASEENV GROK_MEMORY=0 \
  grok --no-auto-update --cwd "$EMPTY" -p "$PROMPT" --json-schema "$SCHEMA" --output-format json \
  --max-turns 1 --disable-web-search --no-subagents --no-plan \
  --disallowed-tools 'run_terminal_cmd,read_file,grep,list_dir,search_replace,write_file,web_search,web_fetch,Agent'
canary copilot 170 env -i $BASEENV \
  copilot -p "$PROMPT" --output-format=json --no-ask-user --no-auto-update \
  --no-custom-instructions --disable-builtin-mcps --deny-tool=shell --deny-tool=write \
  --deny-tool=read --deny-tool=url --deny-tool=memory --log-level=error
canary kimi 170 env -i $BASEENV \
  kimi -p "$PROMPT" --output-format stream-json
echo "run dir (raw, stays on router): $RUN"
