# Existing registered task handoff — proposed, not executed

This is an operational proposal for the existing `\CRYPTO sync` task, not a new watcher,
launcher, service or production command. Coordinate with P6 before action. PR253 source
`7e5d138cf85ceb2fec0e99d70293175d2edba721` is qualified B2116/A259 and review CLOSED0;
its script SHA256 is `ebe28fd74005fe04bc40e2f6398eced19b772d258ff97d6e119d94700a1d7a40`.
Qualification is separate from canonical adoption and this live handoff. Recheck actual
acceptance and the canonical bytes before action; the earlier PR251 script is `97e0ab17...`.

Observed read-only: task enabled/running, exactly one action with the expected Python314
pythonw/canonical-script/watch/repo arguments; sole running EnginePID126688 matches the process
started 2026-11-26 07:02:08Z. The Startup entry is absent. These facts must be re-read immediately
before any handoff; do not infer a replacement PID or task identity from this old observation.

Historical protocol review: the last file version before that startup is commit
`92b4884f48033031e0b94b19ecdca274739edfbb`, blob
`8bc8885e73b9cf05280661a88bb42708b56f7752`. The lock and WatchLog functions are
AST-identical through f976/7ac6/current source; the old sequential round body matches
the later `_watch_rounds`. LOCK_WAIT_S/LOCK_POLL_S/WATCH_INTERVAL_S remain60/1/120.
This ordinary source history, task identity and observed protocol need no process-memory,
debugger, remote-exec or anti-self-tamper machinery. The old instance predates the newer
single-watcher guard: its actual exit remains mandatory before starting another instance.

1. Preserve the current watch.log and its rotated logs. Do not truncate, rotate manually or remove
   any terminal errors, WIP refs, conflicts or deletion refusals. Keep canonical qualified source
   unchanged through the handoff.
2. Establish a genuinely fresh completed-error observation before admission. Start monotonic T0
   before recording the old log's identity and EOF, then observe the NEXT complete caught-error
   line after that EOF. Merely reading an already-present line after starting T0 is insufficient.
   Accept only the proved single-line exception path, such as the observed LockBusyError or
   outer SyncError/ls-tree timeout; a successful multi-line report or partial/rotated/ambiguous
   log supplies no such proof. Preserve the selected bytes and observation times. If the
   T0 window has already expired, start a fresh observation instead of acting on stale evidence.
3. In the same bounded maintenance operation, acquire the existing standard global sync lock
   NONBLOCKING through its official helper (`wait_s=0`, `break_lock=False`). A foreign live holder
   is a refusal, never a
   stop target. The current helper has built-in stale handling; no stale-lock manipulation or
   lock-policy change is proposed here. If an unreadable/stale/ambiguous owner needs intervention,
   stop and report instead of granting a lock override. Hold only the maintenance-owned lock and
   release it via the helper in `finally`; do not print its token.
4. The fresh complete single-error line proves that round's logging finished. While maintenance
   owns the standard lock, the old watcher cannot run_sync/deploy; its unchanged next lock wait
   gives a60-second lower bound before another lock-failure log. A tasklist child ALONE is not
   sufficient: it could be the final poll before another log. Revalidate the same sole task and
   old PID/creation identity, and require BOTH End and verified old-identity exit strictly before
   the absolute monotonic `T0+60` deadline. Do not increase a timer or infer remaining time from
   an old observation. If these facts are unavailable, leave the handoff HELD and do not issue End.
   Use only the existing named task lifecycle:

   ```powershell
   schtasks /End /TN "CRYPTO sync"
   ```

   Check its actual exit result. Verify both that task's old instance ended and that the same old
   PID/creation identity is gone. No kill of a global-lock holder, no arbitrary Stop-Process, no
   task deletion/reinstall and no Startup edit. If identity or exit is uncertain, do not Run.
5. Only after timely verified old exit and accepted canonical-source match, invoke that SAME
   registered task once:

   ```powershell
   schtasks /Run /TN "CRYPTO sync"
   ```

   Verify the command result and exactly one new instance of the expected action. The current
   source takes its one-watcher guard; its round cannot take the global lock while maintenance
   still owns it. Then leave the lock context in `finally`. Do not launch pythonw directly or run
   install-task/uninstall-task as a substitute.
6. Preserve and report the new process/task identity and its first actual terminal watch report.
   A start refusal or a red round remains visible. No retry, force push, deletion approval, timer
   increase or claim of solved state ls-tree latency follows from this handoff.

CURRENT STATUS: no maintenance lock or qualifying fresh post-T0 line was obtained; no End/Run
or lifecycle action was executed. Historical protocol and conditional plan review are complete;
actual current admission, logging window, timely old exit and new instance remain unproved.
A real handoff is therefore HELD. Later successful ordinary synchronization does not establish
this handoff or solve the separate unmeasured ls-tree cost.
