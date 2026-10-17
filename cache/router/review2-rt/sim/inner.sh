#!/bin/sh
# review2-rt: PID 1 of the new namespaces, outside uid 32768. Waits for the uid map, then execs
# inner2.sh: with the map in place uid 32768 is root inside, so that exec keeps every capability.
i=0
until grep -q 32768 /proc/self/uid_map 2>/dev/null; do
    i=$((i + 1)); [ $i -lt 400 ] || { echo "sim: no uid map"; exit 111; }
    sleep 0.05
done
exec /bin/sh /sim/bin/inner2.sh
