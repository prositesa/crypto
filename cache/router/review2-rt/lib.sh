#!/bin/bash
# review2-rt: shared helpers for the runtime-adversary review of trader-vps 0.1.2 (arm64 under
# emulation). Containers and volumes are named rv2rt-*; everything is removed by cleanup.sh.
set -u
export MSYS_NO_PATHCONV=1
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=${IMG:-trader-vps:0.1.2}
S=C:/Users/NSDAA/CRYPTO/.cache/router/review2-rt
KD="C:/Users/NSDAA/AppData/Local/Temp/claude/C--Users-NSDAA-CRYPTO/4dacd28e-6ae5-461e-8ef4-26ff2367b9c7/scratchpad/rt2keys"
KEY=$KD/k
WRONG=$KD/w
PUB=$(cat "$KD/k.pub")
PORT=${PORT:-2297}
OUT=${OUT:-$S/logs/results.txt}
CLOG=${CLOG:-$S/logs/container-logs.txt}
PASS=${PASS:-0}; FAIL=${FAIL:-0}
rec() { printf '%s %s %s\n' "$1" "$2" "$3" | tee -a "$OUT"; if [ "$2" = PASS ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); fi; }
ok() { local id=$1 text=$2; shift 2; if "$@" >/dev/null 2>&1; then rec "$id" PASS "$text"; else rec "$id" FAIL "$text"; fi; }
note() { printf '   %s\n' "$*" | tee -a "$OUT"; }
SSHO=(-p "$PORT" -o BatchMode=yes -o IdentitiesOnly=yes -o UserKnownHostsFile=/dev/null
      -o StrictHostKeyChecking=no -o ConnectTimeout=30 -o LogLevel=ERROR)
login() { ssh "${SSHO[@]}" -i "$KEY" trader@127.0.0.1 "$@"; }
login_wrong() { ssh "${SSHO[@]}" -i "$WRONG" trader@127.0.0.1 "$@"; }
vols() { echo "--mount type=volume,src=rv2rt-$1-home,dst=/home/trader,volume-nocopy --mount type=volume,src=rv2rt-$1-data,dst=/data,volume-nocopy --mount type=volume,src=rv2rt-$1-keys,dst=/etc/ssh/keys,volume-nocopy"; }
# RouterOS-like start: unprivileged ports from 1024 (as the router log showed)
ROS="--sysctl net.ipv4.ip_unprivileged_port_start=1024"
start() { # start NAME VOLSET extra...
    local n=$1 v=$2; shift 2
    "$D" rm -f -v "$n" >/dev/null 2>&1
    # shellcheck disable=SC2046
    "$D" run -d --name "$n" --platform linux/arm64 -p 127.0.0.1:$PORT:22 -e AUTHORIZED_KEY="$PUB" $ROS $(vols "$v") "$@" "$IMG" >/dev/null
}
listening() { "$D" logs "$1" 2>&1 | grep -c 'Server listening on 0.0.0.0'; }
wait_ready() { # NAME [COUNT]
    local want=${2:-1} i
    for i in $(seq 1 90); do
        [ "$(listening "$1")" -ge "$want" ] && return 0
        [ "$("$D" inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = true ] || return 1
        sleep 1
    done
    return 1
}
wait_exit() { local i; for i in $(seq 1 ${2:-60}); do [ "$("$D" inspect -f '{{.State.Running}}' "$1")" = false ] && return 0; sleep 0.5; done; return 1; }
exitcode() { "$D" inspect -f '{{.State.ExitCode}}' "$1"; }
now() { date +%s.%N; }
secs() { awk "BEGIN{printf \"%.2f\", $2-$1}"; }
dump() { { echo "===== docker logs $1 ($2)"; "$D" logs "$1" 2>&1; } >> "$CLOG"; }
put_helpers() { "$D" cp "$S/helpers/trap.py" "$1:/usr/local/bin/rt-trap.py"; }
dfiles() { "$D" exec "$1" sh -c 'ls /data 2>/dev/null' | tr '\n' ' '; }
clear_data() { "$D" exec "$1" sh -c 'o=/data/old-$(date +%s%N); mkdir -p $o; for f in /data/started-* /data/got-*; do [ -e "$f" ] && mv "$f" $o/; done; :'; }
dstart() { # docker start NAME, then wait for a NEW "Server listening on 0.0.0.0" line
    local n0; n0=$(listening "$1"); "$D" start "$1" >/dev/null; wait_ready "$1" $((n0 + 1))
}
