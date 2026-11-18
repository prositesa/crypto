#!/bin/bash
# Baseline of current main (5529d74f9b): complete router leg A on trader-test2 and complete leg B on trader-test3, in
# parallel, each from its own frozen worktree with a receipt. Measurement of main's native health before the train.
export MSYS_NO_PATHCONV=1
cd C:/Users/NSDAA/CRYPTO || exit 1
OUT=.cache/claude-85437152/main-base-20261117; mkdir -p $OUT; PY=C:/Python314/python.exe
( echo "A start $(date -u +%H:%M:%S)"; $PY -I _wf/claude-85437152/run_with_receipt.py C:/Users/NSDAA/CRYPTO/.claude/worktrees/run-main-base-a MAIN-BASE-5529-A-test2 router-pytest --leg A --target test2 --label MAIN-BASE-5529-A-test2; echo "A end $(date -u +%H:%M:%S) exit=$?" ) > $OUT/router-A.txt 2>&1 &
sleep 10
( echo "B start $(date -u +%H:%M:%S)"; $PY -I _wf/claude-85437152/run_with_receipt.py C:/Users/NSDAA/CRYPTO/.claude/worktrees/run-main-base-b MAIN-BASE-5529-B-test3 router-pytest --leg B --target test3 --label MAIN-BASE-5529-B-test3; echo "B end $(date -u +%H:%M:%S) exit=$?" ) > $OUT/router-B.txt 2>&1 &
wait
for leg in A B; do w=run-main-base-$(echo $leg | tr AB ab); t=$([ $leg = A ] && echo test2 || echo test3); cp -r .claude/worktrees/$w/.cache/linux-gate/MAIN-BASE-5529-$leg-$t $OUT/ 2>/dev/null; done
grep -hE "start|end|^GREEN|^RED|^INFRA|^RECEIPT" $OUT/router-A.txt $OUT/router-B.txt > $OUT/summary.txt
