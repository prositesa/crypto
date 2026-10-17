#!/bin/bash
# RouterOS-compatibility probes of trader-vps:0.1.0 (reviewer "routeros"). Simulates runtime
# differences RouterOS may have (fewer capabilities, no devpts, copy-on-first-use mounts,
# kill + start of the SAME container, an injected TZ). Keys live only inside the client container.
set -u
export MSYS_NO_PATHCONV=1
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=trader-vps:0.1.0
P=review-routeros
NET=$P-net
OUT=/c/Users/NSDAA/CRYPTO/.cache/router/review-routeros/results.txt
: > "$OUT"
log() { printf '%s\n' "$*" | tee -a "$OUT"; }
SSHO="-o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=25 -o LogLevel=ERROR -i /tmp/rk"

wait_ready() { # NAME -> 0 when sshd listens, 1 when the container stopped / timeout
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

probe() { # probe LABEL docker-run-args...  (starts, tries login and a PTY, prints, removes)
    local label=$1; shift
    local n=$P-$label
    "$D" run -d --name "$n" --network $NET --platform linux/arm64 -e AUTHORIZED_KEY="$PUB" "$@" $IMG >/dev/null 2>&1
    if wait_ready "$n"; then
        local id pty
        id=$(login "$n" id 2>&1 | tr '\n' ' ')
        pty=$(login "$n" -tt tty 2>&1 | tr -d '\r' | tr '\n' ' ')
        log "[$label] sshd listening; login: ${id:-<empty>}; ssh -tt tty: ${pty:-<empty>}"
    else
        log "[$label] sshd NOT listening; state=$("$D" inspect -f '{{.State.Status}} exit={{.State.ExitCode}}' "$n")"
    fi
    "$D" logs "$n" 2>&1 | grep -Ei 'error|fatal|denied|not permitted|refused|failed|cannot|chroot|bad owner' | head -6 | sed "s/^/    [$label log] /" | tee -a "$OUT"
    "$D" rm -f -v "$n" >/dev/null 2>&1
}

log "== capability probes (Docker default set unless noted)"
probe base $ANON
probe dropall --cap-drop ALL $ANON
for cap in CHOWN DAC_OVERRIDE FOWNER FSETID KILL SETGID SETUID SETPCAP NET_BIND_SERVICE NET_RAW SYS_CHROOT MKNOD AUDIT_WRITE SETFCAP; do
    probe "no-$(echo $cap | tr 'A-Z_' 'a-z-')" --cap-drop "$cap" $ANON
done
probe minimal --cap-drop ALL --cap-add CHOWN --cap-add SETUID --cap-add SETGID --cap-add SYS_CHROOT --cap-add NET_BIND_SERVICE $ANON

log "== no devpts inside the container (tmpfs over /dev/pts)"
probe nodevpts --mount type=tmpfs,dst=/dev/pts $ANON
n=$P-nodevpts2
"$D" run -d --name $n --network $NET --platform linux/arm64 -e AUTHORIZED_KEY="$PUB" --mount type=tmpfs,dst=/dev/pts $ANON $IMG >/dev/null
wait_ready $n
log "[nodevpts] ssh -T (no PTY) command: $(login $n -T 'echo ok-without-pty; python3 -c "print(6*7)"' 2>&1 | tr '\n' ' ')"
"$D" rm -f -v $n >/dev/null 2>&1

log "== copy-on-first-use volumes (RouterOS: a src that does not exist is filled from dst)"
n=$P-copy
"$D" run -d --name $n --network $NET --platform linux/arm64 -e AUTHORIZED_KEY="$PUB" \
    --mount type=volume,src=$P-home,dst=/home/trader --mount type=volume,src=$P-data,dst=/data \
    --mount type=volume,src=$P-keys,dst=/etc/ssh/keys $IMG >/dev/null
wait_ready $n && log "[copy] sshd listening; login: $(login $n id 2>&1)"
log "[copy] home after first start: $("$D" exec $n ls -lan /home/trader | tr '\n' '|')"
log "[copy] keys dir: $("$D" exec $n ls -lan /etc/ssh/keys | tr '\n' '|')"
log "[copy] 'prepared an empty' line in log: $("$D" logs $n 2>&1 | grep -c 'prepared an empty')"
fp1=$("$D" logs $n 2>&1 | grep 'host key fingerprint' | tail -1)

log "== kill (SIGKILL, as a stop without grace) then start the SAME container (root-dir persists)"
"$D" kill -s KILL $n >/dev/null
log "[kill] state after kill: $("$D" inspect -f '{{.State.Status}} exit={{.State.ExitCode}}' $n)"
"$D" start $n >/dev/null
sleep 3
if wait_ready $n; then log "[kill] restarted, login: $(login $n id 2>&1)"; else log "[kill] NOT listening after restart"; fi
fp2=$("$D" logs $n 2>&1 | grep 'host key fingerprint' | tail -1)
log "[kill] fingerprint before: $fp1"
log "[kill] fingerprint after:  $fp2"
log "[kill] pid file and run dir: $("$D" exec $n sh -c 'ls -la /run/sshd.pid /run/sshd 2>&1' | tr '\n' '|')"
t0=$(date +%s); "$D" stop -t 10 $n >/dev/null; t1=$(date +%s)
log "[stop] docker stop -t 10 (SIGTERM from image StopSignal) took $((t1-t0)) s, exit=$("$D" inspect -f '{{.State.ExitCode}}' $n)"
"$D" rm -f -v $n >/dev/null

log "== injected TZ (RouterOS doc example shows TZ=manual in a container env)"
n=$P-tz
"$D" run -d --name $n --network $NET --platform linux/arm64 -e AUTHORIZED_KEY="$PUB" -e TZ=manual $ANON $IMG >/dev/null
wait_ready $n
log "[tz] PID-1 tree env TZ: $("$D" exec $n sh -c 'tr "\0" "\n" < /proc/1/environ | grep ^TZ=; pid=$(pgrep -o sshd); tr "\0" "\n" < /proc/$pid/environ | grep ^TZ=' | tr '\n' ' ')"
log "[tz] TZ=manual date +%Z%z: $("$D" exec $n sh -c 'date +%Z%z')"
log "[tz] ssh session: $(login $n 'echo TZ=$TZ; date +%Z' 2>&1 | tr '\n' ' ')"
"$D" rm -f -v $n >/dev/null

cleanup
log "== cleanup: containers left: $("$D" ps -a --format '{{.Names}}' | grep -c "^$P-") volumes left: $("$D" volume ls -q | grep -c "^$P-")"
