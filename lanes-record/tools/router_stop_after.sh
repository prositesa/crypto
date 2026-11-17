#!/bin/bash
# User 2026-11-17: return trader-test .3 to Codex after the p17 router leg ends; do not start p8.
cd C:/Users/NSDAA/CRYPTO || exit 1
T=_wf/claude-85437152/lanes-20261112
OUT=.cache/claude-85437152/lanes-20261112
LOG=$OUT/router-queue.log
until grep -q "ROUTER LEG ROUTER-lane-p17-B" $LOG; do sleep 5; done
for pid in $(ps -ef | awk '/router_queue\.sh p7/ && !/awk/ {print $2}'); do kill $pid 2>/dev/null && echo "$(date -u +%H:%M) queue bash $pid stopped after p17 (user: return .3 after phase 17)" >> $LOG; done
sleep 20
if grep -q "start p8" $LOG; then echo "$(date -u +%H:%M) WARNING: p8 had started before the stop" >> $LOG; fi
sleep 400
line=$(grep "ROUTER LEG ROUTER-lane-p17-B" $LOG | tail -1 | sed -E 's/^[0-9:]+ //')
USER_SAID_RETURN=1 LANE_LINE="ROUTER RETURNED: the user said to return trader-test .3 to you after phase 17 («1»); Claude's router queue is stopped, p8, p9 and p20 were NOT started. The last leg: $line. ROUTER_LEGS.md lists all eight legs with run-directory removal and lock state" bash "$TEMP/c85/ho_push.sh" $T/ho_lane_line.py "docs(handoff): Claude returns trader-test .3 to Root after phase 17 (user decision)" >> $LOG 2>&1
timeout 600 bash $T/push_record_once.sh >> $LOG 2>&1
echo "$(date -u +%H:%M) router returned to Root" >> $LOG
