#!/bin/bash
# Retry wrapper: the shared .git/config is rewritten by many agents' `git push -u`, so a read can fail transiently
# ("unknown error occurred while reading the configuration files"). Try up to 3 times, 20 s apart; print every failure.
T="C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/lanes-20261112"
for attempt in 1 2 3; do
  out=$(bash "$T/push_record_once.sh" 2>&1); rc=$?
  if [ $rc -eq 0 ]; then printf '%s\n' "$out" | tail -1; exit 0; fi
  echo "attempt $attempt failed rc=$rc: $(printf '%s' "$out" | tail -1)"
  sleep 20
done
exit 1
