# P17 bounded manual runtime integration proposal

The source candidate uses the original Core Writer, RiskGate, IntentIntake and ExecEngine.
No shared file was changed. The accompanying patch registers migration 10 only; preserve
all other owners' migration rows and order it after their lower IDs on the actual carrier.
The SQL is already included by setuptools' existing `migrations/*.sql` package rule.

## Actual owner seams still required

1. Construct `ManualRequestRepository(execution_store.core_writer,
   timeout_ms=actual_registered_functional_journal_wait)` at original Core composition, off
   the event loop as required by the existing Core Writer getter. It creates no Store/handle.
   The native schema must contain 0010_manual_requests.sql before this repository is exposed.

2. Implement `ManualInputSource.capture(form, *, deadline_ns) -> ManualInputSnapshot` on the
   existing same-Core producer. Supply the actual InstrumentRiskSpec, RiskLimitSet and
   ManualIntentContext: registered manual strategy version, original coin-map reference,
   actual trade/target/leg and exchange-corrected UTC creation. Retain the first context on
   retry. No `manual@...` default, fake healthy flag or caller-selected timestamp is accepted.

3. Bind `ManualRequestAccess.current() -> ManualRequestActor` in the actual server request owner.
   Every call must recheck the original request's native peer, exact verb/body, current paired
   device, POST/JSON, Host/Origin/CSRF and revocation. Returned peer_uid/device_digest/verb and
   SHA-256 of the exact request body are observed DATA only; the API verifies verb/body binding
   and each await is followed by the original fresh current-actor check. Audit actor derives
   from this actual peer UID, without a default HUMAN or uid. A wire
   `device_id`, actor string, bool or reusable context cannot implement this permission seam.
   P6's actual PortalSecurity.paired_write(facts,cookie,WriteMethod.POST) yields no grant and
   explicitly requires fresh effect/reply scopes; preserve that behavior. Portal and Core are
   separate processes: do not pass a fabricated in-memory PortalSecurity into Core. Extend the
   original native request family and its authenticated session/nonce binding on its owner.

4. The native guard's existing G5 `ManualSession` and its original nonce/replay/hourly budget
   must be produced by the real authenticated HUMAN/manual path. Its current declaration is
   trader_safebox.guard.rules.ManualSession; the guard view initially holds `manual=None`.
   The new runtime never creates/replaces this session. Missing original permission stays a
   refusal. The per-minute repository cap additionally consumes the real configured
   exec.manual.max_per_min; identical UUID retries do not consume it again.

5. Compose `ManualExecutionRuntime(repository, source=actual_source, risk=original_risk,
   intake=original_intake, engine=original_engine, occupancy=original_occupancy,
   max_per_min=actual_configured_limit)` with the SAME original execution owners. The runtime
   calls RiskGate.dry_run for preview and IntentIntake.evaluate for submission; ExecEngine owns
   its existing Intake.recheck, native TX1, dispatch, guard and OMS. Market stays the original
   MARKET intent, planned as LIMIT IOC by exec_plan with actual current quote/slippage and
   PERCENT_PRICE. Limit retains the user's supported TIF. No second cap/risk/send path exists.

6. Route only the closed native verbs to ManualOrdersApi.handle(verb,body,access,
   deadline_ns=original_immutable_deadline). GET cannot reach this handler. Validate body/verb
   binding in both transport and handler. A private reply needs the original final current
   paired-device check; never log the request/context/cookie or raw exception text.

7. Individual Close/Cancel need the original reducing/SystemWrite controller and actual
   position/manual-entry ownership; ExecEngine.submit accepts entries only. The current handler
   raises MANUAL_ORIGINAL_REDUCING_CONTROLLER_REQUIRED before a request claim for these actions.
   Do not manufacture a SYSTEM envelope or use a Close-All controller as a symbol close.
   Stop registration/cancel/fire needs the existing P10 TriggerEngine: current pure mapping
   returns CONDITIONAL_ENGINE_REQUIRED. Registration is not execution; fire requires a fresh
   original full risk evaluation and immediate original fill protection.

8. Startup reconciliation must associate STARTED/UNKNOWN request IDs with their original
   intent/dispatch/OMS records. Until that original-owner bridge exists, retries return UNKNOWN
   and never resubmit or renew deadlines. A missing dispatch row, timeout, exception or process
   restart alone is not proof of NOT_SENT. Terminal request results are retained; no generic
   API is provided to overwrite UNKNOWN as FILLED. Original unsent reservation retirement after
   revoked/cancelled admission must also be bound by the actual financial owner.

## Candidate validation boundary

New controls use the actual Store/WriterThread transactions and original IntentIntake/ExecEngine
construction, with explicitly synthetic risk and paired-port seams. The positive unit case
reuses E11's actual Core journal/engine/face and sealed native risk fixture: it expects one TX1
and one handoff, followed by honest UNKNOWN because that factory has no committed OMS snapshot.
It does not invent an ACK/FILL. Negative and persistence controls cover one
atomic UUID claim, exact content/device conflict, original-context/deadline retention, terminal
result/request/intent binding, observed-peer audit identity, restart, rate/replay, dry-run,
cancellation/queued late commit and honest UNKNOWN. They do not
establish HUMAN, actual account, approved-order, native or whole-phase acceptance. Runtime checks
remain unrun pending the root's capacity allocation and official exact-source qualification.
