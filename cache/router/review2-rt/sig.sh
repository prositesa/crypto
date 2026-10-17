#!/bin/bash
# review2-rt sig.sh: PID 1 signals, graceful stops, the grace kill, orphans, sshd death, the CR
# filter (trader-vps 0.1.2, arm64 under emulation, RouterOS-like ip_unprivileged_port_start).
source C:/Users/NSDAA/CRYPTO/.cache/router/review2-rt/lib.sh
OUT=$S/logs/sig-results.txt; CLOG=$S/logs/sig-container-logs.txt; : > "$OUT"; : > "$CLOG"
N=rv2rt-s
TAGS="tmux nohup fg pty root"
stopped_files() { "$D" cp "$1:/data/." - 2>/dev/null | tar -tf - 2>/dev/null | sed 's#^\./##' | grep . | sort | tr '\n' ' '; }
start_programs() { # five SIGTERM-trapping programs: tmux, setsid+nohup, ssh fg, ssh pty, root exec
    clear_data "$1"
    login 'tmux new-session -d -s bot "python3 /usr/local/bin/rt-trap.py tmux"; setsid nohup python3 /usr/local/bin/rt-trap.py nohup >/dev/null 2>&1 </dev/null & sleep 1' >/dev/null 2>&1
    (login 'python3 /usr/local/bin/rt-trap.py fg' >/dev/null 2>&1 &)
    (login -tt 'python3 /usr/local/bin/rt-trap.py pty' >/dev/null 2>&1 &)
    "$D" exec -d "$1" python3 /usr/local/bin/rt-trap.py root
    local i; for i in $(seq 1 40); do [ "$("$D" exec "$1" sh -c 'ls /data | grep -c "^started-"')" -ge 5 ] && return 0; sleep 1; done; return 1
}
all_got_term() { local f=$1 t; for t in $TAGS; do case " $f " in *" got-SIGTERM-$t "*) ;; *) return 1 ;; esac; done; return 0; }
bit() { local hex=$1 sig=$2; echo $(( (0x$hex >> (sig - 1)) & 1 )); }

# ---- 1. PID 1 catches the stop signals ------------------------------------------------------
start $N s
wait_ready $N || note "not ready"
put_helpers $N
st=$("$D" exec $N sh -c 'grep -E "^Sig(Blk|Ign|Cgt)" /proc/1/status' | tr -s '\t\n' '  ')
cgt=$("$D" exec $N sh -c 'sed -n "s/^SigCgt:\t//p" /proc/1/status' | tr -d '\r\n')
note "PID 1: $st"
ok G01 "SigCgt $cgt has TERM=$(bit $cgt 15) INT=$(bit $cgt 2) QUIT=$(bit $cgt 3) HUP=$(bit $cgt 1) CHLD=$(bit $cgt 17)" \
    test "$(bit $cgt 15)$(bit $cgt 2)$(bit $cgt 3)$(bit $cgt 1)" = 1111
ign=$("$D" exec $N sh -c 'sed -n "s/^SigIgn:\t//p;s/^SigBlk:\t//p" /proc/1/status' | tr -d '\r' | tr '\n' ' ')
ok G02 "PID 1 neither ignores nor blocks anything (SigIgn/SigBlk: $ign)" test "$ign" = "0000000000000000 0000000000000000 "
cmd=$("$D" exec $N sh -c 'tr "\0" " " < /proc/1/cmdline')
ok G03 "PID 1 is the entrypoint, no tini ($cmd)" sh -c "echo '$cmd' | grep -q 'trader-vps-entrypoint' && ! echo '$cmd' | grep -q tini"

# ---- 2. docker stop (SIGTERM, -t 10 like stop-time 10 s) with five programs -----------------
start_programs $N || note "programs did not all start: $(dfiles $N)"
t0=$(now); "$D" stop $N >/dev/null; t1=$(now)
ec=$(exitcode $N); f=$(stopped_files $N); lg=$("$D" logs $N 2>&1)
ok G10 "docker stop: exit $ec after $(secs $t0 $t1) s (under 3 s)" awk "BEGIN{exit !($(secs $t0 $t1) < 3 && $ec == 0)}"
ok G11 "docker stop: every program got SIGTERM ($f)" all_got_term "$f"
ok G12 "docker stop: log has 'received SIGTERM' and 'stopped (signal: TERM)'" sh -c "echo \"\$0\" | grep -q 'received SIGTERM: SIGTERM to every process' && echo \"\$0\" | grep -q 'stopped (signal: TERM)'" "$lg"
ok G13 "docker stop: sshd's last line passed the filter ('Received signal 15; terminating.')" sh -c "echo \"\$0\" | grep -q 'Received signal 15; terminating.'" "$lg"
ok G14 "docker stop: no 'still running' line (all obeyed)" sh -c "! echo \"\$0\" | grep -q 'still running'" "$lg"
dump $N "after docker stop"

# ---- 3. docker kill -s INT and -s QUIT (same container, restarted) ---------------------------
for sig in INT QUIT; do
    dstart $N
    start_programs $N || note "programs did not all start ($sig): $(dfiles $N)"
    t0=$(now); "$D" kill -s $sig $N >/dev/null; wait_exit $N 60; t1=$(now)
    ec=$(exitcode $N); f=$(stopped_files $N); lg=$("$D" logs --tail 40 $N 2>&1)
    ok G2$sig "docker kill -s $sig: exit $ec after $(secs $t0 $t1) s, every program got SIGTERM ($f)" \
        sh -c "[ $ec = 0 ] && awk 'BEGIN{exit !($(secs $t0 $t1) < 4)}' && echo '$f' | grep -q got-SIGTERM-tmux && echo '$f' | grep -q got-SIGTERM-root && echo '$f' | grep -q got-SIGTERM-nohup"
    ok G2${sig}b "docker kill -s $sig: log 'received SIG$sig' then 'stopped (signal: $sig)'" sh -c "echo \"\$0\" | grep -q 'received SIG$sig: SIGTERM' && echo \"\$0\" | grep -q 'stopped (signal: $sig)'" "$lg"
    note "programs' files: $f"
done
dump $N "after INT and QUIT"

# ---- 4. HUP and signals without a trap: the box keeps running --------------------------------
dstart $N
"$D" logs $N > /dev/null 2>&1
before=$(listening $N)
for i in $(seq 1 30); do [ "$(listening $N)" -ge 1 ] && "$D" exec $N pgrep -x sshd >/dev/null 2>&1 && break; sleep 1; done
spid=$("$D" exec $N pgrep -x -o sshd | tr -d '\r'); fpid=$("$D" exec $N pgrep -x sed | tr -d '\r')
"$D" kill -s HUP $N >/dev/null; sleep 4
spid2=$("$D" exec $N pgrep -x -o sshd | tr -d '\r'); fpid2=$("$D" exec $N pgrep -x sed | tr -d '\r')
w=$(login whoami 2>&1)
ok G30 "docker kill -s HUP: still running, sshd pid $spid->$spid2, filter $fpid->$fpid2, login '$w'" \
    sh -c "[ '$("$D" inspect -f '{{.State.Running}}' $N)' = true ] && [ '$spid' = '$spid2' ] && [ '$fpid' = '$fpid2' ] && [ '$w' = trader ]"
ok G31 "HUP: log 'received SIGHUP' and sshd re-listened (Server listening lines $before -> $(listening $N))" \
    sh -c "\"$D\" logs $N 2>&1 | grep -q 'received SIGHUP: sshd re-reads' && [ $(listening $N) -gt $before ]"
for sig in USR1 USR2 ALRM PIPE WINCH TSTP TTIN URG; do "$D" kill -s $sig $N >/dev/null 2>&1; done
sleep 3
"$D" exec $N sh -c 'kill -s USR1 1; kill -s ALRM 1; kill -s PIPE 1' 2>/dev/null
sleep 2
w=$(login whoami 2>&1); stt=$("$D" exec $N sh -c 'sed -n "s/^State:\t//p" /proc/1/status' | tr -d '\r')
ok G32 "USR1 USR2 ALRM PIPE WINCH TSTP TTIN URG (docker kill) and USR1 ALRM PIPE (from inside): running, PID 1 state '$stt', login '$w'" \
    sh -c "[ '$("$D" inspect -f '{{.State.Running}}' $N)' = true ] && [ '$w' = trader ] && echo '$stt' | grep -q '^S'"
t0=$(now); "$D" stop $N >/dev/null; t1=$(now)
ok G33 "after those signals docker stop is still graceful: exit $(exitcode $N) after $(secs $t0 $t1) s" sh -c "[ $(exitcode $N) = 0 ] && awk 'BEGIN{exit !($(secs $t0 $t1) < 3)}'"
dump $N "after HUP and untrapped signals"

# ---- 5. a program that ignores SIGTERM: killed after the 8 s grace ---------------------------
dstart $N
clear_data $N
login 'setsid nohup python3 /usr/local/bin/rt-trap.py ign-trader ignore >/dev/null 2>&1 </dev/null & sleep 1' >/dev/null 2>&1
"$D" exec -d $N python3 /usr/local/bin/rt-trap.py ign-root ignore
"$D" exec -d -u trader $N sh -c 'trap "" TERM; exec sleep 1000'
for i in $(seq 1 30); do [ "$("$D" exec $N sh -c 'ls /data | grep -c "^started-ign"')" -ge 2 ] && break; sleep 1; done
t0=$(now); "$D" stop -t 30 $N >/dev/null; t1=$(now); el=$(secs $t0 $t1)
lg=$("$D" logs --tail 12 $N 2>&1)
note "$(echo "$lg" | grep -E 'still running|stopped' | tr '\n' '|')"
ok G40 "ignoring SIGTERM (trader python, root python, trader sleep): stop after $el s (8 to 10.5 s), exit $(exitcode $N)" \
    sh -c "[ $(exitcode $N) = 0 ] && awk 'BEGIN{exit !($el >= 8 && $el < 10.5)}'"
ok G41 "the log names what was killed after 8 s (python3 and sleep)" sh -c "echo \"\$0\" | grep 'still running after 8 s, now killed' | grep -q python3 && echo \"\$0\" | grep 'still running after 8 s' | grep -q sleep" "$lg"
# the same with docker stop's default 10 s (RouterOS stop-time 10 s): PID 1 must finish first
dstart $N
login 'setsid nohup python3 /usr/local/bin/rt-trap.py ign-trader ignore >/dev/null 2>&1 </dev/null & sleep 1' >/dev/null 2>&1
sleep 2
t0=$(now); "$D" stop $N >/dev/null; t1=$(now); el=$(secs $t0 $t1); ec=$(exitcode $N)
ok G42 "same with a 10 s stop timeout: PID 1 ended by itself (exit $ec, not 137) after $el s" sh -c "[ $ec = 0 ]"
dump $N "after ignorer stops"

# ---- 6. orphans: 50 that end together, 50 that end one by one, 0 zombies ---------------------
dstart $N
login 'for i in $(seq 1 50); do (sleep 5 &); done; echo spawned' >/dev/null 2>&1
"$D" exec $N sh -c 'for i in $(seq 1 50); do (sleep $((3 + i % 7)) &); done'
o1=$("$D" exec $N sh -c 'ps -eo ppid=,comm= | awk "\$1==1 && \$2==\"sleep\"" | wc -l' | tr -d '\r')
sleep 14
z=$("$D" exec $N sh -c 'ps -eo stat= | grep -c "^Z"' | tr -d '\r')
o2=$("$D" exec $N sh -c 'ps -eo ppid=,comm= | awk "\$1==1 && \$2==\"sleep\"" | wc -l' | tr -d '\r')
ok G50 "100 orphans adopted by PID 1 ($o1 sleep children of PID 1 seen), after they end: $z zombies, $o2 left" sh -c "[ $o1 -ge 90 ] && [ $z = 0 ] && [ $o2 = 0 ]"
# orphans that end DURING the stop are collected too (no 'still running' line, fast stop)
"$D" exec $N sh -c 'for i in $(seq 1 50); do (sleep 1 &); done'
t0=$(now); "$D" stop $N >/dev/null; t1=$(now)
ok G51 "50 orphans ending during the stop: exit $(exitcode $N) after $(secs $t0 $t1) s, no 'still running'" sh -c "[ $(exitcode $N) = 0 ] && ! \"$D\" logs --tail 5 $N 2>&1 | grep -q 'still running'"

# ---- 7. sshd death stops the container with exit 1 -------------------------------------------
for how in KILL TERM SEGV; do
    dstart $N
    clear_data $N
    login 'tmux new-session -d -s bot "python3 /usr/local/bin/rt-trap.py tmux"; sleep 1' >/dev/null 2>&1
    sleep 2
    t0=$(now); "$D" exec $N sh -c "kill -s $how \$(pgrep -x -o sshd)"; wait_exit $N 60; t1=$(now)
    ec=$(exitcode $N); f=$(stopped_files $N); lg=$("$D" logs --tail 8 $N 2>&1)
    note "$(echo "$lg" | grep -E 'sshd ended|stopped' | tr '\n' '|')"
    ok G6$how "sshd killed with SIG$how: container exit $ec after $(secs $t0 $t1) s, tmux program got SIGTERM ($f)" \
        sh -c "[ $ec = 1 ] && echo '$f' | grep -q got-SIGTERM-tmux && echo \"\$0\" | grep -q 'sshd ended on its own'" "$lg"
done
# sshd death while a trader program ignores SIGTERM: killed after 8 s, still exit 1
dstart $N
login 'setsid nohup python3 /usr/local/bin/rt-trap.py ign ignore >/dev/null 2>&1 </dev/null & sleep 1' >/dev/null 2>&1
sleep 2
t0=$(now); "$D" exec $N sh -c 'kill -s KILL $(pgrep -x -o sshd)'; wait_exit $N 60; t1=$(now)
ok G64 "sshd death with a program ignoring SIGTERM: exit $(exitcode $N) after $(secs $t0 $t1) s (8-10.5 s)" \
    sh -c "[ $(exitcode $N) = 1 ] && awk 'BEGIN{exit !($(secs $t0 $t1) >= 8 && $(secs $t0 $t1) < 10.5)}'"
dump $N "after sshd deaths"

# ---- 8. carriage returns in the container log -------------------------------------------------
dstart $N
login true; login_wrong true 2>/dev/null; login -tt 'exit' >/dev/null 2>&1
"$D" stop $N >/dev/null
crs=$("$D" logs $N 2>&1 | tr -cd '\r' | wc -c); lines=$("$D" logs $N 2>&1 | wc -l)
ok G70 "whole container log ($lines lines, 13 starts and stops, logins ok/refused/pty): $crs CR bytes" test "$crs" = 0
ok G71 "sshd lines intact: 'Server listening on 0.0.0.0 port 22.' and 'Failed publickey' end with '.' or the key, no stray r" \
    sh -c "\"$D\" logs $N 2>&1 | grep -q '^Server listening on 0.0.0.0 port 22\.\$' && \"$D\" logs $N 2>&1 | grep -q 'Failed publickey for trader'"
ok G72 "sshd's log goes to stderr, the entrypoint's info to stdout" sh -c "\"$D\" logs $N 2>/dev/null | grep -q 'starting sshd' && ! \"$D\" logs $N 2>/dev/null | grep -q 'Server listening' && \"$D\" logs $N 2>&1 >/dev/null | grep -q 'Server listening'"
dump $N "final"
echo "TOTAL $PASS PASS, $FAIL FAIL" | tee -a "$OUT"
