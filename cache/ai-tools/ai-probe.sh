#!/usr/bin/env bash
# ai-probe.sh: proves that each signed-in official AI tool answers HEADLESS with JSON, run as
# trader in an EMPTY directory, with no tools, no API key and an outer timeout.
#   bash ai-probe.sh --status          no model call, no quota: versions, sign-in files, settings
#   bash ai-probe.sh claude agy ...    one short model call per named tool
#   bash ai-probe.sh all               every installed tool, in the user's order
# Verdicts: PASS (exit 0 and a JSON object {"ok": true, "n": <this run's number>}), QUOTA,
# SIGN-IN, TIMEOUT, CPU (exit 132), CRASH, FAIL. Anything but PASS counts as ABSTAIN for the
# program. Raw outputs stay in ~/ai-probe/runs/<time>/ (mode 700); tokens are never printed.
# A run whose output shows a tool call is always FAIL (TOOLUSE): Claude stream-json tool_use blocks,
# Codex items other than agent_message (and reasoning), Kimi tool_calls, dsh tool_call events.
# Mistral (vibe) and DeepSeek (dsh) are NOT approved: they are probed (and --status runs their
# --version) only when the user has decided for them and names them, e.g.
#   AI_USER_DECIDED="vibe" bash ai-probe.sh vibe
# Before every dsh call, 'dsh --profile headless --dump-config' must show every tool row disabled
# and no enabled row of unknown kind (the classifier install_dsh wrote); otherwise no call is made.
set -eu
set -o pipefail
umask 077
[ "$(id -un)" = trader ] || { echo "ai-probe: run as trader" >&2; exit 2; }
if [ -r "$HOME/.config/ai-tools/env.sh" ]; then
    # shellcheck disable=SC1091
    . "$HOME/.config/ai-tools/env.sh"
fi
# the tools live in ~/.local/bin, which a non-login SSH command does not have on PATH
PATH=$HOME/.local/bin:$PATH; export PATH
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN OPENAI_API_KEY CODEX_API_KEY \
    GEMINI_API_KEY GOOGLE_API_KEY GOOGLE_APPLICATION_CREDENTIALS XAI_API_KEY GH_TOKEN GITHUB_TOKEN \
    COPILOT_GITHUB_TOKEN MOONSHOT_API_KEY KIMI_API_KEY MISTRAL_API_KEY DEEPSEEK_API_KEY \
    DBUS_SESSION_BUS_ADDRESS

BASE=$HOME/ai-probe
EMPTY=$BASE/empty
OLLAMA_MODEL=${OLLAMA_MODEL:-qwen3.5:2b-q4_K_M}
mkdir -p "$EMPTY"
chmod 700 "$BASE" "$EMPTY"

# ---- --status: nothing is sent to any model ----------------------------------------------------
cred() { # NAME FILE...: mode and owner of each credential file, never its content
    c_name=$1
    shift
    c_found=
    for f in "$@"; do
        if [ -f "$f" ]; then
            c_found=yes
            c_mode=$(stat -c '%a %U' -- "$f")
            case ${c_mode%% *} in
                600 | 400) printf '%-8s credential %s (%s)\n' "$c_name" "$f" "$c_mode" ;;
                *) printf '%-8s credential %s (%s) WARNING: run chmod 600 on it\n' "$c_name" "$f" "$c_mode" ;;
            esac
        fi
    done
    if [ -z "$c_found" ]; then printf '%-8s credential: none (not signed in)\n' "$c_name"; fi
}
setting() { # NAME FILE ERE
    if [ -f "$2" ] && grep -Eq -- "$3" "$2"; then
        printf '%-8s setting ok: %s in %s\n' "$1" "$3" "$2"
    else
        printf '%-8s setting MISSING: %s in %s\n' "$1" "$3" "$2"
    fi
}
status() {
    for m in /home/trader /data; do
        if awk -v m="$m" '$2 == m { f = 1 } END { exit !f }' /proc/self/mounts; then
            echo "mount    $m: persistent mount"
        else
            echo "mount    $m: NOT a mount"
        fi
    done
    for t in claude agy codex grok copilot kimi vibe dsh; do
        p=$(command -v "$t" || true)
        if [ -z "$p" ]; then printf '%-8s not installed\n' "$t"; continue; fi
        case $t in
            vibe | dsh)
                # not approved: not even --version runs unless the user named it
                if ! named "$t"; then printf '%-8s installed (not approved, not run): %s\n' "$t" "$p"; continue; fi ;;
        esac
        set +e
        v=$(timeout -k 5 90 "$t" --version < /dev/null 2>&1 | tr '\n' ' ' | cut -c1-80)
        rc=$?
        set -e
        printf '%-8s %s -> %s | exit %s | %s\n' "$t" "$p" "$(readlink -f -- "$p")" "$rc" "$v"
    done
    if command -v claude > /dev/null; then
        set +e
        a=$(timeout -k 5 60 claude auth status < /dev/null 2> /dev/null)
        rc=$?
        set -e
        s=$(printf '%s' "$a" | python3 -I -c '
import json, sys
try:
    d = json.load(sys.stdin)
    print("loggedIn=%s authMethod=%s" % (d.get("loggedIn"), d.get("authMethod")))
except Exception:
    print("unparsed")')
        printf 'claude   auth status: exit %s, %s\n' "$rc" "$s"
    fi
    if command -v codex > /dev/null; then
        set +e
        timeout -k 5 60 codex login status < /dev/null > /dev/null 2>&1
        rc=$?
        set -e
        printf 'codex    login status: exit %s (0 = signed in)\n' "$rc"
    fi
    cred claude "$HOME/.claude/.credentials.json"
    cred agy $(find "$HOME/.gemini/antigravity-cli" -maxdepth 1 -type f -iname '*token*' 2> /dev/null || true)
    cred codex "$HOME/.codex/auth.json"
    cred grok "$HOME/.grok/auth.json"
    cred copilot "$HOME/.copilot/config.json"
    cred kimi $(find "$HOME/.kimi-code/credentials" -maxdepth 1 -type f -name '*.json' 2> /dev/null || true)
    cred vibe "$HOME/.vibe/.env"
    cred dsh "$HOME/.dsh/.credentials.yaml"
    setting claude "$HOME/.claude/settings.json" '"DISABLE_UPDATES": *"1"'
    setting agy "$HOME/.gemini/antigravity-cli/settings.json" '"enableTelemetry": *false'
    setting agy "$HOME/.local/bin/agy" '^AGY_CLI_DISABLE_AUTO_UPDATE=true; export AGY_CLI_DISABLE_AUTO_UPDATE$'
    setting copilot "$HOME/.copilot/settings.json" '"autoUpdate": *false'
    setting codex "$HOME/.codex/config.toml" '^check_for_update_on_startup *= *false'
    setting grok "$HOME/.grok/config.toml" '^auto_update *= *false'
    setting kimi "$HOME/.kimi-code/tui.toml" '^auto_install *= *false'
    setting vibe "$HOME/.vibe/config.toml" '^enable_update_checks *= *false'
    setting dsh "$HOME/.dsh/cordis.patch.yml" 'session-log-deepseek'
    setting env "$HOME/.config/ai-tools/env.sh" 'COPILOT_AUTO_UPDATE=false'
    if curl --silent --max-time 3 -o /dev/null http://127.0.0.1:11434/api/version; then
        echo "ollama   server up; models: $(curl --silent --max-time 5 http://127.0.0.1:11434/api/tags \
            | python3 -I -c 'import json, sys; print(" ".join(sorted(m["name"] for m in json.load(sys.stdin)["models"])))')"
    else
        echo "ollama   server not running (start it with ~/.config/ai-tools/start-ollama.sh)"
    fi
    if curl --silent --max-time 3 -o /dev/null http://127.0.0.1:9931/health; then
        echo "llama    server up"
    else
        echo "llama    server not running"
    fi
}

# ---- model calls ----------------------------------------------------------------------------------
RUN=$BASE/runs/$(date -u +%Y%m%dT%H%M%SZ)
N=$(($(od -An -N2 -tu2 /dev/urandom | tr -d ' ') % 9000 + 1000))
PROMPT="Reply with only a JSON object that has exactly two keys: \"ok\" with the boolean value true, and \"n\" with the integer $N. Do not use any tool and do not read or write files. No other text."
SCHEMA='{"type":"object","properties":{"ok":{"type":"boolean"},"n":{"type":"integer"}},"required":["ok","n"],"additionalProperties":false}'

# validate NAME FILE...: PASS when a JSON document (whole file or one JSON line) holds the answer
# object, or a string that parses to it; Claude's is_error and Antigravity's status are honoured.
# Exit 5 (TOOLUSE) when the output shows a tool call, whatever else it holds: Claude tool_use blocks,
# Codex items other than agent_message and reasoning, Kimi tool_calls, dsh tool_call/tool_result.
validate() {
    python3 -I - "$N" "$@" << 'PY'
import json, re, sys
n, name, files = int(sys.argv[1]), sys.argv[2], sys.argv[3:]
docs = []
for path in files:
    try:
        raw = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        continue
    try:
        docs.append(json.loads(raw))
        continue
    except ValueError:
        pass
    for line in raw.splitlines():
        line = line.strip()
        if line[:1] in "{[":
            try:
                docs.append(json.loads(line))
            except ValueError:
                pass
def walk(o):
    yield o
    if isinstance(o, dict):
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)
def is_answer(o):
    return (isinstance(o, dict) and o.get("ok") is True and type(o.get("n")) is int
            and o.get("n") == n)
fence = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")
# Codex: any item type but these is a tool (command_execution, file_change, mcp_tool_call, web_search,
# todo_list, ...); reasoning items are the model's own summary, not a tool. An "error" item is a
# notice from the CLI itself, not a tool call: 0.162.1 always emits one saying Code Mode is
# unavailable (its host binary is not installed, so code mode fails closed, which is what we want).
CODEX_ITEMS_OK = ("agent_message", "reasoning", "error")
errors, answered, tools, result_seen = [], False, [], False
for d in docs:
    if isinstance(d, dict):
        if name == "claude" and d.get("type") == "result":
            result_seen = True
            if d.get("is_error") is not False:
                errors.append("is_error=%s: %s" % (d.get("is_error"), str(d.get("result", ""))[:200]))
        if name == "agy" and d.get("status") != "SUCCESS":
            errors.append("status %s: %s" % (d.get("status"), str(d.get("error", ""))[:200]))
        if name == "codex" and isinstance(d.get("item"), dict):
            it = d["item"].get("type", d["item"].get("item_type"))
            if it not in CODEX_ITEMS_OK:
                tools.append("codex item type %s" % it)
    for o in walk(d):
        if isinstance(o, dict):
            t = o.get("type")
            if name == "claude" and isinstance(t, str) and t.endswith("tool_use"):
                tools.append("claude %s %s" % (t, o.get("name")))
            if name == "kimi" and (o.get("tool_calls") or o.get("role") == "tool"):
                tools.append("kimi tool_calls")
            if name == "dsh":
                kinds = [v for v in (t, o.get("event"), o.get("kind")) if isinstance(v, str)]
                if "tool_call" in kinds or "tool_result" in kinds:
                    tools.append("dsh %s event" % "/".join(kinds))
            # Claude's errors come only from its type=result event (is_error above): a transient
            # stream-json event such as an api_retry with an error key must not fail a good run
            if name != "claude":
                e = o.get("error")
                if o.get("type") in ("error", "turn.failed") or (isinstance(e, (str, dict)) and e):
                    errors.append(str(o.get("message") or o.get("error"))[:200])
            if is_answer(o):
                answered = True
        elif isinstance(o, str):
            t = fence.sub("", o.strip())
            if t[:1] == "{":
                try:
                    if is_answer(json.loads(t)):
                        answered = True
                except ValueError:
                    pass
if not docs:
    print("NOJSON no JSON document in the output")
    sys.exit(3)
if tools:
    more = " (+%d more)" % (len(tools) - 1) if len(tools) > 1 else ""
    print("TOOLUSE the output shows a tool call: %s%s" % (tools[0], more))
    sys.exit(5)
if name == "claude" and not result_seen:
    errors.append("no result event in the stream-json output")
if answered and not (name in ("claude", "agy") and errors):
    print("PASS" + (" (error events seen: %s)" % errors[0] if errors else ""))
    sys.exit(0)
print("NOANSWER " + (errors[0] if errors else "no answer object with this run's n"))
sys.exit(4)
PY
}

# run NAME SECONDS EXTRA-FILE COMMAND...: one call from inside the empty directory
run() {
    r_name=$1 r_secs=$2 r_extra=$3
    shift 3
    if [ -n "$(find "$EMPTY" -mindepth 1 -print -quit)" ]; then
        printf '%-8s REFUSED  %s is not empty: move its files away first\n' "$r_name" "$EMPTY"
        return 0
    fi
    mkdir -p "$RUN"
    r_out=$RUN/$r_name.out r_err=$RUN/$r_name.err
    r_t0=$(date +%s)
    set +e
    (cd "$EMPTY" && exec timeout -k 10 "$r_secs" "$@" < /dev/null > "$r_out" 2> "$r_err")
    r_rc=$?
    set -e
    r_dt=$(($(date +%s) - r_t0))
    set +e
    r_val=$(validate "$r_name" "$r_out" ${r_extra:+"$r_extra"})
    r_vrc=$?
    set -e
    case $r_rc in
        0) if [ "$r_vrc" -eq 0 ]; then r_verdict=PASS; else r_verdict=FAIL; fi ;;
        124 | 137) r_verdict=TIMEOUT ;;
        132) r_verdict=CPU ;;
        134 | 139) r_verdict=CRASH ;;
        *) r_verdict=FAIL ;;
    esac
    if [ "$r_vrc" -eq 5 ]; then
        r_verdict=FAIL # the output shows a tool call: never PASS, QUOTA or SIGN-IN
    elif [ "$r_verdict" = FAIL ]; then
        if grep -Eiq "hit your (session|weekly|usage) limit|usage limit|quota|rate limit|status 402|insufficient balance|ACCOUNT_QUOTA|run out of credits|credit" "$r_out" "$r_err"; then
            r_verdict=QUOTA
        elif grep -Eiq "not logged in|login expired|please run /login|authentication|unauthori[sz]ed|sign[ -]?in|log in again|ACCOUNT_SIGN_IN_REQUIRED|ACCOUNT_TOKEN_INVALID|could not be refreshed|access denied" "$r_out" "$r_err"; then
            r_verdict=SIGN-IN
        fi
    fi
    printf '%-8s %-8s exit=%s %ss %s\n' "$r_name" "$r_verdict" "$r_rc" "$r_dt" "$r_val"
    if [ "$r_verdict" != PASS ]; then
        tail -n 3 "$r_err" | cut -c1-300 | sed 's/^/         stderr: /'
    fi
    if [ -n "$(find "$EMPTY" -mindepth 1 -print -quit)" ]; then
        printf '%-8s WARNING  the tool wrote into %s: a tool was NOT disabled\n' "$r_name" "$EMPTY"
    fi
}

probe_claude() {
    set +e
    timeout -k 5 60 claude auth status < /dev/null > /dev/null 2>&1
    a=$?
    set -e
    if [ "$a" -ne 0 ]; then printf 'claude   SIGN-IN  claude auth status exit %s\n' "$a"; return 0; fi
    run claude 180 "" claude -p "$PROMPT" --output-format stream-json --verbose --tools '' \
        --strict-mcp-config --permission-mode dontAsk --no-session-persistence
}
probe_agy() {
    run agy 170 "" env -u DBUS_SESSION_BUS_ADDRESS AGY_CLI_DISABLE_AUTO_UPDATE=true \
        agy -p "$PROMPT" --output-format json --print-timeout 2m
}
probe_codex() {
    set +e
    timeout -k 5 60 codex login status < /dev/null > /dev/null 2>&1
    a=$?
    set -e
    if [ "$a" -ne 0 ]; then printf 'codex    SIGN-IN  codex login status exit %s\n' "$a"; return 0; fi
    mkdir -p "$RUN"
    printf '%s' "$SCHEMA" > "$RUN/codex.schema.json"
    run codex 240 "$RUN/codex.last.json" codex exec --json --ephemeral --skip-git-repo-check \
        --sandbox read-only -C "$EMPTY" -c features.shell_tool=false -c features.unified_exec=false \
        -c web_search=disabled -c check_for_update_on_startup=false -c analytics.enabled=false \
        --output-schema "$RUN/codex.schema.json" -o "$RUN/codex.last.json" "$PROMPT"
}
probe_grok() {
    run grok 180 "" grok --no-auto-update --cwd "$EMPTY" -p "$PROMPT" --json-schema "$SCHEMA" \
        --output-format json --max-turns 1 --disable-web-search --no-subagents --no-plan \
        --disallowed-tools 'run_terminal_cmd,read_file,grep,list_dir,search_replace,write_file,web_search,web_fetch,Agent'
}
probe_copilot() {
    run copilot 180 "" copilot -p "$PROMPT" --output-format=json --no-ask-user --no-auto-update \
        --no-custom-instructions --disable-builtin-mcps --deny-tool=shell --deny-tool=write \
        --deny-tool=read --deny-tool=url --deny-tool=memory --log-level=error
}
probe_kimi() {
    run kimi 180 "" kimi -p "$PROMPT" --output-format stream-json
}
# named NAME: true when the user named NAME in AI_USER_DECIDED
named() {
    case " ${AI_USER_DECIDED:-} " in
        *" $1 "*) return 0 ;;
    esac
    return 1
}
# decided NAME WHY: Mistral (vibe) and DeepSeek (dsh) are NOT approved; no call is made to them unless
# the user has decided for the provider and names it in AI_USER_DECIDED
decided() {
    if named "$1"; then return 0; fi
    printf '%-8s REFUSED  not approved: %s; only if the user decides for it: AI_USER_DECIDED=%s\n' "$1" "$2" "$1"
    return 1
}
probe_vibe() {
    decided vibe "its sign-in stores an auto-generated Mistral API key and the user refuses API keys" || return 0
    mkdir -p "$RUN/vibe-out"
    run vibe 200 "$RUN/vibe-out/export.json" vibe --prompt "$PROMPT" --output json --max-turns 1 \
        --max-tokens 20000 --time-limit 150 --disabled-tools 're:.*' --output-dir "$RUN/vibe-out"
}
probe_dsh() {
    decided dsh "prepaid balance, PRC data storage, alpha tool, root sign-in step and the tool-isolation gap" || return 0
    # Before any prompt reaches the PRC-hosted model: the tool rows must still be off. The sign-in
    # (root sshd step, web UI), a hand edit or a dsh rerun can change ~/.dsh after install_dsh
    # checked it, and the TOOLUSE verdict comes only after a read or fetch has happened.
    d_cls=$HOME/.config/ai-tools/dsh-tool-rows.py
    if [ ! -f "$d_cls" ] || [ -L "$d_cls" ]; then
        printf 'dsh      REFUSED  %s is missing: rerun AI_USER_DECIDED=dsh bash install-ai-tools.sh dsh; no call made\n' "$d_cls"
        return 0
    fi
    if [ -n "$(find "$EMPTY" -mindepth 1 -print -quit)" ]; then
        printf 'dsh      REFUSED  %s is not empty: move its files away first\n' "$EMPTY"
        return 0
    fi
    mkdir -p "$RUN"
    set +e
    (cd "$EMPTY" && exec timeout -k 5 90 env DSH_PERMISSION_MODE=read-only \
        NODE_OPTIONS=--dns-result-order=ipv4first dsh --profile headless --dump-config \
        < /dev/null > "$RUN/dsh.dump" 2> "$RUN/dsh.dump.err")
    d_rc=$?
    d_rows=$(python3 -I "$d_cls" "$RUN/dsh.dump" "$HOME/.config/ai-tools/dsh-non-tool-rows.txt" 2> "$RUN/dsh.rows.err")
    d_crc=$?
    set -e
    if [ "$d_rc" -ne 0 ]; then
        printf 'dsh      REFUSED  dsh --dump-config failed (exit %s), so the tool rows cannot be checked; no call made\n' "$d_rc"
        return 0
    fi
    if [ "$d_crc" -ne 0 ]; then
        printf 'dsh      REFUSED  cannot read every row of dsh --dump-config: %s; no call made\n' \
            "$(tail -n 1 "$RUN/dsh.rows.err" | cut -c1-200)"
        return 0
    fi
    d_on=$(printf '%s\n' "$d_rows" | awk '$1 == "enabled" || $1 == "unsafe-id" { sub(/^[^ ]+ /, ""); printf " %s", $0 }')
    d_unk=$(printf '%s\n' "$d_rows" | awk '$1 == "unknown" { printf " %s", $2 }')
    if [ -n "$d_on" ] || [ -n "$d_unk" ]; then
        printf 'dsh      REFUSED  tool rows enabled:%s%s; no call made (see install-ai-tools.sh dsh)\n' \
            "${d_on:- none}" "${d_unk:+; rows of unknown kind enabled, to classify by hand:$d_unk}"
        return 0
    fi
    if ! printf '%s\n' "$d_rows" | awk '$1 == "disabled" { f = 1 } END { exit !f }'; then
        printf 'dsh      REFUSED  dsh --dump-config shows no tool row, so it cannot prove that the tools are off; no call made\n'
        return 0
    fi
    run dsh 300 "" env DSH_PERMISSION_MODE=read-only NODE_OPTIONS=--dns-result-order=ipv4first \
        dsh --profile headless --json "$PROMPT"
}
probe_ollama() {
    if ! curl --silent --max-time 3 -o /dev/null http://127.0.0.1:11434/api/version; then
        echo "ollama   DOWN     start it first: ~/.config/ai-tools/start-ollama.sh"
        return 0
    fi
    mkdir -p "$RUN"
    python3 -I -c '
import json, sys
print(json.dumps({"model": sys.argv[1], "prompt": sys.argv[2], "stream": False, "think": False,
                  "format": json.loads(sys.argv[3]), "keep_alive": "10m",
                  "options": {"num_ctx": 4096}}))' "$OLLAMA_MODEL" "$PROMPT" "$SCHEMA" > "$RUN/ollama.req.json"
    run ollama 900 "" curl --silent --show-error --max-time 880 http://127.0.0.1:11434/api/generate \
        -H 'Content-Type: application/json' --data-binary "@$RUN/ollama.req.json"
}
probe_llamacpp() {
    if ! curl --silent --max-time 3 -o /dev/null http://127.0.0.1:9931/health; then
        echo "llamacpp DOWN     start it first: ~/.config/ai-tools/start-llama.sh"
        return 0
    fi
    mkdir -p "$RUN"
    python3 -I -c '
import json, sys
print(json.dumps({"messages": [{"role": "user", "content": sys.argv[1]}], "max_tokens": 64,
                  "response_format": {"type": "json_schema", "schema": json.loads(sys.argv[2])}}))' \
        "$PROMPT" "$SCHEMA" > "$RUN/llama.req.json"
    run llamacpp 900 "" curl --silent --show-error --max-time 880 \
        http://127.0.0.1:9931/v1/chat/completions -H 'Content-Type: application/json' \
        --data-binary "@$RUN/llama.req.json"
}

[ "$#" -gt 0 ] || set -- --status
if [ "$1" = all ]; then
    set --
    for t in claude agy codex grok copilot kimi vibe dsh; do
        if command -v "$t" > /dev/null; then set -- "$@" "$t"; fi
    done
    set -- "$@" ollama
fi
for t in "$@"; do
    case $t in
        --status) status ;;
        claude | agy | codex | grok | copilot | kimi | vibe | dsh | ollama | llamacpp)
            if [ "$t" != ollama ] && [ "$t" != llamacpp ] && ! command -v "$t" > /dev/null; then
                printf '%-8s not installed\n' "$t"
            else
                "probe_$t"
            fi ;;
        *) echo "ai-probe: unknown name '$t'" >&2; exit 2 ;;
    esac
done
if [ -d "$RUN" ]; then echo "raw outputs: $RUN"; fi
