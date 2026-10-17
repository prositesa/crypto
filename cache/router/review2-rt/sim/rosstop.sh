#!/bin/sh
# review2-rt: rosstop.sh NAME [STOP_TIME]: a stop the way RouterOS evidently does it. Reads
# SigCgt of PID 1; if SIGTERM is caught, sends SIGTERM and waits up to STOP_TIME seconds (then
# SIGKILL); if not: "signal 15 (Terminated) not caught, kill immediately" and SIGKILL.
name=$1
stop_time=${2:-10}
pid1=$(cat /sim/run/$name.pid1)
cgt=$(sed -n 's/^SigCgt:\t//p' /proc/$pid1/status)
t0=$(cut -d' ' -f1 /proc/uptime)
if [ $(( (0x$cgt >> 14) & 1 )) = 1 ]; then
    echo "*** stop: SigCgt $cgt catches SIGTERM: SIGTERM, then up to $stop_time s"
    kill -s TERM "$pid1"
    i=0
    while [ -e /proc/$pid1 ] && ! grep -q '^State:.*Z' /proc/$pid1/status 2>/dev/null; do
        i=$((i + 1))
        if [ $i -gt $((stop_time * 20)) ]; then
            echo "*** still running after stop-time: SIGKILL"
            kill -s KILL "$pid1"
            break
        fi
        sleep 0.05
    done
else
    echo "*** signal 15 (Terminated) not caught, kill immediately (SigCgt $cgt)"
    kill -s KILL "$pid1"
fi
while [ ! -s /sim/run/$name.exit ]; do sleep 0.05; done
t1=$(cut -d' ' -f1 /proc/uptime)
echo "*** $(cat /sim/run/$name.exit) after $(echo "$t0 $t1" | awk '{printf "%.2f", $2-$1}') s"
