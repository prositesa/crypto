#!/bin/sh
# usage: gate_when_free.sh <worktree> <label> ; waits until at most ${3:-3} gate slots are busy, then runs the full gate
cd "$1" || exit 2
i=0
while :; do
  busy=$(docker ps --format "{{.Names}}" 2>/dev/null | grep -c "^trader-linux-slot-")
  [ "$busy" -le "${3:-3}" ] && break
  i=$((i+1)); [ $i -gt 480 ] && { echo "waited 8h for capacity"; exit 3; }
  sleep 60
done
echo "start gate $2 after $i min wait (busy=$busy)"
C:/Python314/python.exe -I scripts/linux_gate.py gate --label "$2" > "$TEMP/c85/gate-$2.log" 2>&1
rc=$?
echo "gate exit=$rc"
grep -E "^(GREEN|RED)|^  - " "$TEMP/c85/gate-$2.log" | tail -6 | cut -c1-300
exit $rc
