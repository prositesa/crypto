# Governing source publication contract — revision 4, adopted design only

Root adopted the finite clock amendment `393af978` after full read and independent design review `431200c4`. This updates the SAME contract files. Exact revision3 JSON/Markdown remain in `source-owner-clock-history/`. This is an implementation contract, not an implemented owner, complete temporal certificate or ENTRY authority. Existing stored v1/v2 bytes remain unchanged.

The owner holds one private immutable source/repository publication root and one short lock across all books, venues and facades. Every governed writer publishes its actual port-visible values through that owner, and every public root capture uses the same lock. Full detached values and private predecessor associations matter; public hashes, sequence numbers and timestamps do not establish authority. An A-to-B-to-A publication still invalidates the old preparation. Independent mutable producers without these hooks keep actual increases closed.

Governed values include actual account/reconciliation/connection/working state, limits, consent/authorization/activation, full guard/ceiling/origin, instrument/unit/filter/cost/mapping/session controls, consumed outcomes and clock-source/sample/invalidation controls. Ordinary chosen mark/top/depth/funding/bar observations preserve their actual values and observation/judgment times; every price tick need not bump the governing epoch. A permission stop, disconnect, exclusion or governing quality closure cannot be disguised as a normal tick. None/unknown stays unknown.

All awaits, actual statistics/evaluation/verification, original value binding, V2/spec/cash/audit construction, codecs, large copies and heavy candidate maps are prepared outside the publication lock. A side-reader generation check followed by the existing expensive commit is insufficient, as are two locks or an arbitrary callback under the lock.

## Final publication under the SAME lock

1. Resolve an exact original committed request first. Return its original receipt/evidence/TTL without a fresh time read or new reserve; this is historical recovery, not dispatch permission.
2. Compare actual owner/predecessor roots, book revision, shared audit head and private prepared value association.
3. Use one explicitly owned concrete cheap clock-module primitive to read monotonic M0, current host UTC U, monotonic M1, in that order. A structural Clock/plugin/provider supplied by the request is not trusted. Reject malformed/backwards values without a swap.
4. Apply only fixed precompiled integer predicates from owned scalar rows and complete temporal clauses. Do not call the estimator, `project`, `project_bracket`, codecs, evaluators, providers, arbitrary callbacks or graph validation here.
5. Bind the ACTUAL final readings and original references into small distinct immutable private/public evidence leaves, one constant-size PublicationLink and root/result shells. Heavy graphs already exist. Actual observations cannot be pre-stamped; do not use a mutable placeholder or a post-publication corrective log.
6. Install one root pointer containing all state/H1/cash/audit/context/request associations and the evidence link before unlocking. Every exception before the swap publishes nothing; response loss afterward preserves the commitment.

A successful operation can linearize at the middle trusted UTC observation because no governed writer or public root capture can cross the same lock before the final checks/evidence/swap finish. A long preemption can make response or dispatch late. Preserve the original observation and expiry; actual dispatch recheck is still required. This does not claim instantaneous knowledge of an unobserved external event.

## Current UTC plus offset; exact whole-bracket checks

Use `T=U+selected_original.offset_ns`. The former mono-only/anchored-time proposal is superseded; do not silently use anchorUTC plus elapsed monotonic time. Current clock source `d08f4f54`/newtest `4f3ce968` passed Windows183 and Linux319 focused checks. Its pure supplied-bracket arithmetic is preparation/test evidence, not a callable final primitive or source authentication.

The exact selected original slot must be usable over ALL `[M0,M1]`, and every better rank `(rtt,-anchorMono,original_index)` must have a disjoint usable interval. Endpoint selection equality alone misses an interior-only competitor. Preserve all permitted drift values, including p=Q and p>Q, signed floor/ceiling and inclusive age/skew edges. Require membership stability only when actually consumed; never infer it from fixed selection.

Precompute actual float-derived alarm/degraded/cap thresholds outside the lock without changing their old semantics. The final uncertainty/age interval must remain in the actual consumed state AND ordered-reason/entry-health component. Signing usability can coexist with NO_TRADE and never grants entry. The actual entry-clock producer rule and its source hooks remain unimplemented. At most64 sample rows bounds arity, not wall time or integer bit complexity; no new cap or latency guarantee is invented.

## Complete actual temporal and Stage A association

The certificate comes from actual owned original inputs, not a caller list of covered predicates. Include every consumed age/future/expiry/session/delivery/selector/funding/authority/state/history branch and actual invocation or noninvocation among P01-P18 in the inventory. True freshness `0<=T-a<=A` has exclusive end `a+A+1`; original strict TTL/authority ends remain strict. Keep connected truth components, even when a later boundary would loosen a rule. Unsupported source, branch or changing operand closes increases. No StageB-only profile is accepted as a full certificate.

V2 stores complete derived outputs, not original StageA bars and clock lineage. Retain additive owner-held exact CoinSeries H1/D1/Candle/completeness originals, the complete actual keyed decision-bar mapping, timeframe, BarClock and full RiskMethod. Run real public `derive_inputs` outside the lock and compare ALL typed stored fields, including those omitted by `derived_hash`. Preserve actual method values; do not substitute the stored method or repair source bars.

For the future actual same-evaluation capture, use corrected `T//1000000` and integer uncertainty ceiling `(u(M1)+999999)//1000000` from the proved conservative upper bracket bound FROM THE START. M0 uncertainty is not exact at the unknown monotonic location of the UTC read. Preserve the actual consumed BarClock; a weaker earlier value cannot be relabelled afterward. If endpoint ceilings are identical, they already give the same upper-bound value. Later publication is a separate actual observation; mixed bar/uncertainty constraints require the complete compiler, not a flat TTL or rewriting context now.

The evidence link binds original record/context/certificate association to actual U/M0/M1, selected slot, corrected T, uncertainty bounds and consumed branch in the same root install. Capture link/root under the lock and traverse/copy outside it. No new audit kind, seal rewrite or durable codec is introduced.

## Safety and remaining implementation

Genuine valid minimal reducing/tightening/close/cancel paths bypass long analytical entry collection and the entry lease/certificate. Missing entry data must not erase their reducing verdict. This creates no durable emergency journal, per-order ACK or fabricated successful protection.

Actual producer adapters, trusted paired primitive, full typed governing frame, StageA/prelude provenance, complete compiler, mandatory prepare/install and companion evidence API still need implementation and race/failure proofs. Exact retries preserve original commitment; stale novel work needs honest recollection under an explicit future budget, not a patched audit hash or default retry count. Lifecycle/recheck replacement, durable restart/P5 settlement, dispatch and full R11 gate/mutations remain incomplete.
