#!/bin/bash
# NATIVE measurement (linux/amd64, no qemu) of the signal dispositions of each PID 1 candidate,
# with Debian trixie's own builds of tini 0.19.0, dumb-init 1.2.5 and dash 0.5.12 (the versions
# of the arm64 image). Under qemu (the arm64 runs) /proc/1/status shows qemu's own handlers and
# hides a blocked mask, so these native values are what a native kernel, like the router's,
# reports. Throwaway: containers pn-* are removed.
set -u
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")" || exit 2
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=trader-vps-pid1-native:0
OUT=logs/pid1-native.txt
: > "$OUT"
say() { printf '%s\n' "$*" | tee -a "$OUT"; }
NAMES=(- HUP INT QUIT ILL TRAP ABRT BUS FPE KILL USR1 SEGV USR2 PIPE ALRM TERM STKFLT CHLD CONT STOP TSTP TTIN TTOU URG XCPU XFSZ VTALRM PROF WINCH IO PWR SYS)
decode() { # names of the set bits of a 64-bit hex mask (bit n-1 = signal n)
    local m=$1 out= i hi lo
    hi=$((16#${m:0:8})); lo=$((16#${m:8:8}))
    for i in $(seq 1 64); do
        if [ "$i" -le 32 ]; then b=$(( (lo >> (i - 1)) & 1 )); else b=$(( (hi >> (i - 33)) & 1 )); fi
        if [ "$b" = 1 ]; then
            if [ "$i" -le 31 ]; then out="$out,${NAMES[$i]}"; else out="$out,RT$((i))"; fi
        fi
    done
    [ -n "$out" ] && echo "${out#,}" || echo "-"
}
bit() { local m=$1 s=$2; echo $(( (16#${m:8:8} >> (s - 1)) & 1 )); }
READ_STATUS='while read -r k v; do case $k in SigBlk:|SigIgn:|SigCgt:|Name:) echo "$k $v";; esac; done < /proc/1/status'
COUNT_Z='n=0; for s in /proc/[0-9]*/stat; do read -r line < "$s" 2>/dev/null || continue; set -- ${line##*) }; [ "$1" = Z ] && n=$((n+1)); done; echo $n'
probe() { # probe ID ENTRYPOINT [ARGS...]
    local id=$1; shift
    local n=pn-$id
    "$D" rm -f -v "$n" >/dev/null 2>&1
    "$D" run -d --name "$n" --platform linux/amd64 --entrypoint "$1" "$IMG" "${@:2}" >/dev/null
    sleep 2
    local st name cgt blk ign
    st=$("$D" exec "$n" /bin/dash -c "$READ_STATUS" | tr -d '\r')
    name=$(printf '%s\n' "$st" | awk '/^Name:/{print $2}')
    cgt=$(printf '%s\n' "$st" | awk '/^SigCgt:/{print $2}')
    blk=$(printf '%s\n' "$st" | awk '/^SigBlk:/{print $2}')
    ign=$(printf '%s\n' "$st" | awk '/^SigIgn:/{print $2}')
    say "== $id: PID 1 = $name ($*)"
    say "   SigCgt $cgt = $(decode "$cgt")"
    say "   SigBlk $blk = $(decode "$blk")"
    say "   SigIgn $ign = $(decode "$ign")"
    local t q i
    t=$(bit "$cgt" 15); q=$(bit "$cgt" 3); i=$(bit "$cgt" 2)
    if [ "$t" = 1 ]; then v="caught (RouterOS would send SIGTERM and wait)"; else v="NOT caught (RouterOS: kill immediately)"; fi
    say "   SigCgt bits: TERM=$t INT=$i QUIT=$q -> SIGTERM $v"
    "$D" exec "$n" /bin/dash -c '(/bin/sleep 1 &) ; :'
    sleep 3
    say "   zombies 3 s after an orphan ended: $("$D" exec "$n" /bin/dash -c "$COUNT_Z" | tr -d '\r')"
    local t0 t1
    t0=$(date +%s.%N); "$D" stop -t 20 "$n" >/dev/null; t1=$(date +%s.%N)
    say "   docker stop: $(awk "BEGIN{printf \"%.2f\", $t1-$t0}") s, exit code $("$D" inspect -f '{{.State.ExitCode}}' "$n"); log: $("$D" logs "$n" 2>&1 | tr '\n' ' ')"
    "$D" rm -f -v "$n" >/dev/null
}
say "native probe image: $IMG ($("$D" image inspect -f '{{.Os}}/{{.Architecture}} {{.Id}}' "$IMG"))"
probe tini /bin/tini -- /bin/dash /probe.sh
probe tini-static /bin/tini-static -- /bin/dash /probe.sh
probe tini-g /bin/tini -g -- /bin/dash /probe.sh
probe tini-s-g-p /bin/tini -s -g -p SIGTERM -- /bin/dash /probe.sh
probe dumb-init /bin/dumb-init /bin/dash /probe.sh
probe dumb-init-c /bin/dumb-init --single-child /bin/dash /probe.sh
probe dash-pid1 /bin/dash /probe.sh
