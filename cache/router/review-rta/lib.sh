#!/bin/bash
# Helpers for the runtime-adversary review (label rta). Source it from Git Bash.
export MSYS_NO_PATHCONV=1
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=trader-vps:0.1.0
R=/c/Users/NSDAA/CRYPTO/.cache/router/review-rta
K=$R/keys
PORT=2391
KEY="$(cat $K/rta_client.pub)"
VOLS="--mount type=volume,src=rta-home,dst=/home/trader,volume-nocopy --mount type=volume,src=rta-data,dst=/data,volume-nocopy --mount type=volume,src=rta-keys,dst=/etc/ssh/keys,volume-nocopy"
SSHO=(-p $PORT -o BatchMode=yes -o IdentitiesOnly=yes -o UserKnownHostsFile=/dev/null
      -o StrictHostKeyChecking=no -o ConnectTimeout=30 -o LogLevel=ERROR)
login() { ssh "${SSHO[@]}" -i "$K/rta_client" trader@127.0.0.1 "$@"; }
dk() { "$D" "$@"; }
# wait_listen NAME [COUNT]: until the log has COUNT "Server listening on 0.0.0.0" lines (default 1)
wait_listen() {
    local n=${2:-1} i
    for i in $(seq 1 60); do
        [ "$("$D" logs "$1" 2>&1 | grep -c 'Server listening on 0.0.0.0')" -ge "$n" ] && return 0
        [ "$("$D" inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = true ] || return 1
        sleep 1
    done
    return 1
}
hostfp() { ssh-keyscan -p $PORT -t ed25519 127.0.0.1 2>/dev/null | ssh-keygen -l -f - | awk '{print $2}'; }
now() { date +%s.%N; }
since() { awk "BEGIN{printf \"%.2f\", $(now)-$1}"; }
VSD="--mount type=volume,src=rta-disk,dst=/home/trader,volume-subpath=home --mount type=volume,src=rta-disk,dst=/data,volume-subpath=data --mount type=volume,src=rta-disk,dst=/etc/ssh/keys,volume-subpath=keys"
