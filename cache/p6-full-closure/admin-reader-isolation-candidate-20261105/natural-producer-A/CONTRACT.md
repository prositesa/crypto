# Store cancellable read snapshots

Claim: Root main b05f82262, goal A in the existing natural producer claims packet.

`ReaderConnection.snapshot(check)` owns one deferred read transaction. The first
actual SELECT establishes its SQLite WAL snapshot. Commits on the existing writer
remain independent; subsequent queries see that same snapshot until rollback.
The existing Store opener, read-only authorizer and query-only rules remain mandatory.

`check()` is a synchronous non-reentrant cancellation/deadline check supplied by a
trusted local caller. It returns None or raises an Exception; it must not manipulate
this connection. It is called before entry, before/after queries and by SQLite's
progress callback. An Exception raised by a progress check is re-raised unchanged
by query after SQLite stops. It never approves data or changes integrity policy.
Progress cadence is cooperative work, not a time budget or hard wall guarantee.

Nested snapshots and an already active transaction are refused. Setup, body, SQL,
callback and teardown errors must clear the installed cancellation state and attempt
rollback; rollback itself bypasses the expired check. A closed handle stays closed.
If removing the progress handler fails, the handle closes instead of remaining
reusable with a live callback; a new Store reader is needed. Other cleanup actions
are attempted and cancellation state resets even on this teardown failure.
If the fixed rollback is refused or fails, the handle is also closed and unusable.
The original rollback exception propagates; a close failure is retained as its
cause. Retirement is fail-closed invalidation, not a bounded native-close promise.
Normal query behavior outside this context stays unchanged. No checkpoint, writer,
deadline default, ledger cap, account truth or permission is introduced.

The new Store tests are additional API tests. The complete 532-line proposal and
whole consumer test module stay preserved in place. This producer is not acceptance
of admin isolation, kernel I/O interruption, huge Python JSON work or service shutdown.
