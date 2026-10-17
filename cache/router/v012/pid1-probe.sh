#!/bin/bash
# Measures, for each PID 1 candidate, the signal dispositions of PID 1 (/proc/1/status SigCgt,
# SigBlk, SigIgn), what a RouterOS-like check of SigCgt would decide for SIGTERM, whether an
# orphan is reaped, and how docker stop ends. Throwaway: containers pp-* are removed at the end.
# Usage: IMG=<image with tini and dumb-init> [EP012=<image of 0.1.2>] pid1-probe.sh
set -u
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")" || exit 2
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=${IMG:-trader-vps-pid1-probe:0}
EP012=${EP012:-}
OUT=logs/pid1-probe.txt
: > "$OUT"
GOOD=$(cat ../test-keys/good_ed25519.pub)
EP=/usr/local/sbin/trader-vps-entrypoint
say() { printf '%s\n' "$*" | tee -a "$OUT"; }
# decode: names of the set bits of a hex signal mask (bit n-1 = signal n)
DECODE='import signal,sys
m=int(sys.argv[1],16)
n=[signal.Signals(i).name if i in signal.valid_signals() and i<65 and i in [s.value for s in signal.Signals] else "SIG%d"%i for i in range(1,65) if m>>(i-1)&1]
print(",".join(x.replace("SIG","") for x in n) if n else "-")'
probe() { # probe ID IMAGE ENTRYPOINT [ARGS...]
    local id=$1 img=$2 ep=$3; shift 3
    local n=pp-$id i
    "$D" rm -f -v "$n" >/dev/null 2>&1
    "$D" run -d --name "$n" --platform linux/arm64 -e AUTHORIZED_KEY="$GOOD" --entrypoint "$ep" "$img" "$@" >/dev/null
    for i in $(seq 1 45); do "$D" logs "$n" 2>&1 | grep -q 'Server listening' && break; sleep 2; done
    local comm st cgt blk ign
    comm=$("$D" exec "$n" cat /proc/1/comm)
    st=$("$D" exec "$n" grep -E '^Sig(Blk|Ign|Cgt):' /proc/1/status | tr -d '\r')
    cgt=$(printf '%s\n' "$st" | awk '/^SigCgt/{print $2}')
    blk=$(printf '%s\n' "$st" | awk '/^SigBlk/{print $2}')
    ign=$(printf '%s\n' "$st" | awk '/^SigIgn/{print $2}')
    local verdict="NOT caught: RouterOS kills at once"
    if [ $(( (0x$cgt >> 14) & 1 )) = 1 ]; then verdict="caught: RouterOS sends SIGTERM and waits"; fi
    local three=no
    if [ $(( (0x$cgt >> 14) & (0x$cgt >> 1) & (0x$cgt >> 2) & 1 )) = 1 ]; then three=yes; fi
    say "== $id: PID 1 = $comm ($ep $*)"
    say "   SigCgt $cgt = $("$D" exec "$n" python3 -c "$DECODE" "$cgt")"
    say "   SigBlk $blk = $("$D" exec "$n" python3 -c "$DECODE" "$blk")"
    say "   SigIgn $ign = $("$D" exec "$n" python3 -c "$DECODE" "$ign")"
    say "   TERM, INT and QUIT all caught: $three; SIGTERM by SigCgt: $verdict"
    # an orphan: its parent exits at once, so it is re-parented to PID 1 and ends after 1 s
    "$D" exec "$n" sh -c '(sleep 1 &) ; true'
    sleep 5
    local zb; zb=$("$D" exec "$n" sh -c 'ps -eo stat= | grep -c "^Z" || true' | tr -d '\r')
    say "   zombies 5 s after an orphan ended: $zb"
    local t0 t1 code gr
    t0=$(date +%s.%N); "$D" stop -t 20 "$n" >/dev/null; t1=$(date +%s.%N)
    code=$("$D" inspect -f '{{.State.ExitCode}}' "$n")
    gr=no; "$D" logs "$n" 2>&1 | grep -q 'received SIGTERM: SIGTERM to every process' && gr=yes
    say "   docker stop: $(awk "BEGIN{printf \"%.2f\", $t1-$t0}") s, exit code $code, graceful stop of the entrypoint ran: $gr"
    { echo "===== docker logs $n"; "$D" logs "$n" 2>&1; } >> logs/pid1-probe-container-logs.txt
    "$D" rm -f -v "$n" >/dev/null
}
: > logs/pid1-probe-container-logs.txt
say "probe image: $IMG ($("$D" image inspect -f '{{.Id}}' "$IMG"))"
probe tini "$IMG" /usr/bin/tini -- $EP
probe tini-g "$IMG" /usr/bin/tini -g -- $EP
probe tini-s-g-p "$IMG" /usr/bin/tini -s -g -p SIGTERM -- $EP
probe dumb-init "$IMG" /usr/bin/dumb-init $EP
probe dumb-init-c "$IMG" /usr/bin/dumb-init --single-child $EP
probe sh-0.1.1-entrypoint "$IMG" $EP
if [ -n "$EP012" ]; then
    probe sh-0.1.2-entrypoint "$EP012" $EP
fi
