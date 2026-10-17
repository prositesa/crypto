#!/bin/bash
# review2-rt orphans.sh: orphans of PID 1 are collected (50 via SSH as trader, 50 via exec as
# root, then a burst of 50 that end at the same instant), and the stop timeout with an ignorer
# measured with an explicit 10 s timeout (RouterOS stop-time 10 s).
source C:/Users/NSDAA/CRYPTO/.cache/router/review2-rt/lib.sh
OUT=$S/logs/orphans-results.txt; CLOG=$S/logs/orphans-container-logs.txt; : > "$OUT"; : > "$CLOG"
N=rv2rt-s
dstart $N
count_orph() { "$D" exec $N sh -c 'ps -eo ppid=,comm= | awk -v c="$1" "\$1==1 && \$2==c" | wc -l' sh "$1" | tr -d '\r'; }
zomb() { "$D" exec $N sh -c 'ps -eo stat= | grep -c "^Z"' | tr -d '\r'; }
login 'for i in $(seq 1 50); do (sleep 40 </dev/null >/dev/null 2>&1 &); done' >/dev/null 2>&1
"$D" exec $N sh -c 'for i in $(seq 1 50); do (sleep $((30 + i % 9)) &); done'
o1=$("$D" exec $N sh -c 'ps -eo ppid=,user=,comm= | awk "\$1==1 && \$3==\"sleep\" {print \$2}" | sort | uniq -c | tr "\n" " "' | tr -d '\r')
note "sleep orphans of PID 1 by user: $o1"
maxz=0
for i in $(seq 1 30); do
    z=$(zomb); [ "$z" -gt "$maxz" ] && maxz=$z
    [ "$(count_orph sleep)" = 0 ] && break
    sleep 2
done
z=$(zomb); left=$(count_orph sleep)
ok O01 "100 orphans (50 trader via SSH, 50 root via exec; $o1): all ended and collected, $z zombies now, $left left, highest zombie count seen while they ended: $maxz" \
    sh -c "echo '$o1' | grep -q '50 trader' && echo '$o1' | grep -q '50 root' && [ $z = 0 ] && [ $left = 0 ]"
# burst: 50 orphans blocked on one FIFO end at the same instant when the writer closes it
login 'mkfifo /tmp/go1; for i in $(seq 1 50); do (exec cat /tmp/go1 </dev/null >/dev/null 2>&1 &); done; sleep 3' >/dev/null 2>&1
b=$(count_orph cat)
login 'exec 3>/tmp/go1; sleep 0.5; exec 3>&-' >/dev/null 2>&1
sleep 3
z=$(zomb); left=$(count_orph cat)
ok O02 "burst: $b orphans ending at the same instant: $z zombies, $left left after 3 s" sh -c "[ $b = 50 ] && [ $z = 0 ] && [ $left = 0 ]"
# burst while PID 1 is busy with a HUP trap
login 'mkfifo /tmp/go2; for i in $(seq 1 50); do (exec cat /tmp/go2 </dev/null >/dev/null 2>&1 &); done; sleep 3' >/dev/null 2>&1
b2=$(count_orph cat)
(login 'exec 3>/tmp/go2; sleep 0.5; exec 3>&-' >/dev/null 2>&1 &)
sleep 0.4; "$D" kill -s HUP $N >/dev/null
sleep 5
z=$(zomb); left=$(count_orph cat)
ok O03 "burst of $b2 during a SIGHUP to PID 1: $z zombies, $left left" sh -c "[ $b2 = 50 ] && [ $z = 0 ] && [ $left = 0 ]"
# the grace with an explicit 10 s timeout (RouterOS stop-time 10 s)
put_helpers $N
login 'setsid nohup python3 /usr/local/bin/rt-trap.py ign ignore >/dev/null 2>&1 </dev/null & sleep 1' >/dev/null 2>&1
sleep 2
t0=$(now); "$D" stop -t 10 $N >/dev/null; t1=$(now)
ok O04 "ignorer, docker stop -t 10: PID 1 ended by itself, exit $(exitcode $N) after $(secs $t0 $t1) s" sh -c "[ $(exitcode $N) = 0 ]"
dump $N final
echo "TOTAL $PASS PASS, $FAIL FAIL" | tee -a "$OUT"
