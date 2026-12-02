# Recovered-position brain review contract

This prerequisite carries supplied recovered-position DATA through the existing brain
queue, budget journal, FINAL native invocation and result journal. It grants no position
ownership, entry, Risk or OMS authority. The P6 durable position producer and its atomic
management intake must be integrated and qualified separately.

`brain_management.py` owns a sparse `management.pack.v1`. Each position contains the
actual Core `trade_ref` and `state_ver`, instrument, side, quantity and known current
stop. Missing original entry profile, initial stop/quantity/R, fill/deadline and extrema
remain `UNKNOWN`. A temporary stop never becomes the original stop or R.

Present facts have explicit mark/observation, protection, instrument-terms and risk
ports, each supplied by its real owner. An average entry does not prove original W,
the sum of absolute loss for the original fills. `WITHIN` requires the complete actual
sum within the approved limit; a proven sum or lower bound above the limit establishes
`OVER`; otherwise fit remains `UNKNOWN`. An unavailable present snapshot permits only
HOLD or RE_STUDY advice. All advice still requires fresh normal Risk/OMS checks.

Pack `as_of_ns` and mark/protection observation times belong to the exchange-corrected
domain. `deadline_utc_ns` belongs to the existing Core call clock. No direct comparison
or invented conversion joins these domains. The producer must recheck actual freshness.
The call deadline is immutable through request, debit, invocation, result and replay.

`management_scope_of` binds the canonical pack, producer/evidence references, original
request reference, actual position versions and deadline into a genuine `mrv_` subject
and management `epi_`. The legacy wire `cycle_id` slot carries this subject only in the
explicit `ManagementCallRequest` variant, with `scope_kind=MANAGEMENT`, `mpk_`, FINAL,
DECISION and `review.v2`. Entry variants continue requiring their original `cyc_`/`pk_`
data. No Candidate, CycleStarted, entry intent or historical fill is fabricated.

`management_system_text(pack_ref)` supplies the exact reference visible to the CLI;
`PreparedManagementContext(request, pack)` checks that instruction and the canonical
pack document actually supplied as user text. `management_result_of` is the one strict
semantic path for receipt and replay. The adopted P11 `manage_review.py` nucleus keeps
`review.v1` semantics and extends `review.v2` with explicit version echo and RE_STUDY.
HOLD, REDUCE, CLOSE and TIGHTEN_STOP retain their existing constraints; SET_TRAIL remains
code-only. RE_STUDY is a distinct lifecycle request, never HOLD, NO_TRADE or an order.

`BrainRuntime.submit_management_review_job` persists `ManagementReviewRecord` before
the existing queue can reserve `AiDispatchRecordV2`. The existing invocation producer
binds that real request record, debit, schema, model/account and deadline to the native
FINAL frame. Completed `AiCallRecordV2` is the durable result outbox. A charged uncertain
delivery is not resent; a completed result is retained across restart.

`BrainService.management_results` exposes `ManagementReviewResults.pending()` and
`drain(sink)`. `management_result_event` is a wake notification only. Deliveries include
the original pack and request/debit/invocation/result hashes. Drain introduces no second
queue or ACK store and holds no lock across I/O. After cancellation or restart it emits
the same delivery identity again, without another provider call.

The P6 adapter to the existing ReviewApplySink/ReviewDue must atomically compare current
owned position versions/evidence and the original deadline, then record request,
versions, result hash and its disposition with the effect/intake. Its durable identity
must deduplicate concurrent drains and restart. Returning acknowledges durable intake,
not venue execution. A separate `current_state_ver` read followed by an unchecked apply
is insufficient. RE_STUDY must reach the existing explicit study lifecycle; HOLD never
implicitly schedules it. Missing brains or facts preserve temporary protection and the
entry hold.

Internal provenance: P11 `eef5a6b87c88d541ec91bdc3f50f9ee24e0dd0a1`,
`manage_review.py` blob `b36a360540d3ffb1324c9553b573da8e2c82d463`, introduced in
`7ea5d06630`. Both sources declare `LicenseRef-Proprietary`; this introduces no external
dependency. The complete P11 manager, await-held manager lock, full-history ManagePack,
ReviewDue and bridge dependency graph are not copied. The existing P6/P11 adapter owns
those lifecycles; this contract supplies the bounded request/result seam.
