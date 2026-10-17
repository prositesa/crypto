#!/bin/bash
# review2-rt filter.sh: what happens when the log filter (sed) dies (OOM killer, a root shell),
# and when the container's stderr is closed (a log reader that went away).
source C:/Users/NSDAA/CRYPTO/.cache/router/review2-rt/lib.sh
OUT=$S/logs/filter-results.txt; CLOG=$S/logs/filter-container-logs.txt; : > "$OUT"; : > "$CLOG"
N=rv2rt-f
start $N f
wait_ready $N
sp=$("$D" exec $N pgrep -x -o sshd | tr -d '\r'); fp=$("$D" exec $N pgrep -x sed | tr -d '\r')
"$D" exec $N kill -s KILL "$fp"
sleep 2
w1=$(login whoami 2>&1 | tr '\n' ' ')
sleep 1
w2=$(login whoami 2>&1 | tr '\n' ' ')
run=$("$D" inspect -f '{{.State.Running}}' $N)
sp2=$("$D" exec $N pgrep -x -o sshd 2>/dev/null | tr -d '\r')
note "after SIGKILL to the filter: running=$run sshd $sp -> ${sp2:-none}; logins: '$w1' '$w2'"
note "log tail: $("$D" logs --tail 6 $N 2>&1 | sed 's/^trader-vps: //' | tr '\n' '|')"
ok F01 "the filter killed: sshd keeps running and logins still work (or the container restarts by itself)" \
    sh -c "{ [ '$run' = true ] && [ '$w1' = 'trader ' ] && [ '$w2' = 'trader ' ]; } || [ '$run' = false ]"
ec=; [ "$run" = false ] && ec=$(exitcode $N)
note "container exit code if it stopped: ${ec:-n/a}"
t0=$(now); "$D" stop -t 15 $N >/dev/null 2>&1; t1=$(now)
ok F02 "after that, the stop is still graceful: exit $(exitcode $N) after $(secs $t0 $t1) s" sh -c "[ $(exitcode $N) = 0 ] || [ $(exitcode $N) = 1 ]"
dump $N "filter killed"
echo "TOTAL $PASS PASS, $FAIL FAIL" | tee -a "$OUT"
