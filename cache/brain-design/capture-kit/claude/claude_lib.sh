# claude capture runner (remote side). The case file defines, before this text:
#   CASE_ID, OUTER (seconds), ARGS (bash array of claude argv), STDIN_TXT, SYSTEM_TXT,
#   optional EXTRA_ENV (bash array of NAME=VALUE), optional CFG_EMPTY=1 (use an empty
#   throwaway CLAUDE_CONFIG_DIR, for a signed-out status capture).
# Prints one redacted capture file on stdout. Nothing secret is read by this script.
set -u
. ~/.config/ai-tools/env.sh >/dev/null 2>&1
EMPTY="$HOME/ai-probe/empty"
cd "$EMPTY" || { echo "ABORT: cannot cd to the empty dir"; exit 99; }
if [ -n "$(ls -A "$EMPTY")" ]; then echo "ABORT: empty dir is not empty before the run"; exit 98; fi

RUN=$(mktemp -d /tmp/claude-cap.XXXXXX)
mkdir -p "$RUN/tmp" "$RUN/in" "$RUN/out"
printf '%s' "$SYSTEM_TXT" > "$RUN/in/system.txt"
printf '%s' "$STDIN_TXT" > "$RUN/in/stdin.txt"

CLAUDE_BIN=$(command -v claude)
BINDIR=$(dirname "$CLAUDE_BIN")
CPATH="$BINDIR:/usr/bin:/bin"
# a script launcher (npm build) needs node on PATH as well
if [ "$(head -c 2 "$CLAUDE_BIN" 2>/dev/null)" = "#!" ] && command -v node >/dev/null 2>&1; then
  CPATH="$BINDIR:$(dirname "$(command -v node)"):/usr/bin:/bin"
fi

ENVV=(PATH="$CPATH" HOME="$HOME" LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC TERM=dumb NO_COLOR=1
      TMPDIR="$RUN/tmp"
      CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 DISABLE_AUTOUPDATER=1
      ENABLE_CLAUDEAI_MCP_SERVERS=false CLAUDE_CODE_MAX_RETRIES=2
      API_TIMEOUT_MS=$(( (OUTER - 10) * 1000 )))
if [ "${CFG_EMPTY:-0}" = 1 ]; then
  mkdir -p "$RUN/emptycfg"
  ENVV+=(CLAUDE_CONFIG_DIR="$RUN/emptycfg")
fi
if [ -n "${EXTRA_ENV+x}" ]; then ENVV+=("${EXTRA_ENV[@]}"); fi

TIMESRC=UNMEASURED
PRE=()
if [ -x /usr/bin/time ]; then PRE=(/usr/bin/time -v -o "$RUN/out/time.txt"); TIMESRC="/usr/bin/time -v"; fi

# descendants of a pid, from /proc/*/stat (field 4 is the ppid)
desc() {
  local want="$1" changed=1 p pp
  local -A set=(["$want"]=1)
  while [ "$changed" = 1 ]; do
    changed=0
    for s in /proc/[0-9]*/stat; do
      p=${s#/proc/}; p=${p%/stat}
      [ -n "${set[$p]+x}" ] && continue
      pp=$(awk '{ sub(/^.*\) /, ""); print $2 }' "$s" 2>/dev/null) || continue
      if [ -n "$pp" ] && [ -n "${set[$pp]+x}" ]; then set[$p]=1; changed=1; fi
    done
  done
  echo "${!set[@]}"
}

T0=$(date +%s%N)
timeout -k 5 "$OUTER" "${PRE[@]}" env -i "${ENVV[@]}" "$CLAUDE_BIN" "${ARGS[@]}" \
  < "$RUN/in/stdin.txt" > "$RUN/out/stdout" 2> "$RUN/out/stderr" &
TPID=$!
HWM_MAX=0; GRP_MAX=0; NPROC_MAX=0
while kill -0 "$TPID" 2>/dev/null; do
  grp=0; n=0
  for p in $(desc "$TPID"); do
    [ "$p" = "$TPID" ] && continue
    h=$(awk '/^VmHWM:/{print $2}' "/proc/$p/status" 2>/dev/null); r=$(awk '/^VmRSS:/{print $2}' "/proc/$p/status" 2>/dev/null)
    case "$(cat "/proc/$p/comm" 2>/dev/null)" in time) continue;; esac
    [ -n "$h" ] && [ "$h" -gt "$HWM_MAX" ] && HWM_MAX=$h
    [ -n "$r" ] && grp=$((grp + r)) && n=$((n + 1))
  done
  [ "$grp" -gt "$GRP_MAX" ] && GRP_MAX=$grp
  [ "$n" -gt "$NPROC_MAX" ] && NPROC_MAX=$n
  sleep 0.2
done
wait "$TPID"; RC=$?
T1=$(date +%s%N)
WALL_MS=$(( (T1 - T0) / 1000000 ))

TIME_RSS=""
if [ -f "$RUN/out/time.txt" ]; then TIME_RSS=$(awk -F': ' '/Maximum resident set size/{print $2}' "$RUN/out/time.txt"); fi
if [ -z "$TIME_RSS" ]; then TIMESRC=UNMEASURED; fi

cat > "$RUN/redact.pl" <<'PERL'
sub tok { my $t = shift; return ($t =~ /\d/ && $t =~ /[a-z]/ && $t =~ /[A-Z]/) ? "<redacted:token-like>" : $t; }
while (my $l = <STDIN>) {
  $l =~ s/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<redacted:email>/g;
  $l =~ s/eyJ[A-Za-z0-9_-]{5,}(?:\.[A-Za-z0-9_-]+)*/<redacted:jwt>/g;
  $l =~ s/\bsk-[A-Za-z0-9_-]{8,}/<redacted:key>/g;
  $l =~ s/\bgh[opsu]_[A-Za-z0-9]{16,}/<redacted:token>/g;
  $l =~ s/(Bearer\s+)[A-Za-z0-9._~+\/=-]{8,}/$1<redacted:token>/gi;
  $l =~ s/("[A-Za-z_]*(?:org|organi[sz]ation|account|billing|customer)[A-Za-z_]*"\s*:\s*)"[^"]*"/$1"<redacted:account>"/gi;
  $l =~ s/("user_?(?:id|uuid|email|name)"\s*:\s*)"[^"]*"/$1"<redacted:account>"/gi;
  $l =~ s/([?&][A-Za-z0-9_.-]+=)[^&\s"'<>]+/$1<redacted:query-value>/g;
  $l =~ s/([A-Za-z0-9+_=-]{40,})/tok($1)/ge;
  print $l;
}
PERL
red() { perl "$RUN/redact.pl" < "$1"; }

AFTER=$(ls -A "$EMPTY")
echo "# claude capture, case $CASE_ID"
echo "# captured_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "# host: trader-vps container ($(uname -m)), user $(id -un), cwd ~/ai-probe/empty"
echo "# binary: $(readlink -f "$CLAUDE_BIN" | sed "s#^$HOME#~#")"
echo "# env (env -i, allow-list): $(printf '%s ' "${ENVV[@]}" | sed "s#$HOME#~#g; s#$RUN#<run>#g")"
echo "# outer: timeout -k 5 $OUTER"
echo "# argv: claude$(for a in "${ARGS[@]}"; do printf " %q" "$a"; done | sed "s#$RUN#<run>#g")"
echo "# stdin: $(printf '%q' "$STDIN_TXT")"
echo "# system.txt: $(printf '%q' "$SYSTEM_TXT")"
echo "# exit_code: $RC"
echo "# wall_ms: $WALL_MS"
echo "# peak_rss_kb (/usr/bin/time -v, max RSS): ${TIME_RSS:-UNMEASURED}"
echo "# peak_rss_kb (VmHWM sampling every 0.2 s, max single process): $([ "$HWM_MAX" -gt 0 ] && echo "$HWM_MAX" || echo UNMEASURED)"
echo "# group_rss_kb (VmRSS sum sampling, max): $([ "$GRP_MAX" -gt 0 ] && echo "$GRP_MAX" || echo UNMEASURED); max processes seen: $NPROC_MAX"
echo "# rss_source_primary: $TIMESRC"
echo "# empty_dir_after: $([ -z "$AFTER" ] && echo empty || echo "NOT EMPTY: $(echo $AFTER)")"
echo "# stdout_bytes: $(wc -c < "$RUN/out/stdout")  stderr_bytes: $(wc -c < "$RUN/out/stderr")"
echo "## ---- stdout (redacted) ----"
red "$RUN/out/stdout"
echo
echo "## ---- stderr (redacted) ----"
red "$RUN/out/stderr"
echo
echo "## ---- end ----"
rm -rf "$RUN"
