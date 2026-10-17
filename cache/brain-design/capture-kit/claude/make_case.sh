#!/usr/bin/env bash
# Build one self-contained case script (header + claude_lib.sh) on stdout. Usage: make_case.sh <case-id>
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
SCHEMA_OK='{"type":"object","properties":{"side":{"type":"string","enum":["LONG","SHORT","HOLD"]},"confidence":{"type":"number","minimum":0,"maximum":1}},"required":["side","confidence"],"additionalProperties":false}'
SCHEMA_BAD='{"type":"object","properties":{"n":{"type":"integer","minimum":10,"maximum":5}},"required":["n"],"additionalProperties":false}'
SYS='You are a test fixture. Answer only through the required JSON schema. Do not use any tool.'
PROD_FLAGS='--output-format stream-json --verbose --model sonnet --system-prompt-file "$SYSF" --tools "" --disallowedTools "mcp__*" --strict-mcp-config --settings '"'"'{"disableAllHooks":true,"disableClaudeAiConnectors":true}'"'"' --permission-mode dontAsk --permission-prompts none --no-session-persistence --disable-slash-commands --max-turns 2'
echo 'SYSF=$(mktemp /tmp/claude-sys.XXXXXX); trap "rm -f $SYSF" EXIT'
printf 'SYSTEM_TXT=%q\nprintf "%%s" "$SYSTEM_TXT" > "$SYSF"\n' "$SYS"
case "$1" in
  c05-version)        echo "CASE_ID=c05-version OUTER=30 STDIN_TXT='' ; ARGS=(--version)";;
  c01-status-in)      echo "CASE_ID=c01-status-in OUTER=30 STDIN_TXT='' ; ARGS=(auth status)";;
  c01b-status-out)    echo "CASE_ID=c01b-status-out OUTER=30 STDIN_TXT='' CFG_EMPTY=1 ; ARGS=(auth status)";;
  s01-schema-valid)   printf 'CASE_ID=s01-schema-valid OUTER=180 STDIN_TXT=%q ; ARGS=(-p --json-schema %q %s)\n' 'Test call. Reply with side HOLD and confidence 0.5.' "$SCHEMA_OK" "$PROD_FLAGS";;
  s02-schema-fail)    printf 'CASE_ID=s02-schema-fail OUTER=180 STDIN_TXT=%q ; ARGS=(-p --json-schema %q %s)\n' 'Test call. Reply with the integer n.' "$SCHEMA_BAD" "$PROD_FLAGS";;
  s10-signed-out)     printf 'CASE_ID=s10-signed-out OUTER=60 CFG_EMPTY=1 STDIN_TXT=%q ; ARGS=(-p --json-schema %q %s)\n' 'Test call. Reply with side HOLD and confidence 0.5.' "$SCHEMA_OK" "$PROD_FLAGS";;
  c04-invalid-flag)   echo "CASE_ID=c04-invalid-flag OUTER=30 STDIN_TXT='' ; ARGS=(-p --no-such-flag-o2)";;
  *) echo "unknown case $1" >&2; exit 2;;
esac
cat "$HERE/claude_lib.sh"
