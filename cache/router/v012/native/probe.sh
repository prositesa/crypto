#!/bin/dash
# Native (amd64) stand-in for the trader-vps entrypoint, only for measuring PID 1 signal
# dispositions without qemu: the same traps (TERM, INT, QUIT, HUP), one background child, and
# a wait loop like the entrypoint's. On TERM/INT/QUIT it ends the child and exits 0.
STOP=
trap 'STOP=TERM; kill -s TERM -- -1 2>/dev/null' TERM
trap 'STOP=INT; kill -s TERM -- -1 2>/dev/null' INT
trap 'STOP=QUIT; kill -s TERM -- -1 2>/dev/null' QUIT
trap ':' HUP
/bin/sleep 100000 &
CHILD=$!
while [ -z "$STOP" ]; do
    wait "$CHILD"
    kill -0 "$CHILD" 2>/dev/null || break
done
# collect what is left, as the entrypoint's stop loop does with sleep 0.2
i=0
while [ $i -lt 10 ]; do /bin/sleep 0.2; i=$((i + 1)); done
echo "probe.sh: stopped (signal: ${STOP:-none})"
