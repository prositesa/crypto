# E17 producer APIs: exact signatures for UID/Root agreement (DESIGN ONLY, no source written)

Owner: Claude 85437152 (Store runtime, virtual_account, admin_composition leases).
Consumers: Root/UID 01a187fc (E17 service composition; they do not edit these files).
Date: 2026-11-07. Status: PROPOSED, awaiting UID/Root ANSWER in HANDOFF. Nothing implemented, no native run.
Canonical location: `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/e17-producers-20261107/SIGNATURES.md`
(this copy was written in the session worktree's ignored `.cache` because the harness refused a write into the
base checkout; copy it there unchanged).

Base read: `origin/claude/train-20261107b` = `9b2e9134d` (train 6c carrier). Planned branch:
`claude/p5-e17-producers` from that base. Base blobs read:

| file | blob | note |
|---|---|---|
| src/trader/store/runtime.py | 925567784a6c | sha256 f1723706... = pin in PAPER_EXISTING_OWNERS |
| src/trader/store/connection.py | c651a0eac8fd | |
| src/trader/store/writer_thread.py | 42b82f76e810 | NOT in the task's edit list (see F3) |
| src/trader/sys/service/admin_composition.py | e0a6eeed5943 | sha256 440880df... (UID pinned fc173832... at its own head) |
| src/trader/admin/ctl/virtual_account.py | 04ca57142323 | sha256 d05cd1b9... = pin |

Requests consumed: `CLAUDE_STARTUP_STORE_API_REQUEST.json` (1), `CLAUDE_CONFIG_GENERATION_API_REQUEST.json`
incl. its `effective_scope_correction` (2), `PAPER_EXISTING_OWNERS_AND_CONSTRUCTOR_SCOPE.json`,
`PAPER_NATIVE_PROFILE_AND_SERVICE_LIFETIME_CONTRACT.json`, `PAPER_COMPLETE_CONSUMED_INPUT_CONTRACT_PREFLIGHT*.json`
(3, 4), HANDOFF line "ROOT to Claude85437152 required producer handback" (5). Consumer code read for fit:
`codex/p5-live-runtime-inputs` 6f43d1e13 (`store/repos/configuration.py`, `sys/service/admin_composition.py`
with `_AdminLifetime`, `app.py`), PR142 `ca60bda4c`, PR140 `def99b3c1`, PR134 `dbba81ffb`.

---------------------------------------------------------------------------------------------------

## 0a. Root/UID decisions of 2026-11-07 11:19 (binding; they override the sections below where they differ)

- F1 CONFIRMED: edit only the disjoint leased hunks (plus import-block unions). Do NOT edit UID/Root
  `AdminServerFactory.__init__` / `__call__` / `_AdminLifetime`; send those changes as deltas against the CURRENT UID
  aggregate 90e048aa999e61818fc2269681e9accf257ea5b2, preserving settings/bootstrap/Safety/native15.
- F2 ACK: a separate short `_lifetime` lock, never held across a Writer, I/O or clock wait; the original `_lock` is
  never taken inside the callback.
- F3 LEASE GRANTED for `src/trader/store/writer_thread.py`, ONLY `observe_configuration` with its fixed coalesced job
  and private fields, matching the finance-gated audit-metadata custody and retained physical retirement. No public
  call/SQL/timeout permission change; NO runtime-side weaker fallback.
- F4 CONFIRMED: invalidation is observational only; no ingress, publisher, new schema or write grant; the successor
  is the consumer's full original-row recapture.
- F5 ACK: connection-owned per-execution epoch; cached-repeat, rollback and external-DDL controls are required;
  authorizer decisions unchanged.
- F6 ACK: typed ONE-SHOT late `bind_controls` on the same actual SafetyAuthority, complete snapshot replacement,
  same-lifetime validation; no mutation of served AdminPorts, no duplicate bind, no late stale publication. Root
  RELEASES `src/trader/sys/control/actions.py` to Claude for ONE read-only `ControlDesk.authority` property plus its
  focused owner/property tests: use it instead of the private `_authority`. The ResumeDriver/Recon/limits/run-id
  adapters stay Root/UID E17 work, unavailable until genuine; no fabricated port or default.
- F6 precision (Root 12:02): `ControlRuntime.authority` may block. The ControlDesk is created on the retained owned worker, or the bind consumes the SAME `_SafetySnapshot.authority` the worker already captured through the existing owned route; `safety.control.authority` is never fetched on the Core loop. The new read-only `ControlDesk.authority` check is metadata-only (identity), and the bind is a whole-snapshot same-lifetime bind.
- Orders precision (Root 11:48/12:02): the native Orders constructor runs off the loop BEFORE the paired loan; the loan callback only validates the captured Writer identity and never uses a legacy Store getter, `intents` or `core_writer` inside the loan (that lock can invert with close).
- F8 REQUIRED SIGNATURE CHANGE (agreed by UID from the real NativeConfigurationRepository):

  ```python
  def startup_call[T](self, operation: Callable[[WriterThread, WriterConnection], T]) -> T:
  ```

  `operation(owner, writer)` runs in the SAME revalidated original callback, so the consumer can construct its
  repository and call its PUBLIC `capture()` inline through the exact original `WriterThread.call`, with no finite
  `core_writer` probe and no private `_capture` / `_core`. The consumer captures generation_before, the original
  `repository.capture()`, generation_after in ONE callback, and binds only when the generations are equal and
  `capture.data_version` / `schema_version` equal the corresponding generation fields. No raw connection escapes; the
  real repository/capture may retain the actual Writer owner under the original custody. Required controls for the
  paired loan: blocked writer, same owner, no finite probe, cancel/close/retirement.
- F9: preserve the actual settings/bootstrap; hand the exact factory delta to UID/Root.
- Paper hook (3) ACK: one SAME original repository/public owner, no second Writer, constructor consumed once, actual
  Clock/home/FULL, no Store-lock wait; the real policy/source must precede it.
- Pass-through (4) ACK: original None / PAPER-only; UID's source2 collector union owns the current collector hook.
- Status: ABI disposition and explicit leases only, not source, native, full-factory or merge acceptance.

## 0. Rules shared by all five

**0.1 Nothing here is authority.** No API below mints or restores an approval, LIVE consent, entry permission,
key, clock estimate, timeout default, config value, actor, Ready flag or phase lock. Every refusal is restrictive
(unavailable / not committed). `journal_timeout_ms` (core_writer 500 ms), `EFFECT_BUDGET_NS`, all authorizer
decisions and SQL permissions are unchanged.

**0.2 Lock model of `ExecutionStoreRuntime` (needed for 1, 2, 3).**
- `_lock: RLock` keeps its exact current role. Existing `core_writer`, `grade`, `core_schema_fact`,
  `paper_schema_fact`, `open_writer`, `open_paper`, `close` keep waiting on a Writer while holding it, unchanged.
- NEW `_lifetime: RLock` (reuses the existing `RLock` import). It guards ONLY the fields `_closed`, `_core`,
  `_paper`, `_store`, `_generation` (new opaque per-core-lifetime token, item 2) and `_paper_repository_claimed`
  (item 3). It is never held across a Writer wait, I/O, PRAGMA or caller operation. Every write of those fields in
  `open_writer`, `open_paper`, `close` is additionally done under `_lifetime` (lock order always `_lock` ->
  `_lifetime`; nothing takes `_lifetime` -> `_lock`). The new APIs take only `_lifetime`, never `_lock`.
- Why not "the original Store lock" inside the Writer callback: see F2 (it deadlocks with existing `close()`,
  `grade()`, `core_schema_fact()`, `paper_schema_fact()`).

**0.3 Calling context guard** (items 1, 2 observe, 3): private helper
`_require_off_loop(code: str) -> None` raises `WriterClosedError(code)` when `asyncio.get_running_loop()`
succeeds on the calling thread. Precedent for a misuse code in the `WriterClosedError` family:
`WriterThread.call` -> `BOUNDED_WRITER_CANNOT_WAIT_ON_ITSELF`. `WriterClosedError` keeps its meaning
"owner unavailable; no operation reported committed".

**0.4 New error codes (exact strings)**

| code | type | raised by |
|---|---|---|
| `STORE_STARTUP_OPERATION_REQUIRED` | TypeError | 1 |
| `STORE_STARTUP_CALL_ON_EVENT_LOOP_REFUSED` | WriterClosedError | 1, 3 |
| `STORE_STARTUP_OWNER_REVOKED` | WriterClosedError | 1 (inside Writer callback, before the operation) |
| `CONFIGURATION_GENERATION_OWNER_REQUIRED` | WriterClosedError | 2 |
| `CONFIGURATION_BASELINE_REQUIRED` | TypeError | 2 |
| `CONFIGURATION_BASELINE_FOREIGN` | ValueError | 2 |
| `STORE_METADATA_WAIT_ON_EVENT_LOOP_REFUSED` | WriterClosedError | 2 |
| `PAPER_STORE_NOT_OPEN` | WriterClosedError | 3 |
| `PAPER_REPOSITORY_ALREADY_CONSTRUCTED` | ValueError | 3 |
| `PAPER_STARTUP_OWNER_REVOKED` | WriterClosedError | 3 (inside paper Writer callback) |
| `a native PAPER source composes only the PAPER book` | TypeError | 4 |
| `ADMIN_CONTROL_DESK_EXACT_REQUIRED`, `ADMIN_CONTROL_RESUMER_PORT_REQUIRED`, `ADMIN_CONTROL_LIMITS_PORT_REQUIRED`, `ADMIN_CONTROL_RECON_PORT_REQUIRED`, `ADMIN_CONTROL_RUN_ID_CALLABLE_REQUIRED` | AdminApiError (ValueError) | 5 AdminControls |
| `ADMIN_DESK_AUTHORITY_MISMATCH` | AdminApiError | 5 compose_admin |
| `ADMIN_CONTROLS_ALREADY_BOUND`, `ADMIN_CONTROLS_AFTER_COMPOSITION_REFUSED` | AdminApiError | 5 bind_controls |

Existing codes reused unchanged: `EXECUTION_STORE_NOT_OPEN` (`_core_owner`), `WRITER_CLOSED` (`WriterThread.call`),
`MigrationError` codes from `require_full`, `RepositoryError` codes of `PaperRepository`/`PaperFinancialRepository`.

---------------------------------------------------------------------------------------------------

## 1. Startup-only core Writer loan

Module `trader.store.runtime`, class `ExecutionStoreRuntime`:

```python
def startup_call[T](self, operation: Callable[[WriterConnection], T]) -> T:
    """Run one startup operation on the SAME opened native core Writer, unbounded, lock-free.

    Only for the retained startup worker thread, never an asyncio loop thread. Grants nothing.
    """
```

Algorithm (request steps 1-4):
1. `callable(operation)` else `TypeError("STORE_STARTUP_OPERATION_REQUIRED")`;
   `_require_off_loop("STORE_STARTUP_CALL_ON_EVENT_LOOP_REFUSED")`.
2. Under `_lifetime` only: `owner = self._core_owner()` (raises `EXECUTION_STORE_NOT_OPEN`), capture
   `clock = self.clock`, `store = self._store`. Release `_lifetime`. No lock is held from here on.
3. `return owner.call(loaned)` with NO `wait_timeout_ms` (the original `WriterThread.call`; its `_work` runs the
   original `require_full` FULL/pragma/lock/file custody checks before `loaned`).
4. `loaned(writer)` on the Writer thread: under `_lifetime` re-check
   `not self._closed and self._core is owner and self._store is store and store is not None and not store.closed
   and self.clock is clock and owner.clock is clock and owner.audit_connection_is_owned(writer)` (public custody
   method: same connection, current thread is the owner thread, owner not closed). Release `_lifetime`. On
   failure raise `WriterClosedError("STORE_STARTUP_OWNER_REVOKED")` and do NOT call `operation`. Else
   `return operation(writer)`; the exact object is returned through `Future.result()` to the same caller.

Threading/lifetime:
- Blocks only the calling worker until the Writer runs the job. One call = one submission = at most one
  `operation` invocation; nothing retries, re-submits or cancels. The consumer's observation timeout (RetainedJob
  `report_wait` PENDING) never reruns it.
- While it waits, `_lock` and `_lifetime` are free: all non-Writer accessors keep working; `core_writer` keeps
  its original 500 ms finite probe under `_lock` and times out as today while the Writer is busy.
- `close()` while the job is queued: `close` sets `_closed` (under `_lifetime`) before it waits on the Writer
  FIFO; the queued callback then refuses with `STORE_STARTUP_OWNER_REVOKED` and close proceeds (no deadlock).
  `close()` while the operation runs: `WriterThread.close` waits FIFO, so the Store is disposed only after the
  operation's physical retirement.
- Called on the Writer thread itself (an operation calling `startup_call`): original `WriterThread.call` inline
  semantics; not a supported use, not specially handled.

Controls:
| request control | how |
|---|---|
| Real Writer blocked: caller PENDING, constructor once, worker owns Store/provider | worker blocks, no runtime lock held, operation count stays 0 until release (consumer RetainedJob gives PENDING) |
| Release: same result once, original native custody validated | `owner.call` -> `_work` -> `require_full` + `audit_connection_is_owned`; identity of returned object asserted |
| Cancel/close observer drains native callback before Store disposal | FIFO executor + `_closed` set first; queued -> refuse; running -> close waits |
| Closed/replaced Store owner or Clock before callback: refuse, no publication | step 4 under `_lifetime`, operation not invoked |
| Ordinary core_writer keeps finite timeout; no `_core_owner` bypass | `core_writer` untouched; new path uses only public `call`/`audit_connection_is_owned` |

Deliberately NOT: no WriterThread or raw connection handed out beyond the callback; no `wait_timeout_ms`, no new
timeout default; no change to `core_writer`, `journal`, `intents`, `grade`, getters; no Store lock while waiting;
no retry/cancel; no approval/LIVE/entry/clock meaning; no extension of product 500 ms budgets (product callers
still time out while a startup job occupies the Writer, which is restrictive and intended); no publication
decision for a late/revoked consumer (that refusal and its resource reap stay in the consumer's retained job).

Tests (new `tests/unit/store/test_runtime_startup_loan.py`, real core.db in tmp, `FUNCTIONAL_JOURNAL_WAIT_MS`
runtime, Events only, no sleep(0) spins, raw-string `match=`):
1. `test_startup_call_waits_lock_free_and_runs_the_operation_once`: block the Writer with a real job on an Event;
   `startup_call` on a worker thread is not done; meanwhile `runtime.amendments`/`runtime.outbox` return on the
   main thread (lock free) and `runtime.core_writer` raises `TimeoutError` (original bound, deterministic block);
   release; result `is` the operation's object; count == 1; operation ran on the Writer thread with
   `owner.audit_connection_is_owned(writer)` true.
2. `test_queued_startup_call_refuses_a_replaced_clock`: block, queue, `runtime.clock = ManualClock(...)`, release ->
   `WriterClosedError(r"STORE_STARTUP_OWNER_REVOKED")`, count 0.
3. `test_close_with_a_queued_startup_call_does_not_deadlock`: block, queue, `close()` on a thread, release ->
   close joins within FUNCTIONAL bound, caller gets `STORE_STARTUP_OWNER_REVOKED`, count 0. (Fails with deadlock if
   the callback took `_lock`: F2 regression.)
4. `test_close_waits_for_the_running_startup_operation`: operation blocks on an Event; `close()` thread does not
   finish before release; after release result returned once, close finishes, Store closed after.
5. `test_startup_call_refuses_the_event_loop_thread` (inside `asyncio.run`) -> loop code, count 0.
6. `test_startup_call_before_open_and_after_close` -> `EXECUTION_STORE_NOT_OPEN`.
7. `test_operation_exception_propagates_unchanged_and_leaves_no_lock_held` (same exception object; next
   `startup_call` works).
8. Existing `tests/unit/store/test_execution_runtime.py`, `test_single_writer.py`, `tests/hardening` unchanged GREEN.

---------------------------------------------------------------------------------------------------

## 2. Store-owned configuration generation (READ-ONLY, E17 scope correction)

Effective scope (correction `GENERAL_INGRESS_PROPOSAL_UNQUALIFIED_OUT_OF_SCOPE_ONLY`): a native current generation
and its O(1) fresh observation only. No config ingress, publisher, schema, model, verb, write grant or
authorizer change. With no publisher in E17, invalidation is OBSERVATIONAL (F4): any accepted config DML or DDL on
the Writer connection, or any external commit, makes an older baseline unequal for good; the consumer re-captures
the successor with its own full original-row proof.

### 2a. connection.py (allowed "only for (2) if strictly needed": it is, see F5)

`trader.store.connection.WriterConnection` gains:

```python
@property
def config_write_epoch(self) -> int:
    """Executions on THIS connection of a statement that writes the ``config`` table. Never decreases
    (rollback included). Diagnostic continuity, never permission."""

def configuration_mark(self) -> tuple[int, int, int, int]:
    """(PRAGMA data_version, PRAGMA schema_version, audit_schema_epoch, config_write_epoch) of THIS
    connection, read now on its owning thread. DATA only: no rows, values or approval.

    Raises StoreError(StoreRefusal.PRAGMA_MISMATCH) if a PRAGMA answers no single native int."""
```

Per-execution observer (the request's critical native detail):
- `_observe_authorization` (existing wrapper, decision unchanged): when the decision is `SQLITE_OK` and
  `action in {SQLITE_INSERT, SQLITE_UPDATE, SQLITE_DELETE}` and `arg1.casefold() == "config"` (any dbname,
  trigger programs included because SQLite authorizes trigger bodies while preparing the outer statement), set
  `self._config_prepared = True`.
- `query`, `execute`, `executemany` run inside a private `_config_execution(sql)` context:
  `cached = sql in self._config_statements` before the call; afterwards (also on exception)
  `if self._config_prepared: self._config_statements.add(sql)` and
  `if cached or prepared: self._config_epoch += 1`; flag reset. Python's sqlite3 statement cache is keyed by the
  exact SQL text, so a cached re-execution (no authorizer callback) is caught by the text set, and every
  (re)preparation re-classifies. A stale flag left by any other path is counted conservatively at the next call.
- `transaction()`, `checkpoint()` unchanged (BEGIN/COMMIT/ROLLBACK/checkpoint never write `config`).

### 2b. writer_thread.py (LEASE EXTENSION REQUESTED, F3)

`trader.store.writer_thread.WriterThread` gains, mirroring `observe_audit_prefix` exactly:

```python
def observe_configuration(self, deadline_ns: int) -> tuple[int, int, int, int] | None:
    """One fixed coalesced metadata job: the Writer connection's configuration_mark, or None.

    None when: called on the Writer thread; closed; any write job queued or running (_write_jobs);
    scheduling unknown; deadline not int / already passed (Writer clock monotonic_ns); the coalesced job
    already STARTED before this caller (it cannot attest freshness for a newer caller); the job found no owned
    connection, an open transaction, a require_full/StoreError/sqlite3.Error; or the deadline expired (the job
    is retained, never cancelled). At most one configuration job is queued or running per Writer."""
```
New private fields `_config_future`, `_config_started` under the existing `_audit_metadata_lock`; job body
`_observe_configuration(started)`: `require_full(writer)` then `writer.configuration_mark()`. Submitted with
`_executor.submit` (not `_submit_work`), exactly like the audit metadata job, so it never counts as a write job.

### 2c. runtime.py

```python
@dataclass(frozen=True, slots=True)
class ConfigurationGeneration:
    """One same-connection native observation of the opened core.db Writer; DATA, never configuration,
    approval or a Ready flag. Equal generations => no config DML/DDL on this connection and no external commit
    between them."""
    lifetime: object      # opaque token of ONE opened core Writer lifetime, compared by identity
    data_version: int
    schema_version: int
    schema_epoch: int
    config_epoch: int

class ExecutionStoreRuntime:
    def configuration_generation(self, writer: WriterConnection) -> ConfigurationGeneration:
        """Writer-thread only: call inside startup_call (or another job of the CURRENT core owner) so the
        generation and the caller's full row capture share one Writer job/snapshot."""

    def observe_configuration(
        self, baseline: ConfigurationGeneration, *, deadline_ns: int
    ) -> ConfigurationGeneration | None:
        """Fresh O(1) observation of the same Writer; None = unavailable now (busy/closed/expired).
        The consumer may use its baseline only while the result == baseline."""
```

`configuration_generation(writer)`: under `_lifetime` require `not _closed`, `_core is not None`, `_generation`
set, `_core.clock is self.clock`, `_core.audit_connection_is_owned(writer)`; else
`WriterClosedError("CONFIGURATION_GENERATION_OWNER_REQUIRED")`. Then (lock released)
`ConfigurationGeneration(token, *writer.configuration_mark())`. Allowed inside an open transaction (UID's capture
reads rows inside `writer.transaction()`).

`observe_configuration(baseline, deadline_ns=...)`: `type(baseline) is ConfigurationGeneration` else
`TypeError("CONFIGURATION_BASELINE_REQUIRED")`; `_require_off_loop("STORE_METADATA_WAIT_ON_EVENT_LOOP_REFUSED")`;
under `_lifetime`: closed/unopened -> `None`; `baseline.lifetime is not self._generation` ->
`ValueError("CONFIGURATION_BASELINE_FOREIGN")`; capture owner/token/clock; `owner.clock is not clock` -> `None`.
Lock released; `mark = owner.observe_configuration(deadline_ns)`; `None` -> `None`; re-check under `_lifetime`
(same owner, token, clock, not closed) else `None`; return `ConfigurationGeneration(token, *mark)`.
`_generation = object()` is set with `_core` in `open_writer`, cleared in `close`.

Consumer use (UID, unchanged ownership of `NativeConfigurationRepository`):
`rows, baseline = runtime.startup_call(lambda w: (capture_rows(w), runtime.configuration_generation(w)))`;
before each use: `runtime.observe_configuration(baseline, deadline_ns=<consumer's registered budget>) == baseline`;
`None` or unequal -> LIVE configuration unavailable until a fresh full capture.

Controls:
| request control | how |
|---|---|
| same prepared config INSERT executed twice invalidates the first baseline on both executions | SQL-text set + per-call epoch bump; test proves the 2nd run had zero authorizer callbacks |
| rollback cannot publish uncommitted rows or retire debt | epoch bumped before return, never decremented; Store publishes nothing |
| external config/schema mutation or drop/restore detected even with mtime/size restored | writer's own `PRAGMA data_version` + `schema_version`; no file-stat heuristic |
| unrelated native financial commit does not invalidate | own-connection commits leave data_version unchanged; epoch counts only `config` writes |
| held financial Writer: unavailable promptly, no scan, no starvation, no queue growth | `_write_jobs` gate returns None before submitting; <=1 config job; O(1) PRAGMAs |
| foreign Writer/Store/Clock/baseline rejected | lifetime token identity, owner/clock identity, `audit_connection_is_owned` |
| close/cancel retains the native metadata job until physical retirement | job never cancelled; `close` shuts the executor with `cancel_futures=False` |
| no Store lock while waiting; no cross-connection counter compare | only `_lifetime` (never across waits); Writer connection only, no reader |
| authorizer decisions/SQL permissions unchanged, no new config write grant | observer reads decisions, never changes them |

Deliberately NOT: no config rows/values/actors/approval in any result; no config writer, publisher, successor
publication, ingress, schema/model/verb, deny rule or grant; no Ready flag; no reader-connection data_version; no
config/audit scan; no metadata queue beyond one job; no wait behind finance; no un-invalidation on rollback; no
timeout default (caller supplies `deadline_ns`).

Tests (new `tests/unit/store/test_configuration_generation.py`; real core.db; config rows inserted only by the
test through the native Writer with a real `audit_log` row for the FK):
1. `test_same_cached_config_insert_invalidates_on_every_execution` (count authorizer calls by monkeypatching
   `WriterAuthorizer.__call__` with a counting wrapper: 2nd execution 0 callbacks, generation still changes; also
   `executemany` and `INSERT ... RETURNING` through `query`).
2. `test_rolled_back_config_insert_keeps_the_baseline_invalid` (rows unchanged, generation != baseline, later
   recapture stable).
3. `test_external_commit_and_schema_drop_restore_are_detected` (raw test-only sqlite3 connection commits to
   `config`, and drops/recreates `config_no_update` trigger; `os.utime` restores mtime) -> unequal.
4. `test_native_financial_commit_keeps_the_generation` (generic `fill`/`position` write through the Writer).
5. `test_held_writer_answers_unavailable_without_queueing` (blocked Writer; N observations -> None; monkeypatched
   job counter 0; after release one observation == baseline).
6. `test_foreign_or_revoked_baseline` (other runtime -> `CONFIGURATION_BASELINE_FOREIGN`; replaced clock -> None;
   closed -> None; `configuration_generation` off the Writer thread -> `CONFIGURATION_GENERATION_OWNER_REQUIRED`).
7. `test_close_retains_a_running_configuration_job` (job blocked via monkeypatched `configuration_mark`; close waits;
   observer None).
8. `test_in_process_ddl_changes_the_generation` (`CREATE INDEX` via Writer -> schema_epoch/schema_version change).
9. `test_observe_refuses_the_event_loop_thread`.
Plus `tests/unit/store/test_connection*.py`, `test_single_writer.py`, `test_reader_thread.py`, audit-prefix tests
unchanged GREEN (shared `_audit_metadata_lock`).

---------------------------------------------------------------------------------------------------

## 3. Public same-owned paper.db repository startup hook

Module `trader.store.runtime`, class `ExecutionStoreRuntime`:

```python
def open_paper_repository(
    self,
    *,
    financial_policy: PaperFinancialPolicy | None = None,
    financial_source: PaperFinancialSource | None = None,
) -> PaperRepository:
    """Construct, exactly once per runtime lifetime, the original PaperRepository on the SAME paper.db
    Writer opened by open_paper. Startup worker only; unbounded inner wait; no Store lock while waiting."""
```

Algorithm:
1. `_require_off_loop("STORE_STARTUP_CALL_ON_EVENT_LOOP_REFUSED")`.
2. Under `_lifetime`: `core = self._core_owner()` (`EXECUTION_STORE_NOT_OPEN`); `owner = self._paper` else
   `WriterClosedError("PAPER_STORE_NOT_OPEN")`; `self._paper_repository_claimed` true ->
   `ValueError("PAPER_REPOSITORY_ALREADY_CONSTRUCTED")`; set it true (consumed for good, whatever the outcome);
   capture `clock`. Release.
3. `return owner.call(construct)` (no timeout). `construct(writer)` on the paper Writer thread: under `_lifetime`
   re-check `not _closed`, `_core is core`, `_paper is owner`, `self.clock is clock is owner.clock`,
   `owner.settings.path.parent == core.settings.path.parent`, `owner.audit_connection_is_owned(writer)`; else
   `WriterClosedError("PAPER_STARTUP_OWNER_REVOKED")`. Lock released; return
   `PaperRepository(owner, financial_policy=financial_policy, financial_source=financial_source)` (its own
   `owner.call(_home)` and `PaperFinancialRepository`'s `owner.call(home)` run inline on the owner thread with the
   original `require_full`).
4. Errors of `PaperRepository`/`PaperFinancialRepository` propagate unchanged (e.g.
   `PAPER_FINANCIAL_POLICY_AND_SOURCE_REQUIRED_TOGETHER`); the claim stays consumed (no second constructor).

Lifetime: the runtime keeps no reference to the repository; the consumer passes the SAME object as PaperVenue's
`PaperStore` and financial store. After `close()` every repository call fails with the original
`WriterClosedError("WRITER_CLOSED")`. Queued at close -> `PAPER_STARTUP_OWNER_REVOKED`; running at close -> close
waits FIFO.

Controls: public hook, no `_paper` access by consumers; no second Writer (no `WriterThread(...)` in the hook); no
lock-held wait; no nested finite timeout; same validated Store/Clock/home; exactly one constructor.

Deliberately NOT: does not open paper.db (use existing `open_paper`); does not change `open_paper` (which still
constructs/grades under `_lock`, see F7); no PaperFinancialPolicy/Inputs/Settings/profile/capital construction,
no PaperVenue, no native PAPER risk/prepared/restart issuer, no cross-file transaction, no getter.

Tests (new `tests/unit/store/test_paper_startup_repository.py`):
1. `test_hook_constructs_the_original_repository_on_the_opened_paper_writer` (`repo.owner.schema_fact() ==
   runtime.paper_schema_fact()`, path `paper.db`, `repo.financial is None`).
2. `test_second_call_and_concurrent_calls_construct_once` (two threads: one repository, one
   `PAPER_REPOSITORY_ALREADY_CONSTRUCTED`; monkeypatched `WriterThread.__init__` counter unchanged).
3. `test_hook_waits_lock_free_on_a_blocked_paper_writer` (core accessors answer meanwhile).
4. `test_close_with_queued_hook_refuses_without_deadlock`.
5. `test_hook_needs_open_paper_and_refuses_the_loop_thread`.
6. `test_financial_policy_and_source_reach_the_original_financial_repository` (reuse `tests/unit/store/test_e4_paper.py`
   financial fixtures; mismatch -> RepositoryError and claim consumed).

---------------------------------------------------------------------------------------------------

## 4. native_paper pass-through on the original build_risk_engine

Module `trader.admin.ctl.virtual_account`:

```python
def build_risk_engine(  # noqa: PLR0913 - the injected hub ports of one composition root
    settings: Settings,
    runtime: VirtualAccountRuntime,
    *,
    unkeyed: UnkeyedTerms | None = None,
    operating: OperatingReader,
    quotes: QuoteReader,
    funding: FundingReader,
    status: VenueStatusReader,
    candles: CandleReader,
    depth: DepthSource,
    sessions: SessionCalendar,
    instruments: InstrumentSource | None = None,
    integrity: IntegritySource | None = None,
    stage_a: Callable[[TradeIntent], NativeStageA] | None = None,
    leverage: LeverageBoundSource | None = None,
    outcomes: OutcomeReader | None = None,
    native_paper: NativePaperReader | None = None,   # NEW, last, default None
) -> RiskEngine:
```
`NativePaperReader` from `trader_domain.risk_ports` (already the collector's slot type).

Semantics: one new guard after the existing exact-type check:
`if native_paper is not None and book is not RiskBook.PAPER: raise TypeError("a native PAPER source composes only
the PAPER book")` (`book = runtime.genesis.book`; a SIMULATION runtime would otherwise silently ignore it). Then the
existing `RiskCollector(...)` call gets `native_paper=native_paper` and nothing else changes: `_configured_model`
retained-model binding, `runtime.guard`/`GuardSources(virtual=..., virtual_leverage=...)`, `PaperLeverageBound`,
`SyntheticBrackets`, `RepositoryClock`, `VenueSources(account=runtime.account, ...)`, `risk_release_sha256()`.
Type validation of the reader stays the collector's original `_serves(native_paper, NativePaperReader)`.

Controls: default `None` = old algorithm byte-for-byte (same collector arguments); the original
`RiskCollector._capture_native_paper` hook does the work (native accounts, reservation-cut equality refusal, native
same-cut GR1 guard, venues subset); no collector private mutation; no copied constructor code.

Deliberately NOT: no PAPER executable path (MemoryRiskRepository V3 refusal and LIVE-only
`prepare_entry`/NativeEntryAdmission type guards unchanged); no reader construction; no lifetime reset, keepalive,
config/actor/verb expansion; virtual_account `_copy_bootstrap` (PR140/142 hunk) untouched.

Tests (new `tests/unit/ctl/test_risk_engine_native_paper.py`, reusing
`tests/unit/risk/test_paper_native_inputs.py::test_actual_reader_captures_one_native_full_store_cut` fixtures and
`tests/unit/ctl/virtual_account_support.py`):
1. `test_default_keeps_the_original_collector_arguments` (AST/kwargs check of the RiskCollector call + existing
   `test_risk_engine_wiring.py` GREEN).
2. `test_native_reader_reaches_the_original_collector_hook` (PAPER preview: native accounts, guard note
   "native PAPER same-cut GR1", runtime's PaperLeverageBound still used).
3. `test_reservation_cut_mismatch_surfaces_the_original_refusal`.
4. `test_native_reader_on_a_simulation_runtime_is_refused`.
5. `test_non_reader_is_refused_by_the_collector_slot` (`object()` -> TypeError).

---------------------------------------------------------------------------------------------------

## 5. Typed admin control-owner input

Module `trader.sys.service.admin_composition`:

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class AdminControls:
    """The actual owners of the E17 effect verbs. Carrying them grants nothing: AdminApi keeps the
    peer matrix, the safe-box moves (EDIT_ON_SAFE_BOX_PAGE), audit-first and EFFECT_BUDGET_NS.
    A None field keeps its verbs UNAVAILABLE with no audit row."""
    desk: ControlDesk | None = None              # trader.sys.control.actions.ControlDesk, exact type
    resumer: RiskResumer | None = None           # trader.admin.api.api protocols, structurally checked
    limits: LimitsWriter | None = None
    recon: ReconResolver | None = None
    run_id: Callable[[], str] | None = None

    def __post_init__(self) -> None: ...         # AdminApiError codes of section 0.4

def compose_admin(
    store: ExecutionStoreRuntime,
    *,
    authority: AuthorityState | None = None,
    publication: DurableRiskPublication | None = None,
    integrity: IntegrityObserver | None = None,
    controls: AdminControls | None = None,       # NEW
) -> AdminApi: ...

class AdminServerFactory:
    def bind_controls(self, controls: AdminControls) -> None:   # NEW, one-shot
        ...
```

`AdminControls.__post_init__`: desk `None` or `type(desk) is ControlDesk`; resumer `None` or
`inspect.iscoroutinefunction(getattr(resumer, "resume_human", None))`; limits likewise `set_limit`; recon `None` or
`resolve` callable and NOT a coroutine function (AdminApi calls it synchronously); run_id `None` or callable.

`compose_admin`: after the existing store check and BEFORE `store.core_writer` (no I/O first):
`controls` not `None` and not exact `AdminControls` -> `ValueError("Admin composition needs exact AdminControls")`;
`controls.desk` given and (`authority is None` or the desk's AuthorityState `is not authority`) ->
`AdminApiError("ADMIN_DESK_AUTHORITY_MISMATCH")` (STOP LIVE must void the SAME AuthorityState that live.status
reads; identity read of `ControlDesk._authority` with `# noqa: SLF001`, see F6). Then `AdminPorts(desk=...,
resumer=..., limits=..., recon=..., run_id=...)` from `controls` (all `None` when `controls is None`, exactly as
now).

`AdminServerFactory.bind_controls(controls)` (base, store-only factory): exact type else ValueError; second call ->
`ADMIN_CONTROLS_ALREADY_BOUND`; after `__call__` began -> `ADMIN_CONTROLS_AFTER_COMPOSITION_REFUSED` (the base
factory has no snapshot lifetime to recompose); `__call__` passes `controls=self._controls`. On the base factory
`authority` is `None`, so a desk can only be bound where an AuthorityState lifetime exists: the PR142/UID
`_AdminLifetime` version (delta in section 8), where `bind_controls` recomposes a COMPLETE new snapshot with the
safety snapshot's authority; it never mutates a served AdminPorts.

Controls: typed public API (consumers stop inventing kwargs); LIVE authority unchanged (GO LIVE is not an AdminApi
verb; desk verbs only void/stop/reduce); E17 limits-only config scope (limits.set of safe-box keys still refused
before any effect; no other config verb exists); no new approval/timeout default.

Deliberately NOT: builds no ControlDesk/ResumeDriver adapter/Recon map/LimitsWriter/run-id minter (none of the last
three has a producer in src today, F6); no change to AdminApi, admin_wire, peer matrix, admin_reads.py.

Tests (new `tests/unit/service/test_admin_controls.py`, avoids PR142's `test_admin_composition.py` hunks):
1. `test_absent_controls_keep_every_effect_verb_unavailable_without_audit` (regression, uid matrix).
2. `test_desk_on_the_same_authority_serves_stop_and_run_verbs` (real ControlDesk + AuthorityState, recording
   entry_gate/safebox/procedures fakes; emergency verbs UNAVAILABLE without run_id, RunRef(run_id, "uid-N") with it).
3. `test_desk_on_another_or_no_authority_is_refused`.
4. `test_resumer_limits_recon_reach_their_ports_after_audit_first` (HUMAN-only trip and safe-box key still
   EDIT_ON_SAFE_BOX_PAGE with no audit row and no port call; recon True/False/None -> DONE/CONDITION_HOLDS/UNAVAILABLE).
5. `test_wrong_shapes_are_refused` (sync resume_human, async resolve, non-callable run_id, object() controls).
6. `test_factory_binds_once_before_composition`.
7. `tests/hardening/h3/test_write_paths.py` (compose_admin with effect ports None) unchanged GREEN.

---------------------------------------------------------------------------------------------------

## 6. Flags: ambiguity, contradiction, scope (with the narrowest reading proposed)

**F1 (contradiction, blocks literal compliance).** The task forbids editing "any file of PR134/PR140/PR142 (git diff
--name-only origin/main...<head>)". That list includes `src/trader/store/runtime.py`,
`src/trader/sys/service/admin_composition.py`, `admin_reads.py`, `src/trader/admin/ctl/virtual_account.py` (PR140
def99b3c1 and PR142 ca60bda4c), and for PR142 also `connection.py`/`writer_thread.py` (only because PR142 is based
on this train). Literally, all five items are forbidden. PR142's OWN delta against this base is: runtime.py
`startup_refusals` (+18, class top), admin_composition.py (AdminServerFactory `settings` kwarg + SafetyRuntime in
`__call__`, imports), admin_reads.py `_authority`/`_status` (`status_nowait`), virtual_account.py `_copy_bootstrap`
line 303. These are UID/Root edits inside Claude-leased files. NARROWEST READING: edit the leased files only in
hunks disjoint from those own hunks (runtime.py new methods/fields; connection.py; virtual_account.py ~2983;
admin_composition.py `compose_admin` + new `AdminControls`), accept trivial import-block unions, and route every
change inside a PR140/PR142 hunk (AdminServerFactory `__init__`/`__call__`) to PROPOSED_DELTAS_FOR_ROOT.md.
Default without an answer: base `bind_controls` NOT written; its delta goes to Root (section 8). Please confirm.

**F2 (request wording vs existing code).** "Revalidate ... under its lock" inside the Writer callback with the
existing `_lock` deadlocks: `close()`, `grade()`, `core_schema_fact()`, `paper_schema_fact()` hold `_lock` while
waiting unbounded on the same Writer FIFO, so a queued callback waiting for `_lock` never runs and they never
return. Narrowest fix: the separate never-waiting `_lifetime` lock of 0.2; `_lock` semantics unchanged.

**F3 (lease gap).** The coalesced, finance-gated O(1) observation needs a Writer-level job gated on `_write_jobs`
(as `observe_audit_prefix`), i.e. `src/trader/store/writer_thread.py`, which the task's edit list omits.
writer_thread.py is a Claude Store file and is NOT in PR134/PR140/PR142's own deltas against this base. Requested:
extend the lease to writer_thread.py for the one method of 2b. Fallback if refused (weaker, documented): runtime-side
coalescing over public `owner.call(probe, wait_timeout_ms=...)` keeps <=1 probe queued but the first caller waits
until its deadline behind a held finance job instead of answering at once, and the probe counts as a write job.

**F4 (scope).** "Actual authenticated configuration publisher owns invalidation/commit retirement" conflicts with
the correction (no ingress/publisher in E17). Narrowest reading: Store-side invalidation is purely observational
(epoch/data_version/schema), successor = consumer re-capture with original-row proof; no publisher API now; a later
phase publisher reuses the same epoch. "Singleton" read as: one generation source per opened core Writer lifetime.

**F5 (connection.py is strictly needed).** The authorizer runs only at preparation and sqlite3 reuses cached
statements by SQL text, so only a connection-owned per-execution observer meets "same prepared INSERT executed
twice". Classification is keyed by SQL text (the cache key); `max(rowid)`/count heuristics were rejected:
`INSERT OR REPLACE ... (rowid, ...)` rewrites a row in place undetected.

**F6 (item 5 producers that do not exist).** No class in src implements `RiskResumer.resume_human` (the owner is
`ResumeDriver.resume(..., actor=ResumeActor.HUMAN, ...)`), `ReconResolver.resolve(book, venue)` (owner is the
per-venue `Recon.resolve()`), `LimitsWriter.set_limit` (P4 H5-10, a config writer) or a run-id minter. The carrier
admits them structurally; building those adapters/owners is outside these five and, for limits, must be agreed as
the one E17 config verb. A production desk exists only after execution start and needs the SafetyRuntime
AuthorityState that the PR142/UID factory lifetime opens, so a constructor kwarg cannot carry it at
`production_ports` time: hence one-shot late `bind_controls` (HANDOFF wording "constructor input" read as "typed
factory input"). The desk/authority identity check reads private `ControlDesk._authority`
(`sys/control/actions.py` is not in the edit list); alternative: a public read-only `authority` property there.

**F7 (left as is).** `open_paper` (and `open_writer`) still construct, grade and audit-append while holding `_lock`;
not requested, unchanged. The hook requires `open_paper` first.

**F8 (consumer needs to confirm).** `startup_call` hands the operation a `WriterConnection` as requested, not the
WriterThread. UID's `NativeConfigurationRepository` pins `WriterThread.call` on an owner object it gets from
`core_writer` (500 ms probe under `_lock`). If UID needs the WriterThread identity inside the loan, say so; the
narrowest change is unchanged signature + UID calling its `_capture(writer)` through `startup_call`.

**F9.** The PR142/UID `AdminServerFactory` already takes `settings`/`bootstrap` kwargs; the HANDOFF statement
"constructor accepts ONLY store" is true on main and this base only.

---------------------------------------------------------------------------------------------------

## 7. Hunks, conflict map, checks

| file | hunk | PR140/PR142 own hunk overlap |
|---|---|---|
| store/runtime.py | imports (`asyncio`, `dataclass`, `PaperRepository`, TYPE_CHECKING `Callable`, `WriterConnection`, paper policy/source) | adjacent to startup_refusals imports: trivial union |
| store/runtime.py | `ConfigurationGeneration` (module level after `_settings`), `__init__` fields, `open_writer`/`open_paper`/`close` field writes under `_lifetime`, new methods after `_grade` | none |
| store/connection.py | `_observe_authorization` flag, `__init__` fields, `_config_execution`, `config_write_epoch`, `configuration_mark` | none |
| store/writer_thread.py (F3) | fields + `observe_configuration` + `_observe_configuration` | none |
| admin/ctl/virtual_account.py | `build_risk_engine` signature, guard, collector kwarg, docstring | none (theirs: line 303) |
| sys/service/admin_composition.py | `AdminControls` (between compose_admin and AdminServerFactory), `compose_admin` kwarg/body, imports (`inspect`, `dataclass`, `ControlDesk`, api protocols) | compose_admin untouched by them; imports: union; factory: to Root (F1) |

Checks (per task): `ruff check`, `ruff format --check`, `mypy --strict` on touched files; Docker legs only via
`C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B --label <L> -- <paths>` when at most 2
`trader-linux-slot` containers are busy; paths = the five new test files + `tests/unit/store`
(`test_execution_runtime.py`, `test_single_writer.py`, `test_reader_thread.py`, connection/audit tests),
`tests/unit/ctl/test_risk_engine_wiring.py`, `tests/unit/risk/test_paper_native_inputs.py`,
`tests/unit/service/test_admin_composition.py`, `test_admin_reads.py`, `test_admin_read_isolation.py`,
`tests/hardening`, `tests/architecture`. Run receipts via `_wf/claude-85437152/run_with_receipt.py`. No router run,
no full gate, no PR.

---------------------------------------------------------------------------------------------------

## 8. Delta for PROPOSED_DELTAS_FOR_ROOT.md (written in the implementation step, against PR142/UID admin_composition.py)

1. `AdminServerFactory.__init__`: add `self._controls: AdminControls | None = None`; keep `settings`/`bootstrap`.
2. `AdminServerFactory.bind_controls(self, controls: AdminControls) -> None`: exact type; one-shot
   (`ADMIN_CONTROLS_ALREADY_BOUND`); store; if `self._lifetime is not None`, delegate to
   `self._lifetime.bind_controls(controls)`.
3. `_AdminLifetime.bind_controls(controls)`: loop-local one-shot; if `_safety` snapshot exists and `_current()`,
   run a retained native job `compose_admin(store, authority=snapshot.authority, publication=self._publication,
   integrity=self.integrity_failed, controls=controls)` and publish `self._api` only if `_current()` and the
   snapshot is unchanged; `open_safety()` passes `controls=self._controls`; `initial_snapshot()` keeps no controls
   (effect owners only with the bound safety authority).
4. Non-bootstrap PR142 `__call__` path: `compose_admin(self._store, authority=authority, controls=self._controls)`
   only when `self._controls` has no desk or its authority is that `authority`; otherwise compose without
   controls and keep health/reads (no server failure).
Consumer order (UID app): `safety = await factory.require_execution_safety(bootstrap)` -> execution start ->
`ControlDesk(authority=safety.control.authority, entry_gate=..., safebox=..., procedures=...)` ->
`factory.bind_controls(AdminControls(desk=..., ...))`.
