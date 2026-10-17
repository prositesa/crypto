#!/bin/bash
# Second round (reviewer "routeros"): the smallest capability set that works, the port-22 bind
# when unprivileged ports start at 1024 (Docker sets 0, RouterOS unknown), and a stop with an
# open SSH session under that smallest set (no CAP_KILL).
set -u
export MSYS_NO_PATHCONV=1
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=trader-vps:0.1.0
P=review-routeros
NET=$P-net
OUT=/c/Users/NSDAA/CRYPTO/.cache/router/review-routeros/results2.txt
: > "$OUT"
log() { printf '%s\n' "$*" | tee -a "$OUT"; }
SSHO="-o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=25 -o LogLevel=ERROR -i /tmp/rk"
wait_ready() {
    local i
    for i in $(seq 1 60); do
        "$D" logs "$1" 2>&1 | grep -q "Server listening" && return 0
        [ "$("$D" inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = true ] || return 1
        sleep 2
    done
    return 1
}
cli() { "$D" exec $P-cli "$@"; }
login() { local host=$1; shift; cli ssh $SSHO "trader@$host" "$@"; }
cleanup() {
    for c in $("$D" ps -a --format '{{.Names}}' | grep "^$P-"); do "$D" rm -f -v "$c" >/dev/null 2>&1; done
    for v in $("$D" volume ls -q | grep "^$P-"); do "$D" volume rm "$v" >/dev/null 2>&1; done
    "$D" network rm $NET >/dev/null 2>&1
}
cleanup
"$D" network create $NET >/dev/null
"$D" run -d --name $P-cli --network $NET --platform linux/arm64 --entrypoint /usr/bin/tini $IMG -- sleep 86400 >/dev/null
cli ssh-keygen -q -t ed25519 -N '' -C rk -f /tmp/rk
PUB=$(cli cat /tmp/rk.pub)
ANON="--mount type=volume,dst=/home/trader --mount type=volume,dst=/data --mount type=volume,dst=/etc/ssh/keys"
MIN="--cap-drop ALL --cap-add CHOWN --cap-add FOWNER --cap-add SETUID --cap-add SETGID --cap-add SYS_CHROOT --cap-add AUDIT_WRITE"

probe() {
    local label=$1; shift
    local n=$P-$label
    "$D" run -d --name "$n" --network $NET --platform linux/arm64 -e AUTHORIZED_KEY="$PUB" "$@" $IMG >/dev/null 2>&1
    if wait_ready "$n"; then
        log "[$label] sshd listening; login: $(login "$n" id 2>&1 | tr '\n' ' '); ssh -tt tty: $(login "$n" -tt tty 2>&1 | tr -d '\r' | tr '\n' ' ')"
        log "[$label] CapEff of PID 1: $("$D" exec "$n" sh -c 'grep CapEff /proc/1/status')"
    else
        log "[$label] sshd NOT listening; state=$("$D" inspect -f '{{.State.Status}} exit={{.State.ExitCode}}' "$n")"
    fi
    "$D" logs "$n" 2>&1 | grep -Ei 'error|fatal|denied|not permitted|refused|failed|cannot|bind' | head -4 | sed "s/^/    [$label log] /" | tee -a "$OUT"
}

probe min6 $MIN $ANON
probe port1024-min6 --sysctl net.ipv4.ip_unprivileged_port_start=1024 $MIN $ANON
"$D" rm -f -v $P-port1024-min6 >/dev/null 2>&1
probe port1024-min7 --sysctl net.ipv4.ip_unprivileged_port_start=1024 $MIN --cap-add NET_BIND_SERVICE $ANON
"$D" rm -f -v $P-port1024-min7 >/dev/null 2>&1

log "== stop with an open SSH session, smallest set (no CAP_KILL)"
n=$P-min6
"$D" exec -d $P-cli ssh $SSHO trader@$n 'sleep 300'
sleep 4
log "[min6] processes before stop: $("$D" exec $n ps -eo user,pid,pgid,comm --no-headers | tr -s ' ' | tr '\n' '|')"
t0=$(date +%s%N); "$D" stop -t 10 $n >/dev/null; t1=$(date +%s%N)
log "[min6] docker stop -t 10 with an open session took $(( (t1-t0)/1000000 )) ms, exit=$("$D" inspect -f '{{.State.ExitCode}}' $n)"
"$D" logs $n 2>&1 | tail -3 | sed 's/^/    [min6 tail] /' | tee -a "$OUT"
cleanup
log "== cleanup: containers left: $("$D" ps -a --format '{{.Names}}' | grep -c "^$P-") volumes left: $("$D" volume ls -q | grep -c "^$P-") network: $("$D" network ls -q --filter name=$NET | wc -l)"
