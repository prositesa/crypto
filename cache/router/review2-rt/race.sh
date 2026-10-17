#!/bin/bash
# review2-rt race.sh: a stop signal that arrives after the "stopped before sshd started" check
# and before sshd is started. (1) a watcher inside the container sends SIGTERM to PID 1 the
# moment the log FIFO exists (between mkfifo and the start of sshd); (2) from outside, docker
# kill as soon as "starting sshd" shows in the log (a few attempts, timing dependent).
source C:/Users/NSDAA/CRYPTO/.cache/router/review2-rt/lib.sh
OUT=$S/logs/race-results.txt; CLOG=$S/logs/race-container-logs.txt; : > "$OUT"; : > "$CLOG"
N=rv2rt-q
summary() { "$D" logs "$1" 2>&1 | grep -E 'received SIG|stopped|still running|starting sshd|Received signal' | sed 's/^trader-vps: //' | tr '\n' '|'; }
for i in 1 2 3; do
    start $N q
    "$D" exec -d $N sh -c 'while [ ! -p /run/trader-vps/sshd-log ]; do :; done; kill -s TERM 1'
    t0=$(now); wait_exit $N 60; t1=$(now)
    s=$(summary $N)
    note "inside watcher #$i: exit $(exitcode $N), $(secs $t0 $t1) s from start: $s"
    dump $N "inside watcher $i"
    case $s in *"still running after 8 s"*sshd*) hit=$((${hit:-0} + 1)) ;; esac
done
ok Q01 "SIGTERM between the log FIFO and the start of sshd: sshd still gets SIGTERM at once (no 8 s wait, no SIGKILL of sshd) in ${hit:-0} of 3 tries it did NOT" test "${hit:-0}" = 0
hit2=0; tries=0
for i in 1 2 3 4 5 6; do
    start $N q
    tries=$((tries + 1))
    "$D" logs -f $N 2>&1 | while IFS= read -r line; do case $line in *"starting sshd"*) "$D" kill -s TERM $N >/dev/null 2>&1; break ;; esac; done
    wait_exit $N 60
    s=$(summary $N)
    note "outside trigger #$i: exit $(exitcode $N): $s"
    dump $N "outside trigger $i"
    case $s in *"still running after 8 s"*sshd*) hit2=$((hit2 + 1)) ;; esac
done
note "outside trigger: the 8 s path was taken in $hit2 of $tries tries"
echo "TOTAL $PASS PASS, $FAIL FAIL" | tee -a "$OUT"
