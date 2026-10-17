#!/usr/bin/env bash
# install-ai-tools.sh: installs the official, unmodified AI command-line tools for the user
# "trader" on trader-vps (RouterOS container, Debian 13 aarch64). Run it as trader over SSH,
# ONE SECTION AT A TIME, in this order, signing in and probing between sections:
#   bash install-ai-tools.sh preflight   read-only checks, no download
#   bash install-ai-tools.sh claude      Anthropic Claude Code 2.1.292 (fill CLAUDE_KEY_SHA256 first)
#   bash install-ai-tools.sh agy         Google Antigravity CLI 1.3.5 (3 days old from 2026-10-17T00:04Z)
#   bash install-ai-tools.sh codex       OpenAI Codex CLI 0.162.1
#   bash install-ai-tools.sh grok        xAI Grok Build 1.0.52
#   bash install-ai-tools.sh copilot     GitHub Copilot CLI 1.0.95
#   bash install-ai-tools.sh kimi        Moonshot Kimi Code 2.1.1
#   bash install-ai-tools.sh vibe        Mistral Vibe 2.26.1 (NOT approved: needs AI_USER_DECIDED=vibe
#                                        and vibe-2.26.1.req.txt next to this script)
#   bash install-ai-tools.sh dsh         DeepSeek Harness 0.2.1-alpha.3 on Node v24.21.0
#                                        (3 days old from 2026-10-17T12:51Z; NOT approved: needs
#                                        AI_USER_DECIDED=dsh)
#   bash install-ai-tools.sh ollama      local model: Ollama 0.40.3 + qwen3.5:2b-q4_K_M (3.5 GB)
#   bash install-ai-tools.sh llamacpp    local model, only after an image adds libgomp1
# A young pin (agy, dsh) is installed before its date only when the user names it:
#   AI_ACCEPT_YOUNG="agy" bash install-ai-tools.sh agy
# Mistral (vibe) and DeepSeek (dsh) are NOT approved. Their sections refuse to run, and change
# nothing, unless the user has decided for that provider and names it:
#   AI_USER_DECIDED="vibe" bash install-ai-tools.sh vibe
# Everything lands under /home/trader (~/.local, ~/.config, ~/.cache) and /data, the npm and tmux
# temporary files included. Nothing needs root or sudo, nothing is written to the root file
# system, no API key is used, and automatic updates and telemetry are switched off in files under
# HOME before the first run. Every download is pinned by version. What is checked, and how:
#   release files (Claude, agy, Codex, Copilot, Kimi, Node, Ollama, llama.cpp, Gemma): size and the
#     vendor's SHA-256/SHA-512; the Claude manifest also by its signature (sqv, pinned key file);
#   Vibe: every wheel by its PyPI SHA-256 through a hash-pinned requirements file;
#   npm trees (grok, dsh): ONLY by the npm registry's own integrity field, read at install time,
#     limited by --before to versions at least 3 days old; their install scripts run as trader.
#     Grok's two packages are compared with GROK_INTEGRITY/GROK_ARM64_INTEGRITY once filled in;
#   the Ollama model: pulled by tag; its weights layer is checked by size and on-disk SHA-256, and
#     against OLLAMA_WEIGHTS_SHA256 once that is filled in.
set -eu
set -o pipefail
umask 077
export LC_ALL=C.UTF-8

say() { printf 'install-ai-tools: %s\n' "$*"; }
die() { printf 'install-ai-tools: ERROR: %s\n' "$*" >&2; exit 1; }

[ "$(id -un)" = trader ] && [ "$(id -u)" = 1000 ] || die "run as trader (uid 1000), not $(id -un)"
[ "$HOME" = /home/trader ] || die "HOME must be /home/trader (it is $HOME)"
[ "$(uname -m)" = aarch64 ] || die "this plan is for linux aarch64 only"
case $(getconf GNU_LIBC_VERSION 2>/dev/null || true) in
    glibc*) ;;
    *) die "glibc expected (Debian 13)" ;;
esac
KEY_VARS='ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN OPENAI_API_KEY CODEX_API_KEY
GEMINI_API_KEY GOOGLE_API_KEY GOOGLE_APPLICATION_CREDENTIALS XAI_API_KEY GH_TOKEN GITHUB_TOKEN
COPILOT_GITHUB_TOKEN MOONSHOT_API_KEY KIMI_API_KEY MISTRAL_API_KEY DEEPSEEK_API_KEY'
for v in $KEY_VARS; do
    if [ -n "${!v:-}" ]; then die "$v is set in the environment: remove it (no API keys)"; fi
done

BIN=$HOME/.local/bin
OPT=$HOME/.local/opt
CFG=$HOME/.config/ai-tools
ENVF=$CFG/env.sh
TMPROOT=$HOME/.cache/ai-install
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")" && pwd -P)
NOW=$(date -u +%s)
mkdir -p "$BIN" "$OPT"

# ---- pins (versions, URLs, sizes and checksums read on 2026-10-15) ---------------------------
CLAUDE_V=2.1.292
CLAUDE_BASE=https://downloads.claude.ai/claude-code-releases/$CLAUDE_V
CLAUDE_SHA256=24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0
CLAUDE_SIZE=250798072
# The release manifest is signed: manifest.json.sig is checked with sqv (Debian 13's apt depends on
# it) against the vendor's key file, which is pinned by its SHA-256.
CLAUDE_KEY_URL=https://downloads.claude.ai/keys/claude-code.asc
CLAUDE_KEY_FPR=31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE
# CLAUDE_KEY_SHA256 was measured on the laptop on 2026-10-15: 'gpg --show-keys claude-code.asc'
# showed rsa4096 2026-03-30 "Anthropic Claude Code Release Signing <security@anthropic.com>" with
# fingerprint 31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE (= $CLAUDE_KEY_FPR), 1688 bytes.
CLAUDE_KEY_SHA256=bd70a5e4a268002704024ceba7f8446024114e94f3f0bdd11c23a9e592be81c6

AGY_V=1.3.5
AGY_URL=https://storage.googleapis.com/antigravity-public/antigravity-cli/1.3.5-6164039479459840/linux-arm/cli_linux_arm64.tar.gz
AGY_SHA512=8b57ef509bdddf6ed02824ba8cdf44ec4bcefef91066e1215d5c39566181d10f7b93206545b97fa2683595a595e12311b10cd34c12cd58b3afed65d4a70ac4dd
AGY_SIZE=59259554
AGY_ELIGIBLE=2026-10-17T00:04:00Z

CODEX_V=0.162.1
CODEX_URL=https://github.com/openai/codex/releases/download/rust-v0.162.1/codex-aarch64-unknown-linux-musl.tar.gz
CODEX_SHA256=bf3ca2719f1143b1440fbd85c149379e696c782c50ad7991f8bfcec60b2600c1
CODEX_SIZE=103595962

GROK_V=1.0.52
# Optional pins of the npm registry's dist.integrity (sha512-...). Empty: npm's own integrity check
# against the registry is the only check, and install_grok prints the values with a WARNING. Fill
# them in from the laptop (metadata only): 'npm view @xai-official/grok@1.0.52 dist.integrity' and
# 'npm view @xai-official/grok-linux-arm64@1.0.52 dist.integrity'.
GROK_INTEGRITY=
GROK_ARM64_INTEGRITY=

COPILOT_V=1.0.95
COPILOT_BASE=https://github.com/github/copilot-cli/releases/download/v1.0.95
COPILOT_SHA256=4cae94d3abd15699d6a479103a9a39fb3c1dcd85a6ce191882f1902340f10f44
COPILOT_SIZE=115973697

KIMI_V=2.1.1
KIMI_URL=https://code.kimi.ai/kimi-code/binaries/2.1.1/kimi-code-linux-arm64.tar.gz
KIMI_TGZ_SIZE=65342666
KIMI_BIN_SHA256=8bcc0a2267a0ecb1ff48cad284f7e364528a01598f38d696ec1baa6b069a88c8
KIMI_BIN_SIZE=188484736

VIBE_V=2.26.1
VIBE_WHL=mistral_vibe-2.26.1-cp312-abi3-manylinux_2_28_aarch64.whl
VIBE_SHA256=896a432651b922b7e16f01e26b4fce55b4ebd7a5ca122cf82c1e9d6a8a849821
VIBE_SIZE=62310279

NODE24_V=v24.21.0
NODE24_URL=https://nodejs.org/dist/v24.21.0/node-v24.21.0-linux-arm64.tar.gz
NODE24_SHA256=724282c3b43aec998aa9527380465b45d229e021b58035f5f4f63095eabfe5d5
NODE24_SIZE=57824078
DSH_V=0.2.1-alpha.3
DSH_PUBLISHED=2026-10-14T12:51:00Z
DSH_ELIGIBLE=2026-10-17T12:51:00Z

OLLAMA_V=0.40.3
OLLAMA_URL=https://github.com/ollama/ollama/releases/download/v0.40.3/ollama-linux-arm64.tar.zst
OLLAMA_SHA256=5754700747a93ea14db88888f08072386d2da6fbf7dd75be19a684348b9f28b8
OLLAMA_SIZE=1558419074
OLLAMA_MODEL=qwen3.5:2b-q4_K_M
# The model is pulled by tag (tags can move). Its weights layer (mediaType
# application/vnd.ollama.image.model) must be OLLAMA_WEIGHTS_SIZE bytes (registry manifest read
# 2026-10-15). OLLAMA_WEIGHTS_SHA256 is optional and empty: then the digest is printed with a
# WARNING. Fill it in from the laptop: curl -s -H 'Accept: application/vnd.docker.distribution.manifest.v2+json'
# https://registry.ollama.ai/v2/library/qwen3.5/manifests/2b-q4_K_M, and take the 64 hex digits of
# the digest of the layer whose size is 1274396992.
OLLAMA_WEIGHTS_SIZE=1274396992
OLLAMA_WEIGHTS_SHA256=

LLAMA_TAG=b11559
LLAMA_URL=https://github.com/ggml-org/llama.cpp/releases/download/b11559/llama-b11559-bin-ubuntu-arm64.tar.gz
LLAMA_SHA256=9a6d241056ae96ba72dda763b09a27eec38bbf005f25a5a9904ae2985bbc1f23
LLAMA_SIZE=13834968
GEMMA_FILE=gemma-4-E2B-it-Q4_0.gguf
GEMMA_URL=https://huggingface.co/ggml-org/gemma-4-E2B-it-GGUF/resolve/b4243c156154b6dca9324415f8c7ccc098b4aed1/gemma-4-E2B-it-Q4_0.gguf
GEMMA_SHA256=8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52
GEMMA_SIZE=2841481184

# ---- not approved by the user (the sections run only with AI_USER_DECIDED=<name>) -------------
VIBE_WHY="its browser sign-in creates an auto-generated Mistral API key and stores it in ~/.vibe/.env, and the user refuses API keys"
DSH_WHY="it needs a prepaid DeepSeek balance, stores data in the PRC, is an alpha developer-preview tool, needs a root sshd forwarding step for its sign-in, and its read and web tools can reach the other tools' sign-in files unless every tool row is disabled"

# ---- helpers ---------------------------------------------------------------------------------
W=
cleanup() { if [ -n "$W" ] && [ -d "$W" ]; then rm -rf -- "$W"; fi; W=; }
trap cleanup EXIT
newwork() { cleanup; mkdir -p "$TMPROOT"; W=$(mktemp -d "$TMPROOT/w.XXXXXX"); }

# fetch URL FILE: HTTPS only (redirects too), IPv4 (the container has no IPv6 route)
fetch() {
    say "download $1"
    curl --proto '=https' --proto-redir '=https' --tlsv1.2 --ipv4 --fail --location \
        --retry 3 --retry-delay 5 --connect-timeout 20 --silent --show-error -o "$2" "$1"
}
# check_file FILE SIZE ALGO HASH: SIZE or HASH "-" skips that check; ALGO is sha256 or sha512
check_file() {
    cf_what=
    if [ "$2" != - ]; then
        s=$(stat -c %s -- "$1")
        [ "$s" = "$2" ] || die "size of $1 is $s bytes, expected $2"
        cf_what=size
    fi
    if [ "$4" != - ]; then
        printf '%s  %s\n' "$4" "$1" | "${3}sum" --check --strict --quiet - \
            || die "$3 checksum mismatch for $1: refusing to install it"
        cf_what="${cf_what:+$cf_what and }$3"
    fi
    say "verified ${cf_what:-nothing} of $(basename -- "$1")"
}
# member ARCHIVE NAME: prints NAME or ./NAME when the gzip tar archive holds it
member() { tar -tzf "$1" | awk -v n="$2" '($0 == n || $0 == "./" n) && !f { print; f = 1 }'; }
regular() { [ -f "$1" ] && [ ! -L "$1" ] || die "$1 is missing or not a regular file"; }
need_space() { # BYTES PATH
    a=$(df -B1 --output=avail -- "$2" | tail -n 1 | tr -d ' ') || a=
    case $a in ''|*[!0-9]*) die "cannot read free space on $2";; esac
    [ "$a" -gt "$1" ] || die "not enough free space on $2: $a bytes free, $1 needed"
}
# eligible NAME INSTANT: the 3-day release-age rule (deps/release-policy.json), or the user's
# explicit acceptance of this young pin through AI_ACCEPT_YOUNG
eligible() {
    t=$(date -u -d "$2" +%s)
    if [ "$NOW" -ge "$t" ]; then return 0; fi
    case " ${AI_ACCEPT_YOUNG:-} " in
        *" $1 "*)
            say "WARNING: $1 is younger than 3 days (eligible at $2); installing because AI_ACCEPT_YOUNG names it"
            mkdir -p "$CFG"
            printf '%s %s young pin accepted by the user (eligible %s)\n' \
                "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2" >> "$CFG/young-pins.log"
            return 0 ;;
    esac
    die "$1: the pinned build is younger than the 3-day release-age rule until $2; wait, or rerun with AI_ACCEPT_YOUNG=$1 if the user accepts the young pin"
}
# decided NAME WHY: Mistral (vibe) and DeepSeek (dsh) are NOT approved; their sections run only when
# the user has decided for the provider and names it in AI_USER_DECIDED. Nothing is changed otherwise.
decided() {
    case " ${AI_USER_DECIDED:-} " in
        *" $1 "*)
            say "WARNING: $1 is not approved by default ($2); continuing because AI_USER_DECIDED names it"
            mkdir -p "$CFG"
            printf '%s %s installed after the user decided for it (AI_USER_DECIDED)\n' \
                "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" >> "$CFG/user-decisions.log"
            return 0 ;;
    esac
    die "$1 is NOT approved: $2. Nothing was downloaded or changed. Only if the user decides for it, rerun with AI_USER_DECIDED=$1"
}
# dsh_rows_py: prints the row classifier for 'dsh --profile headless --dump-config'. install_dsh
# writes it to ~/.config/ai-tools/dsh-tool-rows.py (mode 600); install_dsh and ai-probe.sh both run it.
dsh_rows_py() {
    cat << 'PY'
# dsh-tool-rows.py, written by install-ai-tools.sh; used by install-ai-tools.sh dsh and ai-probe.sh dsh.
# Usage: python3 -I dsh-tool-rows.py DUMP-FILE [NON-TOOL-LIST]
# Reads the output of 'dsh --profile headless --dump-config' (JSON, or YAML rows '- id: ...' with
# 'disabled: true') and prints one line per row id. It fails closed: every id is sorted into one of
# three classes, and a row that is neither a known tool nor a known non-tool is 'unknown'.
#   enabled <id>           a tool row that is on: file, web, shell, PowerShell, subagent, workflow,
#                          skill, schedule, jobs or MCP
#   disabled <id>          a tool row that is off
#   non-tool <id>          a known non-tool row: credentials, authorization, deepseek-account,
#                          agent-default-model, session-log-deepseek, fs-sandbox, llm-*, sandbox-*,
#                          or an id the user listed in NON-TOOL-LIST (one id per line) after checking
#                          by hand that it is not a tool; that list never overrides the tool rule
#   unknown <id>           any other row that is on: it may be a tool, so the callers refuse
#   unknown-disabled <id>  any other row that is off (harmless)
#   unsafe-id <json>       an id with unexpected characters: the callers refuse
# A row counts as off only when it, or a row it is nested in, says 'disabled: true'.
# Exit 3 when no row can be read, or when the dump holds more 'id' keys than rows were read
# (flow-style rows such as '- {id: tool-bash, disabled: false}' or any other form this reader
# does not understand), so an unread row causes a refusal instead of vanishing.
import json, re, sys
raw = open(sys.argv[1], encoding="utf-8", errors="replace").read()
user_non_tool = set()
if len(sys.argv) > 2:
    try:
        with open(sys.argv[2], encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if line:
                    user_non_tool.add(line)
    except FileNotFoundError:
        pass
WORDS = {"tool", "tools", "fs", "file", "files", "web", "fetch", "search", "browser", "editor",
         "shell", "bash", "powershell", "pwsh", "pty", "terminal", "subagent", "subagents", "spawn",
         "delegate", "workflow", "workflows", "skill", "skills", "schedule", "schedules", "scheduler",
         "cron", "job", "jobs", "mcp"}
INFRA = {"sandbox", "credential", "credentials", "authorization", "auth", "account", "llm", "model",
         "provider", "telemetry", "permission", "permissions", "approval"}
NON_TOOL = {"credentials", "authorization", "deepseek-account", "agent-default-model",
            "session-log-deepseek", "fs-sandbox"}
def is_tool(rid):
    t = set(re.split(r"[^a-z0-9]+", rid.lower()))
    return bool(t & WORDS) and ("tool" in t or "tools" in t or not t & INFRA)
def is_non_tool(rid):
    return rid in NON_TOOL or rid.startswith(("llm-", "sandbox-")) or rid in user_non_tool
rows = []
def from_json(o, off):
    if isinstance(o, dict):
        rid = o.get("id")
        if isinstance(rid, str):
            off = off or o.get("disabled") is True
            rows.append((rid, off))
        for v in o.values():
            from_json(v, off)
    elif isinstance(o, list):
        for v in o:
            from_json(v, off)
KV = re.compile(r"([A-Za-z0-9_.-]+)\s*:\s*(.*)$")
def value(v):
    return re.sub(r"\s+#.*$", "", v).strip().strip("'\"")
def from_yaml(text):
    items, opened = [], []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        ind = len(line) - len(line.lstrip(" "))
        while opened and ind <= opened[-1]["ind"]:
            opened.pop()
        if s == "-" or s.startswith("- "):
            rest = s[1:].lstrip()
            item = {"ind": ind, "key": ind + len(s) - len(rest), "id": None, "off": False,
                    "up": opened[-1] if opened else None}
            opened.append(item)
            items.append(item)
            line_key, text_kv = item["key"], rest
        elif opened:
            line_key, text_kv = ind, s
        else:
            continue
        cur = opened[-1]
        m = KV.match(text_kv)
        if m and line_key == cur["key"]:
            if m.group(1) == "id" and value(m.group(2)):
                cur["id"] = value(m.group(2))
            elif m.group(1) == "disabled" and value(m.group(2)).lower() in ("true", "yes", "on"):
                cur["off"] = True
    for it in items:
        if it["id"] is None:
            continue
        off, up = it["off"], it["up"]
        while up is not None and not off:
            off, up = up["off"], up["up"]
        rows.append((it["id"], off))
try:
    from_json(json.loads(raw), False)
except ValueError:
    from_yaml(raw)
if not rows:
    sys.stderr.write("dsh-tool-rows: no row with an id could be read\n")
    sys.exit(3)
ID_KEY = re.compile(r"(?<![A-Za-z0-9_])\"?id\"?\s*:")
keys = sum(len(ID_KEY.findall(line)) for line in raw.splitlines() if not line.lstrip().startswith("#"))
if keys > len(rows):
    sys.stderr.write("dsh-tool-rows: the dump holds %d 'id' keys but only %d rows were read "
                     "(flow-style or other unread rows)\n" % (keys, len(rows)))
    sys.exit(3)
on = {}
for rid, off in rows:
    on[rid] = on.get(rid, False) or not off
for rid in sorted(on):
    if not re.fullmatch(r"[A-Za-z0-9@/._:-]+", rid):
        print("unsafe-id " + json.dumps(rid))
    elif is_tool(rid):
        print(("enabled " if on[rid] else "disabled ") + rid)
    elif is_non_tool(rid):
        print("non-tool " + rid)
    else:
        print(("unknown " if on[rid] else "unknown-disabled ") + rid)
PY
}
# dsh_tool_rows DUMP-FILE: runs the installed classifier (see dsh_rows_py) with the user's list of
# rows checked by hand as non-tools, ~/.config/ai-tools/dsh-non-tool-rows.txt (optional)
dsh_tool_rows() {
    python3 -I "$CFG/dsh-tool-rows.py" "$1" "$CFG/dsh-non-tool-rows.txt"
}
# dsh_dump FILE: 'dsh --profile headless --dump-config' from a fresh empty directory, with the
# permission mode of the probe's call
dsh_dump() {
    mkdir -p "$W/cwd"
    (cd "$W/cwd" && DSH_PERMISSION_MODE=read-only "$BIN/dsh" --profile headless --dump-config < /dev/null) > "$1"
}
# npm_integrity SPEC PIN: compares the registry's dist.integrity of SPEC (metadata only, nothing is
# installed) with PIN; an empty PIN is reported with a WARNING (npm's own registry check only)
npm_integrity() {
    ni=$(TMPDIR=$W npm view --no-update-notifier "$1" dist.integrity) || die "npm view $1 failed"
    case $ni in
        sha512-?*) ;;
        *) die "npm view $1 printed '$ni' instead of a sha512 integrity: refusing" ;;
    esac
    if [ -z "$2" ]; then
        say "WARNING: no pinned integrity for $1, so only npm's own check against the registry applies: $ni"
    elif [ "$ni" = "$2" ]; then
        say "verified the registry integrity of $1 against the pin"
    else
        die "the registry integrity of $1 is '$ni', not the pinned '$2': refusing to install it"
    fi
}
# put_file PATH MODE < content: writes a NEW file atomically; an existing file is never overwritten
put_file() {
    if [ -e "$1" ] || [ -L "$1" ]; then
        cat > /dev/null
        say "kept the existing $1 (not overwritten)"
        return 0
    fi
    mkdir -p -- "$(dirname -- "$1")"
    pf_tmp=$(mktemp "$(dirname -- "$1")/.new.XXXXXX")
    cat > "$pf_tmp"
    chmod "$2" "$pf_tmp"
    mv -- "$pf_tmp" "$1"
    say "wrote $1"
}
# require FILE ERE: the setting must be present (also in a file that existed before)
require() { grep -Eq -- "$2" "$1" || die "$1 does not contain /$2/: add it by hand, then rerun"; }
# smoke NAME EXPECTED-VERSION COMMAND...: --version must run on this CPU and name the pin
smoke() {
    sm_name=$1 sm_want=$2
    shift 2
    set +e
    sm_out=$(timeout -k 5 90 "$@" --version < /dev/null 2>&1)
    sm_rc=$?
    set -e
    case $sm_rc in
        0) ;;
        132) die "$sm_name: Illegal instruction (exit 132): this build does not run on this CPU" ;;
        139) die "$sm_name: segmentation fault (exit 139)" ;;
        124 | 137) die "$sm_name: --version did not finish within 90 s" ;;
        *) die "$sm_name: --version failed with exit $sm_rc: $(printf '%s' "$sm_out" | tail -n 3)" ;;
    esac
    case $sm_out in
        *"$sm_want"*) say "$sm_name runs: $(printf '%s' "$sm_out" | tr '\n' ' ' | cut -c1-100)" ;;
        *) die "$sm_name: --version printed '$sm_out', expected $sm_want" ;;
    esac
}
# hook FILE append|prepend: sources env.sh from a shell start file, once
hook() {
    hk_line='if [ -r "$HOME/.config/ai-tools/env.sh" ]; then . "$HOME/.config/ai-tools/env.sh"; fi # ai-tools'
    if [ -f "$1" ] && grep -qF '# ai-tools' "$1"; then return 0; fi
    hk_tmp=$(mktemp "$HOME/.ai-tools-hook.XXXXXX")
    if [ "$2" = prepend ]; then
        printf '%s\n' "$hk_line" > "$hk_tmp"
        if [ -f "$1" ]; then cat -- "$1" >> "$hk_tmp"; fi
    else
        if [ -f "$1" ]; then cat -- "$1" > "$hk_tmp"; fi
        printf '%s\n' "$hk_line" >> "$hk_tmp"
    fi
    chmod 644 "$hk_tmp"
    mv -f -- "$hk_tmp" "$1"
    say "$1 now sources $ENVF"
}
# write_env: one file under HOME switches updates and telemetry off and removes API-key variables
write_env() {
    mkdir -p "$CFG"
    chmod 700 "$CFG"
    we_tmp=$(mktemp "$CFG/.env.XXXXXX")
    cat > "$we_tmp" <<'EOF'
# ~/.config/ai-tools/env.sh, written by install-ai-tools.sh and sourced by ~/.profile and ~/.bashrc:
# no automatic updates, no telemetry, no API keys and no D-Bus for the official AI command-line tools.
export DISABLE_AUTOUPDATER=1 DISABLE_UPDATES=1 DISABLE_TELEMETRY=1 DISABLE_ERROR_REPORTING=1
export DISABLE_FEEDBACK_COMMAND=1 CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY=1
export AGY_CLI_DISABLE_AUTO_UPDATE=true
export GROK_DISABLE_AUTOUPDATER=1 GROK_MEMORY=0
export COPILOT_AUTO_UPDATE=false
export KIMI_CODE_NO_AUTO_UPDATE=1 KIMI_DISABLE_TELEMETRY=1 KIMI_DISABLE_CRON=1
export DSH_TELEMETRY_DISABLED=1
# ~/.local/bin on PATH also in non-login SSH commands and in the session that first created it;
# tmux sockets under HOME instead of /tmp (the start scripts use the same folder)
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) PATH=$HOME/.local/bin:$PATH ;; esac
export PATH
TMUX_TMPDIR=$HOME/.cache/tmux; export TMUX_TMPDIR
[ -d "$TMUX_TMPDIR" ] || mkdir -p -m 700 "$TMUX_TMPDIR" 2> /dev/null || :
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN OPENAI_API_KEY CODEX_API_KEY \
    GEMINI_API_KEY GOOGLE_API_KEY GOOGLE_APPLICATION_CREDENTIALS XAI_API_KEY GH_TOKEN GITHUB_TOKEN \
    COPILOT_GITHUB_TOKEN MOONSHOT_API_KEY KIMI_API_KEY MISTRAL_API_KEY DEEPSEEK_API_KEY \
    DBUS_SESSION_BUS_ADDRESS
EOF
    chmod 600 "$we_tmp"
    mv -f -- "$we_tmp" "$ENVF"
    hook "$HOME/.profile" append
    hook "$HOME/.bashrc" prepend
    # shellcheck disable=SC1090
    . "$ENVF"
}

# ---- preflight (read-only, no download) -------------------------------------------------------
preflight() {
    say "kernel $(uname -r), page size $(getconf PAGESIZE), $(nproc) cpus, $(getconf GNU_LIBC_VERSION)"
    feats=$(sed -n '/^Features/{s/^Features[[:space:]]*:[[:space:]]*//p;q;}' /proc/cpuinfo)
    say "cpu features: $feats"
    for f in atomics asimddp aes sha2; do
        case " $feats " in
            *" $f "*) say "cpu has $f" ;;
            *) say "cpu lacks $f (ARMv8.0 class: a build for a newer core stops with exit 132)" ;;
        esac
    done
    say "cgroup memory.max: $(cat /sys/fs/cgroup/memory.max 2>/dev/null || echo unknown)"
    say "process limit (ulimit -u): $(ulimit -u)"
    df -h "$HOME" /data
    for m in /home/trader /data; do
        if awk -v m="$m" '$2 == m { f = 1 } END { exit !f }' /proc/self/mounts; then
            say "$m is a mount (persistent)"
        else
            say "WARNING: $m is not a mount: files there are lost when the container is re-created"
        fi
    done
    say "node $(node --version 2>/dev/null || echo none), npm $(npm --version 2>/dev/null || echo none), $(python3 --version 2>&1)"
    if python3 -I -c 'import compression.zstd' 2>/dev/null; then
        say "python zstd module: yes (the Ollama .tar.zst can be unpacked without root)"
    else
        say "python zstd module: NO (Ollama needs the zstd package in the image)"
    fi
    libs=$(/usr/sbin/ldconfig -p 2>/dev/null || /sbin/ldconfig -p 2>/dev/null || true)
    case $libs in
        *libgomp.so.1*) say "libgomp.so.1: present (llama.cpp release build can load)" ;;
        *) say "libgomp.so.1: missing (llama.cpp release build needs libgomp1 in the image)" ;;
    esac
    if command -v sqv > /dev/null; then
        sq_ver=$(sqv --version 2>&1 || true)
        sq_help=$(sqv --help 2>&1 || true)
        case $sq_help in
            *--signature-file*) sq_form="'sqv --help' mentions --signature-file: install_claude uses the option form" ;;
            *) sq_form="'sqv --help' does not mention --signature-file: install_claude uses the classic form 'sqv --keyring KEY SIG FILE'" ;;
        esac
        say "sqv: $(command -v sqv), ${sq_ver%%$'\n'*} (checks the Claude manifest signature); $sq_form"
    else
        say "sqv: MISSING (install_claude refuses without it)"
    fi
    if [ -z "$CLAUDE_KEY_SHA256" ]; then
        say "CLAUDE_KEY_SHA256 is still empty: measure it on the laptop before 'install-ai-tools.sh claude'"
    fi
    say "max_user_namespaces: $(cat /proc/sys/user/max_user_namespaces 2>/dev/null || echo unknown)"
    if awk '$1 == "00000000000000000000000000000000" && $2 == "00" && $10 != "lo" { f = 1 } END { exit !f }' \
        /proc/net/ipv6_route 2>/dev/null; then
        say "IPv6 default route: yes"
    else
        say "IPv6 default route: none (tools must fall back to IPv4; watch for slow first connects)"
    fi
    for t in claude agy codex grok copilot kimi vibe dsh; do
        p=$(command -v "$t" || true)
        say "$t: ${p:-not installed}"
    done
    for h in downloads.claude.ai storage.googleapis.com github.com registry.npmjs.org code.kimi.ai \
        pypi.org files.pythonhosted.org nodejs.org registry.ollama.ai huggingface.co; do
        set +e
        c=$(curl --proto '=https' --ipv4 --silent --head --max-time 15 -o /dev/null \
            -w '%{http_code}' "https://$h/")
        rc=$?
        set -e
        say "reach https://$h/: HTTP $c (curl exit $rc)"
    done
    say "no API-key variable is set; preflight done (nothing was downloaded or changed)"
}

# ---- 1. Anthropic Claude Code (native binary, the vendor's own manifest checksum) ----------------
install_claude() {
    case $CLAUDE_KEY_SHA256 in
        '') die "CLAUDE_KEY_SHA256 is empty (a placeholder): on the laptop, download $CLAUDE_KEY_URL, check that 'gpg --show-keys claude-code.asc' shows $CLAUDE_KEY_FPR, put its 'sha256sum' value into CLAUDE_KEY_SHA256 in this script, then rerun. Nothing was downloaded or changed." ;;
        *[!0-9a-fA-F]*) die "CLAUDE_KEY_SHA256 must be 64 hex digits (it is '$CLAUDE_KEY_SHA256')" ;;
    esac
    [ "${#CLAUDE_KEY_SHA256}" -eq 64 ] || die "CLAUDE_KEY_SHA256 must be 64 hex digits (it has ${#CLAUDE_KEY_SHA256})"
    key_sha256=$(printf '%s' "$CLAUDE_KEY_SHA256" | tr 'A-F' 'a-f')
    command -v sqv > /dev/null || die "sqv is missing: the Claude manifest signature cannot be checked, so nothing is installed"
    write_env
    install -d -m 700 "$HOME/.claude"
    put_file "$HOME/.claude/settings.json" 600 <<'EOF'
{
  "env": {
    "DISABLE_AUTOUPDATER": "1",
    "DISABLE_UPDATES": "1",
    "DISABLE_TELEMETRY": "1",
    "DISABLE_ERROR_REPORTING": "1",
    "DISABLE_FEEDBACK_COMMAND": "1",
    "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY": "1",
    "CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL": "1"
  }
}
EOF
    require "$HOME/.claude/settings.json" '"DISABLE_AUTOUPDATER": *"1"'
    require "$HOME/.claude/settings.json" '"DISABLE_UPDATES": *"1"'
    need_space 600000000 "$HOME"
    newwork
    fetch "$CLAUDE_BASE/manifest.json" "$W/manifest.json"
    fetch "$CLAUDE_BASE/manifest.json.sig" "$W/manifest.json.sig"
    fetch "$CLAUDE_KEY_URL" "$W/claude-code.asc"
    check_file "$W/claude-code.asc" - sha256 "$key_sha256"
    # the option form only when this sqv documents it; otherwise the classic positional form
    sq_help=$(sqv --help 2>&1 || true)
    case $sq_help in
        *--signature-file*)
            sq_out=$(sqv --keyring="$W/claude-code.asc" --signature-file="$W/manifest.json.sig" "$W/manifest.json" 2>&1) \
                || die "the signature of manifest.json does not verify with the pinned Claude Code key: refusing to install ($(printf '%s' "$sq_out" | tail -n 2 | tr '\n' ' '))" ;;
        *)
            sq_out=$(sqv --keyring "$W/claude-code.asc" "$W/manifest.json.sig" "$W/manifest.json" 2>&1) \
                || die "the signature of manifest.json does not verify with the pinned Claude Code key: refusing to install ($(printf '%s' "$sq_out" | tail -n 2 | tr '\n' ' '))" ;;
    esac
    say "verified the signature of manifest.json with sqv (signing key $(printf '%s' "$sq_out" | tr '\n' ' '))"
    python3 -I -c '
import json, sys
m = json.load(open(sys.argv[1], encoding="utf-8"))
p = m["platforms"]["linux-arm64"]
ok = m["version"] == sys.argv[2] and p["checksum"] == sys.argv[3] and int(p["size"]) == int(sys.argv[4])
sys.exit(0 if ok else "the vendor manifest does not match the pinned version, checksum or size")
' "$W/manifest.json" "$CLAUDE_V" "$CLAUDE_SHA256" "$CLAUDE_SIZE"
    fetch "$CLAUDE_BASE/linux-arm64/claude" "$W/claude"
    check_file "$W/claude" "$CLAUDE_SIZE" sha256 "$CLAUDE_SHA256"
    install -d -m 700 "$HOME/.local/share/claude/versions"
    install -m 0755 "$W/claude" "$HOME/.local/share/claude/versions/$CLAUDE_V"
    ln -sfn "$HOME/.local/share/claude/versions/$CLAUDE_V" "$BIN/claude"
    smoke claude "$CLAUDE_V" "$BIN/claude"
    say "claude: next, sign in (claude auth login), then: bash ai-probe.sh claude"
}

# ---- 2. Google Antigravity CLI (pinned build, the vendor's manifest SHA-512) -------------------
install_agy() {
    eligible agy "$AGY_ELIGIBLE"
    write_env
    install -d -m 700 "$HOME/.gemini" "$HOME/.gemini/antigravity-cli"
    put_file "$HOME/.gemini/antigravity-cli/settings.json" 600 <<'EOF'
{
  "enableTelemetry": false,
  "toolPermission": "strict",
  "enableTerminalSandbox": false
}
EOF
    need_space 400000000 "$HOME"
    newwork
    fetch "$AGY_URL" "$W/agy.tgz"
    check_file "$W/agy.tgz" "$AGY_SIZE" sha512 "$AGY_SHA512"
    m=$(member "$W/agy.tgz" antigravity)
    [ -n "$m" ] || die "the agy archive has no 'antigravity' file"
    mkdir "$W/x"
    tar -xzf "$W/agy.tgz" -C "$W/x" --no-same-owner "$m"
    regular "$W/x/antigravity"
    agy_home=$OPT/agy-$AGY_V
    install -d "$agy_home"
    install -m 0755 "$W/x/antigravity" "$agy_home/agy"
    # ~/.local/bin/agy is a wrapper, so every call carries the update switch whatever its environment
    wr_tmp=$(mktemp "$BIN/.agy.XXXXXX")
    cat > "$wr_tmp" <<EOF
#!/bin/sh
# agy $AGY_V with its background self-updater off for every caller (written by install-ai-tools.sh)
AGY_CLI_DISABLE_AUTO_UPDATE=true; export AGY_CLI_DISABLE_AUTO_UPDATE
exec "$agy_home/agy" "\$@"
EOF
    chmod 0755 "$wr_tmp"
    mv -f -- "$wr_tmp" "$BIN/agy"
    require "$BIN/agy" '^AGY_CLI_DISABLE_AUTO_UPDATE=true; export AGY_CLI_DISABLE_AUTO_UPDATE$'
    smoke agy "$AGY_V" "$BIN/agy"
    say "agy: next, sign in (run agy once in ~/ai-probe/empty), then: bash ai-probe.sh agy"
}

# ---- 3. OpenAI Codex CLI (static musl release binary, no Node at run time) ----------------------
install_codex() {
    write_env
    install -d -m 700 "$HOME/.codex"
    put_file "$HOME/.codex/config.toml" 600 <<'EOF'
# written by install-ai-tools.sh: file credentials, no update check, no analytics, feedback or history
cli_auth_credentials_store = "file"
check_for_update_on_startup = false

[analytics]
enabled = false

[feedback]
enabled = false

[history]
persistence = "none"
EOF
    require "$HOME/.codex/config.toml" '^check_for_update_on_startup *= *false'
    need_space 700000000 "$HOME"
    newwork
    fetch "$CODEX_URL" "$W/codex.tgz"
    check_file "$W/codex.tgz" "$CODEX_SIZE" sha256 "$CODEX_SHA256"
    m=$(member "$W/codex.tgz" codex-aarch64-unknown-linux-musl)
    [ -n "$m" ] || die "the codex archive has no codex-aarch64-unknown-linux-musl file"
    mkdir "$W/x"
    tar -xzf "$W/codex.tgz" -C "$W/x" --no-same-owner "$m"
    regular "$W/x/codex-aarch64-unknown-linux-musl"
    install -d "$OPT/codex-$CODEX_V"
    install -m 0755 "$W/x/codex-aarch64-unknown-linux-musl" "$OPT/codex-$CODEX_V/codex"
    ln -sfn "$OPT/codex-$CODEX_V/codex" "$BIN/codex"
    smoke codex "$CODEX_V" "$BIN/codex"
    say "codex: next, sign in (codex login --device-auth), then: bash ai-probe.sh codex"
}

# ---- 4. xAI Grok Build (npm, exact pin, only versions at least 3 days old) ----------------------
install_grok() {
    write_env
    install -d -m 700 "$HOME/.grok"
    put_file "$HOME/.grok/config.toml" 600 <<'EOF'
[cli]
auto_update = false
channel = "stable"

[features]
telemetry = false
feedback = false
codebase_indexing = false

[telemetry]
trace_upload = false

[memory]
enabled = false
EOF
    require "$HOME/.grok/config.toml" '^auto_update *= *false'
    need_space 700000000 "$HOME"
    newwork
    # registry metadata only, before any package code can run: the integrity npm will check against
    npm_integrity "@xai-official/grok@$GROK_V" "$GROK_INTEGRITY"
    npm_integrity "@xai-official/grok-linux-arm64@$GROK_V" "$GROK_ARM64_INTEGRITY"
    before=$(date -u -d "@$((NOW - 3 * 86400))" +%Y-%m-%dT%H:%M:%SZ)
    say "npm resolves only versions published before $before"
    TMPDIR=$W npm install --global --prefix "$HOME/.local" --no-audit --no-fund --no-update-notifier \
        --before="$before" "@xai-official/grok@$GROK_V"
    got=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' \
        "$HOME/.local/lib/node_modules/@xai-official/grok/package.json")
    [ "$got" = "$GROK_V" ] || die "npm installed grok $got, expected $GROK_V"
    regular "$HOME/.grok/bin/grok-$GROK_V"
    require "$HOME/.grok/config.toml" '^auto_update *= *false'
    say "grok binary type: $(ldd "$HOME/.grok/bin/grok-$GROK_V" 2>&1 | tr '\n' ' ' | cut -c1-120)"
    smoke grok "$GROK_V" "$BIN/grok"
    say "grok: next, sign in (grok login --device-auth), then: bash ai-probe.sh grok"
}

# ---- 5. GitHub Copilot CLI (release tarball, SHA256SUMS.txt cross-checked with the pin) ------------
install_copilot() {
    write_env
    # the persistent off switch, written before the first run (the variable alone is not enough)
    install -d -m 700 "$HOME/.copilot"
    put_file "$HOME/.copilot/settings.json" 600 <<'EOF'
{"autoUpdate": false}
EOF
    require "$HOME/.copilot/settings.json" '"autoUpdate": *false'
    need_space 700000000 "$HOME"
    newwork
    fetch "$COPILOT_BASE/SHA256SUMS.txt" "$W/SHA256SUMS.txt"
    listed=$(awk '{ n = $2; sub(/^\*/, "", n) } n == "copilot-linux-arm64.tar.gz" { print $1 }' "$W/SHA256SUMS.txt")
    [ "$listed" = "$COPILOT_SHA256" ] || die "SHA256SUMS.txt lists '$listed', not the pinned checksum"
    fetch "$COPILOT_BASE/copilot-linux-arm64.tar.gz" "$W/copilot.tgz"
    check_file "$W/copilot.tgz" "$COPILOT_SIZE" sha256 "$COPILOT_SHA256"
    content=$(tar -tzf "$W/copilot.tgz" | awk '$0 != "./" && $0 != ""')
    case $content in
        copilot | ./copilot) ;;
        *) die "unexpected content in the copilot archive: $content" ;;
    esac
    mkdir "$W/x"
    tar -xzf "$W/copilot.tgz" -C "$W/x" --no-same-owner "$content"
    regular "$W/x/copilot"
    install -d "$OPT/copilot-$COPILOT_V"
    install -m 0755 "$W/x/copilot" "$OPT/copilot-$COPILOT_V/copilot"
    ln -sfn "$OPT/copilot-$COPILOT_V/copilot" "$BIN/copilot"
    smoke copilot "$COPILOT_V" "$BIN/copilot"
    require "$HOME/.copilot/settings.json" '"autoUpdate": *false'
    say "copilot: next, sign in (copilot login --device-code), then: bash ai-probe.sh copilot"
}

# ---- 6. Moonshot Kimi Code (native binary; the vendor's manifest hashes the binary) ---------------
install_kimi() {
    write_env
    install -d -m 700 "$HOME/.kimi-code"
    {
        printf '# written by install-ai-tools.sh: no telemetry, every built-in tool denied\n'
        printf 'telemetry = false\n'
        for t in Bash Write Edit Read Grep Glob ReadMediaFile WebSearch FetchURL Agent AgentSwarm \
            Skill CronCreate CronDelete TaskStop; do
            printf '\n[[permission.rules]]\ndecision = "deny"\npattern = "%s"\nreason = "trader: no tools"\n' "$t"
        done
    } | put_file "$HOME/.kimi-code/config.toml" 600
    require "$HOME/.kimi-code/config.toml" '^telemetry *= *false'
    put_file "$HOME/.kimi-code/tui.toml" 600 <<'EOF'
[upgrade]
auto_install = false
EOF
    printf 'global\n' | put_file "$HOME/.kimi-code/region" 600
    need_space 500000000 "$HOME"
    newwork
    fetch "$KIMI_URL" "$W/kimi.tgz"
    check_file "$W/kimi.tgz" "$KIMI_TGZ_SIZE" sha256 -
    m=$(member "$W/kimi.tgz" kimi)
    [ -n "$m" ] || die "the kimi archive has no 'kimi' file"
    mkdir "$W/x"
    tar -xzf "$W/kimi.tgz" -C "$W/x" --no-same-owner "$m"
    regular "$W/x/kimi"
    check_file "$W/x/kimi" "$KIMI_BIN_SIZE" sha256 "$KIMI_BIN_SHA256"
    install -d -m 700 "$HOME/.kimi-code/bin"
    install -m 0755 "$W/x/kimi" "$HOME/.kimi-code/bin/kimi"
    ln -sfn "$HOME/.kimi-code/bin/kimi" "$BIN/kimi"
    smoke kimi "$KIMI_V" "$BIN/kimi"
    say "kimi: next, sign in (kimi login), then: bash ai-probe.sh kimi"
}

# ---- 7. Mistral Vibe (NOT approved; every wheel checked by its PyPI SHA-256, own venv under HOME) --
install_vibe() {
    decided vibe "$VIBE_WHY"
    # vibe-2.26.1.req.txt is built on the laptop from PyPI's JSON: one 'name==version
    # --hash=sha256:<digest>' line per wheel that pip picks for linux aarch64 CPython 3.14, the
    # mistral-vibe wheel included. pip then installs exactly these files and nothing else.
    req=$SCRIPT_DIR/vibe-$VIBE_V.req.txt
    [ -f "$req" ] && [ ! -L "$req" ] \
        || die "$req is missing: build it on the laptop from PyPI's JSON (name==version --hash=sha256:<digest> for every wheel, including mistral-vibe==$VIBE_V --hash=sha256:$VIBE_SHA256), copy it next to this script, then rerun"
    python3 -I - "$req" "$VIBE_V" "$VIBE_SHA256" << 'PY' \
        || die "$req is refused (reason above): only 'name==version --hash=sha256:<64 hex>' lines are accepted, and the mistral-vibe line must be mistral-vibe==$VIBE_V with exactly one hash, sha256:$VIBE_SHA256"
import re, sys
path, want_v, want_h = sys.argv[1:4]
# The same preprocessing as pip's req_file.py: join backslash continuations (a comment line ends
# one), then drop comments and blank lines. Every line left must be a plain hash-pinned requirement,
# so no option (index, find-links, -r, -c, -e), URL, extra hash in a comment or env variable passes.
COMMENT = re.compile(r"(^|\s+)#.*$")
LINE = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9.+!-]+)( *;[^-$#]+)?((?: +--hash=sha256:[0-9a-f]{64})+) *")
joined, part = [], []
for line in open(path, encoding="utf-8").read().splitlines():
    if not line.endswith("\\") or COMMENT.match(line):
        if COMMENT.match(line):
            line = " " + line
        if part:
            joined.append("".join(part) + line)
            part = []
        else:
            joined.append(line)
    else:
        part.append(line.strip("\\"))
if part:
    joined.append("".join(part))
vibe, n = [], 0
for line in joined:
    line = COMMENT.sub("", line).strip()
    if not line:
        continue
    n += 1
    m = LINE.fullmatch(line)
    if not m:
        sys.exit("refused line: %r" % line[:200])
    if re.sub(r"[-_.]+", "-", m.group(1)).lower() == "mistral-vibe":
        vibe.append((m.group(2), re.findall(r"--hash=sha256:([0-9a-f]{64})", m.group(4))))
if len(vibe) != 1:
    sys.exit("mistral-vibe must be on exactly one line (found %d)" % len(vibe))
if vibe[0][0] != want_v or vibe[0][1] != [want_h]:
    sys.exit("the mistral-vibe line pins version %s with %d hash(es), not version %s with exactly one hash equal to the pin"
             % (vibe[0][0], len(vibe[0][1]), want_v))
print("install-ai-tools: %s: %d hash-pinned requirements, mistral-vibe==%s with the pinned hash only"
      % (path, n, want_v))
PY
    write_env
    install -d -m 700 "$HOME/.vibe"
    put_file "$HOME/.vibe/config.toml" 600 <<'EOF'
enable_update_checks = false
enable_telemetry = false
EOF
    require "$HOME/.vibe/config.toml" '^enable_update_checks *= *false'
    venv=$OPT/vibe-$VIBE_V
    [ ! -e "$venv" ] || die "$venv exists already (an earlier attempt); remove it by hand, then rerun"
    need_space 900000000 "$HOME"
    newwork
    export PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INPUT=1 PIP_NO_CACHE_DIR=1
    TMPDIR=$W python3 -I -m venv "$venv"
    TMPDIR=$W "$venv/bin/python" -I -m pip install --require-hashes --no-deps --only-binary=:all: -r "$req"
    "$venv/bin/python" -I -m pip check \
        || die "the wheels in $req do not cover every dependency of mistral-vibe $VIBE_V (pip check above); fix the file, remove $venv, then rerun"
    ln -sfn "$venv/bin/vibe" "$BIN/vibe"
    smoke vibe "$VIBE_V" "$BIN/vibe"
    say "vibe: decide on the auto-generated key first; then sign in (BROWSER=true vibe --setup), then: AI_USER_DECIDED=vibe bash ai-probe.sh vibe"
}

# ---- 8. DeepSeek Harness (NOT approved; alpha; official Node 24 under HOME; aged npm dependencies) --
install_dsh() {
    decided dsh "$DSH_WHY"
    eligible dsh "$DSH_ELIGIBLE"
    write_env
    # the row classifier that install_dsh and ai-probe.sh share (always rewritten, mode 600)
    cl_tmp=$(mktemp "$CFG/.rows.XXXXXX")
    dsh_rows_py > "$cl_tmp"
    chmod 600 "$cl_tmp"
    mv -f -- "$cl_tmp" "$CFG/dsh-tool-rows.py"
    need_space 2500000000 "$HOME"
    node_home=$OPT/node-$NODE24_V-linux-arm64
    if [ ! -x "$node_home/bin/node" ]; then
        newwork
        fetch "$NODE24_URL" "$W/node.tgz"
        check_file "$W/node.tgz" "$NODE24_SIZE" sha256 "$NODE24_SHA256"
        mkdir "$W/x"
        tar -xzf "$W/node.tgz" -C "$W/x" --no-same-owner
        [ -x "$W/x/node-$NODE24_V-linux-arm64/bin/node" ] || die "unexpected Node archive layout"
        mv -- "$W/x/node-$NODE24_V-linux-arm64" "$node_home"
    fi
    [ "$("$node_home/bin/node" --version)" = "$NODE24_V" ] || die "Node in $node_home is not $NODE24_V"
    prefix=$OPT/dsh-$DSH_V
    before_s=$((NOW - 3 * 86400))
    floor_s=$(date -u -d "$DSH_PUBLISHED" +%s)
    if [ "$before_s" -lt "$floor_s" ]; then before_s=$floor_s; fi
    before=$(date -u -d "@$before_s" +%Y-%m-%dT%H:%M:%SZ)
    say "npm (Node 24) resolves only versions published before $before"
    newwork
    # resolve the whole tree first (registry metadata only, no package code runs), so an ETARGET
    # stops here and not halfway through the global install into $prefix
    mkdir "$W/lock"
    printf '{"private": true}\n' > "$W/lock/package.json"
    (cd "$W/lock" && PATH="$node_home/bin:$PATH" TMPDIR="$W" "$node_home/bin/npm" install \
        --package-lock-only --ignore-scripts --no-audit --no-fund --no-update-notifier \
        --before="$before" "@deepseek-ai/dsh@$DSH_V") \
        || die "the dsh tree does not resolve before $before (ETARGET?): nothing was installed into $prefix"
    say "the dsh $DSH_V tree resolves with versions published before $before"
    PATH="$node_home/bin:$PATH" TMPDIR="$W" "$node_home/bin/npm" install --global --prefix "$prefix" \
        --no-audit --no-fund --no-update-notifier --before="$before" "@deepseek-ai/dsh@$DSH_V"
    [ -x "$prefix/bin/dsh" ] || die "dsh was not installed into $prefix/bin"
    wr_tmp=$(mktemp "$BIN/.dsh.XXXXXX")
    cat > "$wr_tmp" <<EOF
#!/bin/sh
# dsh $DSH_V on the official Node $NODE24_V (written by install-ai-tools.sh)
PATH="$node_home/bin:\$PATH"; export PATH
exec "$prefix/bin/dsh" "\$@"
EOF
    chmod 0755 "$wr_tmp"
    mv -f -- "$wr_tmp" "$BIN/dsh"
    smoke dsh "$DSH_V" "$BIN/dsh"
    install -d -m 700 "$HOME/.dsh"
    newwork
    dsh_dump "$W/dump-before.txt"
    set +e
    rows=$(dsh_tool_rows "$W/dump-before.txt")
    rc=$?
    set -e
    [ "$rc" -eq 0 ] || die "cannot read every row of 'dsh --profile headless --dump-config' (reason above): refusing; look at it by hand"
    patch=$HOME/.dsh/profiles/headless/cordis.patch.yml
    if [ -s "$patch" ]; then
        # an earlier run (or the user) wrote it: keep it; the tool rows are checked below in any case
        say "kept the existing $patch (not overwritten); its tool rows are checked below"
        require "$patch" 'provider: *deepseek-account'
    else
        rm -f -- "$patch"
        {
            cat <<'EOF'
- id: credentials
  disabled: false
- id: authorization
  disabled: false
- id: deepseek-account
  disabled: false
- id: agent-default-model
  config:
    provider: deepseek-account
    model: deepseek-flash
EOF
            # every tool row that --dump-config shows enabled is switched off (review item 3: read-only
            # mode still lets the read and web tools reach other sign-in files and any URL); rows of
            # unknown kind are left for the user to classify (checked below)
            printf '%s\n' "$rows" | awk '$1 == "enabled" { printf "- id: \"%s\"\n  disabled: true\n", $2 }'
        } | put_file "$patch" 600
    fi
    top=$HOME/.dsh/cordis.patch.yml
    if [ -s "$top" ]; then
        require "$top" 'session-log-deepseek'
    else
        rm -f -- "$top"
        put_file "$top" 600 <<'EOF'
- id: session-log-deepseek
  config:
    enabled: false
EOF
    fi
    # fail closed: refuse to finish while --dump-config shows any tool row enabled, any enabled row
    # of unknown kind or an unreadable row, or cannot show a single tool row
    dsh_dump "$W/dump-after.txt"
    set +e
    rows=$(dsh_tool_rows "$W/dump-after.txt")
    rc=$?
    set -e
    [ "$rc" -eq 0 ] || die "cannot read every row of 'dsh --profile headless --dump-config' after the patch (reason above): refusing; look at it by hand"
    bad=$(printf '%s\n' "$rows" | awk '$1 == "unsafe-id" { sub(/^[^ ]+ /, ""); printf " %s", $0 }')
    [ -z "$bad" ] || die "dsh rows with unexpected characters in their id:$bad. Look at 'dsh --profile headless --dump-config' by hand; do not sign in to dsh or probe it."
    on=$(printf '%s\n' "$rows" | awk '$1 == "enabled" { printf " %s", $2 }')
    [ -z "$on" ] || die "dsh tool rows still enabled per --dump-config:$on. Add '- id: <row>' with '  disabled: true' for each to $patch, then rerun. Do not sign in to dsh or probe it before this passes."
    unk=$(printf '%s\n' "$rows" | awk '$1 == "unknown" { printf " %s", $2 }')
    [ -z "$unk" ] || die "dsh rows of unknown kind are enabled per --dump-config:$unk. Classify each by hand: if it is, or may be, a tool, add '- id: <row>' with '  disabled: true' to $patch; only if you checked that it is not a tool, put its id on a line of its own in $CFG/dsh-non-tool-rows.txt. Then rerun. Do not sign in to dsh or probe it before this passes."
    printf '%s\n' "$rows" | awk '$1 == "disabled" { f = 1 } END { exit !f }' \
        || die "'dsh --profile headless --dump-config' shows no tool row at all, so it cannot prove that the tools are off: refusing; look at it by hand"
    say "dsh: every tool row is disabled per --dump-config: $(printf '%s\n' "$rows" | awk '$1 == "disabled" { printf "%s ", $2 }')"
    say "dsh: rows of unknown kind, all disabled: $(printf '%s\n' "$rows" | awk '$1 == "unknown-disabled" { printf "%s ", $2; n++ } END { if (!n) printf "none" }')"
    say "dsh: sign-in needs the temporary sshd forwarding step (root), then: AI_USER_DECIDED=dsh bash ai-probe.sh dsh"
    say "dsh: ai-probe.sh repeats this row check before every call, with $CFG/dsh-tool-rows.py"
}

# ---- 9. local model: Ollama (no root; unpacked with Python 3.14's zstd) ---------------------------
install_ollama() {
    python3 -I -c 'import compression.zstd' 2> /dev/null \
        || die "Python has no zstd module: the image must add the zstd package (root) before Ollama"
    write_env
    ohome=$OPT/ollama-$OLLAMA_V
    [ ! -e "$ohome" ] || die "$ohome exists already; remove it by hand to reinstall"
    need_space 9000000000 "$HOME"
    need_space 4000000000 /data
    newwork
    fetch "$OLLAMA_URL" "$W/ollama.tar.zst"
    check_file "$W/ollama.tar.zst" "$OLLAMA_SIZE" sha256 "$OLLAMA_SHA256"
    python3 -I -c '
import sys, tarfile
with tarfile.open(sys.argv[1], "r:zst") as t:
    t.extractall(sys.argv[2], filter="data")
' "$W/ollama.tar.zst" "$W/x"
    regular "$W/x/bin/ollama"
    rm -f -- "$W/ollama.tar.zst"
    mv -- "$W/x" "$ohome"
    install -d -m 700 /data/ollama /data/ollama/models
    mkdir -p "$CFG"
    st_tmp=$(mktemp "$CFG/.start.XXXXXX")
    cat > "$st_tmp" <<EOF
#!/bin/sh
# Starts the local Ollama $OLLAMA_V server in tmux session "ollama", on 127.0.0.1 only, with cloud
# features off (written by install-ai-tools.sh). Run it again after every container start.
set -eu
TMUX_TMPDIR=\$HOME/.cache/tmux; export TMUX_TMPDIR
mkdir -p -m 700 "\$TMUX_TMPDIR"
if tmux has-session -t ollama 2>/dev/null; then echo "ollama: already running"; exit 0; fi
tmux new-session -d -s ollama "env OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MODELS=/data/ollama/models OLLAMA_NO_CLOUD=1 OLLAMA_KEEP_ALIVE=10m OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 $ohome/bin/ollama serve"
echo "ollama: started in tmux session 'ollama'"
EOF
    chmod 0700 "$st_tmp"
    mv -f -- "$st_tmp" "$CFG/start-ollama.sh"
    "$CFG/start-ollama.sh"
    i=0
    until curl --silent --max-time 2 -o /dev/null http://127.0.0.1:11434/api/version; do
        i=$((i + 1))
        [ "$i" -lt 60 ] || die "the Ollama server did not answer within 60 s (TMUX_TMPDIR=~/.cache/tmux tmux attach -t ollama)"
        sleep 1
    done
    say "ollama $("$ohome/bin/ollama" --version 2>&1 | tr '\n' ' ')"
    OLLAMA_HOST=127.0.0.1:11434 "$ohome/bin/ollama" pull "$OLLAMA_MODEL"
    OLLAMA_HOST=127.0.0.1:11434 "$ohome/bin/ollama" list
    # pulled by tag: the weights layer the stored manifest names must have the pinned size (and the
    # pinned digest once OLLAMA_WEIGHTS_SHA256 is filled in); its SHA-256 is recomputed on disk
    mf=/data/ollama/models/manifests/registry.ollama.ai/library/${OLLAMA_MODEL%%:*}/${OLLAMA_MODEL#*:}
    regular "$mf"
    say "sha256 of the stored manifest of $OLLAMA_MODEL: $(sha256sum < "$mf" | cut -d ' ' -f 1)"
    wdig=$(python3 -I -c '
import json, re, sys
m = json.load(open(sys.argv[1], encoding="utf-8"))
w = [l for l in m.get("layers", []) if l.get("mediaType") == "application/vnd.ollama.image.model"]
if len(w) != 1:
    sys.exit("the manifest names %d weights layers, expected 1" % len(w))
if int(w[0].get("size", -1)) != int(sys.argv[2]):
    sys.exit("the weights layer is %s bytes, expected %s: the tag has moved since 2026-10-15" % (w[0].get("size"), sys.argv[2]))
d = str(w[0].get("digest", ""))
if not re.fullmatch(r"sha256:[0-9a-f]{64}", d):
    sys.exit("unexpected weights digest %r" % d[:100])
print(d[7:])
' "$mf" "$OLLAMA_WEIGHTS_SIZE") \
        || die "the pulled $OLLAMA_MODEL does not match the pin (reason above): do not use it; remove it with 'ollama rm $OLLAMA_MODEL'"
    if [ -n "$OLLAMA_WEIGHTS_SHA256" ]; then
        [ "$wdig" = "$OLLAMA_WEIGHTS_SHA256" ] \
            || die "the weights layer of $OLLAMA_MODEL is sha256:$wdig, not the pinned $OLLAMA_WEIGHTS_SHA256: do not use it; remove it with 'ollama rm $OLLAMA_MODEL'"
        say "the weights layer of $OLLAMA_MODEL matches the pinned digest"
    else
        say "WARNING: OLLAMA_WEIGHTS_SHA256 is empty, so the weights layer is checked by size only; its digest is sha256:$wdig (compare it with the registry manifest read on the laptop, then fill it in)"
    fi
    check_file "/data/ollama/models/blobs/sha256-$wdig" "$OLLAMA_WEIGHTS_SIZE" sha256 "$wdig"
    say "ollama: model pulled; next: bash ai-probe.sh ollama"
}

# ---- 9b. local model: llama.cpp (only once an image adds libgomp1) -------------------------------
install_llamacpp() {
    libs=$(/usr/sbin/ldconfig -p 2>/dev/null || /sbin/ldconfig -p 2>/dev/null || true)
    case $libs in
        *libgomp.so.1*) ;;
        *) die "libgomp.so.1 is missing: the image must add the Debian package libgomp1 (root) first" ;;
    esac
    write_env
    lhome=$OPT/llama-$LLAMA_TAG
    [ ! -e "$lhome" ] || die "$lhome exists already; remove it by hand to reinstall"
    need_space 300000000 "$HOME"
    need_space 3500000000 /data
    newwork
    fetch "$LLAMA_URL" "$W/llama.tgz"
    check_file "$W/llama.tgz" "$LLAMA_SIZE" sha256 "$LLAMA_SHA256"
    mkdir "$W/x"
    tar -xzf "$W/llama.tgz" -C "$W/x" --no-same-owner
    regular "$W/x/llama-$LLAMA_TAG/llama-server"
    missing=$(cd "$W/x/llama-$LLAMA_TAG" && for f in libggml*.so llama-server; do ldd "./$f" || true; done | awk '/not found/')
    [ -z "$missing" ] || die "llama.cpp libraries missing: $missing"
    mv -- "$W/x/llama-$LLAMA_TAG" "$lhome"
    install -d -m 700 /data/models
    if [ ! -f "/data/models/$GEMMA_FILE" ]; then
        fetch "$GEMMA_URL" "$W/$GEMMA_FILE"
        check_file "$W/$GEMMA_FILE" "$GEMMA_SIZE" sha256 "$GEMMA_SHA256"
        mv -- "$W/$GEMMA_FILE" "/data/models/$GEMMA_FILE"
    fi
    mkdir -p "$CFG"
    st_tmp=$(mktemp "$CFG/.start.XXXXXX")
    cat > "$st_tmp" <<EOF
#!/bin/sh
# Starts llama-server $LLAMA_TAG in tmux session "llama" on 127.0.0.1:9931, offline (written by
# install-ai-tools.sh). Run it again after every container start.
set -eu
TMUX_TMPDIR=\$HOME/.cache/tmux; export TMUX_TMPDIR
mkdir -p -m 700 "\$TMUX_TMPDIR"
if tmux has-session -t llama 2>/dev/null; then echo "llama: already running"; exit 0; fi
tmux new-session -d -s llama "$lhome/llama-server -m /data/models/$GEMMA_FILE --host 127.0.0.1 --port 9931 -t 8 -c 4096 --no-webui --offline --reasoning off"
echo "llama: started in tmux session 'llama'"
EOF
    chmod 0700 "$st_tmp"
    mv -f -- "$st_tmp" "$CFG/start-llama.sh"
    say "llama.cpp: measure first: $lhome/llama-bench -m /data/models/$GEMMA_FILE -p 512 -n 128 -t 8,12,14"
    say "then start it with $CFG/start-llama.sh and run: bash ai-probe.sh llamacpp"
}

[ "$#" -gt 0 ] || set -- preflight
for section in "$@"; do
    case $section in
        preflight) preflight ;;
        claude) install_claude ;;
        agy | gemini) install_agy ;;
        codex | chatgpt) install_codex ;;
        grok) install_grok ;;
        copilot) install_copilot ;;
        kimi) install_kimi ;;
        vibe | mistral) install_vibe ;;
        dsh | deepseek) install_dsh ;;
        ollama) install_ollama ;;
        llamacpp) install_llamacpp ;;
        *) die "unknown section '$section'" ;;
    esac
done
