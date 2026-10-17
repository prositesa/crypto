#!/usr/bin/env bash
# grok capture harness (O2). Prepended to a per-case script; the case script calls cap() and then finish().
# Every call: cwd ~/ai-probe/empty (refused when not empty), stdin /dev/null, outer 'timeout -k 5',
# env -i with the PLAN 5.2 allow-list. Credential files are never opened, listed or copied.
# Raw text stays on the router under ~/ai-probe/captures/ (mode 700); only the redacted case files
# are printed (and shipped as a base64 tarball between markers).
set -u
umask 077
. "$HOME/.config/ai-tools/env.sh"
E=$HOME/ai-probe/empty
R=$HOME/ai-probe/captures/grok-$(date -u +%Y%m%dT%H%M%SZ)-$$
mkdir -p "$R/raw" "$R/red" "$R/tmp"
chmod 700 "$HOME/ai-probe/captures" "$R"
CENV=(env -i "PATH=$HOME/.local/bin:/usr/bin:/bin" "HOME=$HOME" LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC
    TERM=dumb NO_COLOR=1 "TMPDIR=$R/tmp" GROK_DISABLE_AUTOUPDATER=1 GROK_MEMORY=0)
HAVE_TIME=no
[ -x /usr/bin/time ] && HAVE_TIME=yes

# ppid map of every process, then the descendants of $1 (not $1 itself)
desc() {
    local root=$1 d p s rest f
    declare -A par=()
    for d in /proc/[0-9]*; do
        p=${d#/proc/}
        read -r s 2> /dev/null < "$d/stat" || continue
        rest=${s##*) }
        read -r _ f _ <<< "$rest"
        par[$p]=$f
    done
    local out=" $root " changed=1
    while [ $changed -eq 1 ]; do
        changed=0
        for p in "${!par[@]}"; do
            case $out in *" $p "*) continue ;; esac
            case $out in *" ${par[$p]} "*) out="$out$p "; changed=1 ;; esac
        done
    done
    for p in $out; do [ "$p" != "$root" ] && echo "$p"; done
}
grok_procs() { # pid:comm of every live process whose comm starts with grok
    local d c
    for d in /proc/[0-9]*; do
        read -r c 2> /dev/null < "$d/comm" || continue
        case $c in grok*) echo "${d#/proc/}:$c" ;; esac
    done | sort
}
sessions_count() { find "$HOME/.grok/sessions" -mindepth 1 -maxdepth 1 2> /dev/null | wc -l; }

# cap CASEFILE TITLE SECS CMD...: one call, written as one case file in $R/raw
cap() {
    local cf=$1 title=$2 secs=$3
    shift 3
    local out=$R/raw/$cf.stdout err=$R/raw/$cf.stderr
    if [ -n "$(find "$E" -mindepth 1 -print -quit)" ]; then
        echo "REFUSED $cf: $E is not empty" | tee "$R/raw/$cf.refused"
        return 0
    fi
    local s0 p0 t0 t1 rc bg st p v c
    s0=$(sessions_count)
    p0=$(grok_procs | tr '\n' ' ')
    declare -A hwm=() cm=()
    t0=$(date +%s%N)
    (cd "$E" && exec timeout -k 5 "$secs" "${CENV[@]}" "$@") < /dev/null > "$out" 2> "$err" &
    bg=$!
    while :; do
        st=$(sed -n 's/^State:[[:space:]]*\([A-Z]\).*/\1/p' "/proc/$bg/status" 2> /dev/null)
        [ -z "$st" ] || [ "$st" = Z ] && break
        for p in $(desc "$bg"); do
            v=$(sed -n 's/^VmHWM:[[:space:]]*\([0-9]*\) kB/\1/p' "/proc/$p/status" 2> /dev/null)
            [ -n "$v" ] || continue
            read -r c 2> /dev/null < "/proc/$p/comm" || c='?'
            cm[$p]=$c
            if [ -z "${hwm[$p]:-}" ] || [ "$v" -gt "${hwm[$p]}" ]; then hwm[$p]=$v; fi
        done
        sleep 0.05
    done
    wait "$bg"
    rc=$?
    t1=$(date +%s%N)
    local sum=0 lines=""
    for p in "${!hwm[@]}"; do
        sum=$((sum + hwm[$p]))
        lines="$lines  pid $p (${cm[$p]}): VmHWM ${hwm[$p]} kB"$'\n'
    done
    local rss
    if [ ${#hwm[@]} -eq 0 ]; then
        rss="UNMEASURED (the process exited before the first sample)"
    else
        rss="$sum kB (sum of per-process VmHWM over the descendants of 'timeout', sampled about every 0.05 s plus the walk time from /proc/<pid>/status; /usr/bin/time is absent)"
    fi
    local p1 s1 left
    p1=$(grok_procs | tr '\n' ' ')
    s1=$(sessions_count)
    left=$(find "$E" -mindepth 1 | wc -l)
    {
        echo "# grok capture: $title"
        echo "case_file: $cf"
        echo "captured_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
        echo "host: trader-vps (router container, $(uname -m), kernel $(uname -r)), user $(id -un)"
        echo "grok_binary: $(readlink -f "$HOME/.local/bin/grok")"
        echo "cwd: $E (entries before: 0, after: $left)"
        printf 'env: env -i'
        printf ' %s' "${CENV[@]:2}"
        echo
        printf 'command: timeout -k 5 %s' "$secs"
        printf ' %q' "$@"
        echo
        echo "stdin: /dev/null"
        echo "exit_code: $rc"
        echo "wall_time_ms: $(((t1 - t0) / 1000000))"
        echo "peak_rss: $rss"
        printf '%s' "$lines"
        echo "grok_sessions_dir_entries: before $s0, after $s1 (count only)"
        echo "grok_processes_before: ${p0:-none}"
        echo "grok_processes_after: ${p1:-none}"
        echo "stdout_bytes: $(wc -c < "$out")"
        echo "stderr_bytes: $(wc -c < "$err")"
        echo "===== stdout ====="
        cat "$out"
        [ -s "$out" ] && [ -n "$(tail -c1 "$out")" ] && echo
        echo "===== end stdout ====="
        echo "===== stderr ====="
        cat "$err"
        [ -s "$err" ] && [ -n "$(tail -c1 "$err")" ] && echo
        echo "===== end stderr ====="
    } > "$R/raw/$cf"
}

finish() {
    python3 -I - "$R/raw" "$R/red" << 'PY'
import os, re, sys
src, dst = sys.argv[1], sys.argv[2]
rules = [
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]+)*"), "<redacted:jwt>"),
    ("bearer", re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\g<1><redacted:bearer>"),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"), "<redacted:email>"),
    ("key", re.compile(r"\b(?:sk-(?:ant-)?|xai-|gh[opsu]_|github_pat_)[A-Za-z0-9_-]{20,}"), "<redacted:key>"),
    ("account-id", re.compile(r'(?i)("(?:user|account|org|organization|organisation|team|customer|subscription|tenant)_?id"\s*:\s*")[^"]*"'), r'\g<1><redacted:account-id>"'),
    ("url-query-value", re.compile(r"([?&][A-Za-z0-9_.-]{1,40}=)[^&\s\"'<>]+"), r"\g<1><redacted:url-query-value>"),
]
long_run = re.compile(r"[A-Za-z0-9_-]{40,}")
hexrun = re.compile(r"\b[0-9a-fA-F]{32,}\b")
def red(text, counts):
    for kind, rx, repl in rules:
        text, k = rx.subn(repl, text)
        counts[kind] = counts.get(kind, 0) + k
    def lr(m):
        s = m.group(0)
        if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", s):
            return s  # git sha1 / sha256 stay
        if not re.search(r"[0-9]", s):
            return s  # a long identifier made of words only (no digit) is not a token
        counts["token"] = counts.get("token", 0) + 1
        return "<redacted:token>"
    text = long_run.sub(lr, text)
    def hx(m):
        s = m.group(0)
        if len(s) in (40, 64):
            return s
        counts["hex"] = counts.get("hex", 0) + 1
        return "<redacted:hex>"
    text = hexrun.sub(hx, text)
    return text
for name in sorted(os.listdir(src)):
    if "." in name:
        continue  # only the composed case files
    raw = open(os.path.join(src, name), encoding="utf-8", errors="replace").read()
    counts = {}
    out = red(raw, counts)
    hits = ", ".join("%s=%d" % kv for kv in sorted(counts.items()) if kv[1]) or "none"
    if "===== stdout =====" in out:
        out = out.replace("===== stdout =====", "redactions: %s\n===== stdout =====" % hits, 1)
    else:
        out = "redactions: %s\n" % hits + out
    with open(os.path.join(dst, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(out)
PY
    echo "raw kept on the router (mode 700): $R/raw"
    for f in "$R"/red/*; do
        [ -f "$f" ] || continue
        echo "################ $(basename "$f")"
        cat "$f"
    done
    echo "@@@@TARBALL-BEGIN@@@@"
    tar -C "$R/red" -czf - . | base64 -w0
    echo
    echo "@@@@TARBALL-END@@@@"
    echo "empty dir entries at end: $(find "$E" -mindepth 1 | wc -l)"
}
