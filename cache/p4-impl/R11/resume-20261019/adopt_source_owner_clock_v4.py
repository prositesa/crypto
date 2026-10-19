"""Adopt the reviewed design in the SAME contract files, preserving exact v3."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
target = HERE / "source-read-contract.json"
md = HERE / "source-read-contract.md"
before, md_before = target.read_bytes(), md.read_bytes()
assert sha(before) == "9625d48dbfa3a4e6a74663356cabaf5b8654ce3763fe9958ecdb326c84ba826e"
assert sha(md_before) == "b3786af44a939c4d692b08738c20753b500e60b741ecee65878a9a0b46792db1"
assert (HERE / "source-owner-clock-history/source-read-contract-v3-9625d48d.json").read_bytes() == before
assert (HERE / "source-owner-clock-history/source-read-contract-v3-b3786af4.md").read_bytes() == md_before
proposal_bytes = (HERE / "source-owner-clock-amendment.json").read_bytes()
assert sha(proposal_bytes) == "393af978728ce4946bc498887c367fc2a4cfd6e5d6442fa5094010edc486b725"
proposal = json.loads(proposal_bytes)
for name, pin in proposal["source_pins"].items():
    raw = (ROOT / name).read_bytes()
    assert sha(raw) == pin["sha256"] and len(raw) == pin["bytes"]
peer_bytes = (HERE / "source-owner-clock-independent-review.json").read_bytes()
assert sha(peer_bytes) == "431200c4c475488ad0a23f883dea249edf5d6eae3f5efe4e6c3e2e1d7251f12f"
data = json.loads(before)
data["revision"] = 4
data["status"] = "ROOT_ADOPTED_FINITE_OWNER_CLOCK_DESIGN_ONLY_NOT_IMPLEMENTED"
data["previous_reviewed_json_sha256"] = sha(before)
data["scope"] = "Same R11 source-owner design; current host U+offset/final paired reads and complete actual original association. No source ownership/ENTRY/implementation acceptance."
data["current_facts"] = [
    "Memory repository has atomic captured-root/book/head and full captured native opening cash; no actual governing producer hooks or final temporal authority.",
    "Clock snapshot/bracket exports selected originals and exact arithmetic. d08f/4f3c passed first Windows183 and ONLY Linux319; this does not authenticate actual reads or producers.",
    "V2 retains full stored derived outputs, not original StageA bars/BarClock derivation lineage; additive owner-held originals/full comparison remain required.",
    "Existing interfaces and historical v1/v2 bytes stay unchanged. Actual entry clock_usable producer rule, complete compiler, application owner and durable dispatch are not implemented.",
]
for name in data["source_pins"]:
    raw = (ROOT / name).read_bytes()
    data["source_pins"][name] = dict(sha256=sha(raw), bytes=len(raw))
data["source_pin_note"] = "Current exact bytes; historical line/range findings remain in byte-preserved v3. Updated kernels have their separate accepted focused evidence, not new full-source claims here."
data["concrete_private_operations"][4]["outside_lock"] = proposal["finite_private_preparation_proposal"]["PreparedOwnedCommit"]
data["concrete_private_operations"][4]["under_lock"] = proposal["final_publication_sequence_proposed"]
data["volatile_and_clock"]["exact_time_limit"] = "Final composition-owned mono/UTC/mono; use actual middle U+selected offset with exact whole-bracket selection/health and complete temporal/joint BarClock checks before same-root swap."
data["volatile_and_clock"]["root_decision_needed"] = "Concrete actual producer hooks, complete typed frame/compiler/entry-health mapping and mandatory owner integration still require implementation; no partial profile is accepted."
data["clock_amendment"] = {
    "adopted_proposal_sha256": sha(proposal_bytes),
    "independent_design_review_sha256": sha(peer_bytes),
    "preserved_rules": proposal["remains_from_revision3"],
    "governing_vs_ordinary_volatile": proposal["governing_vs_ordinary_volatile"],
    "preparation": proposal["finite_private_preparation_proposal"],
    "final_sequence": proposal["final_publication_sequence_proposed"],
    "integer_checks": proposal["fixed_integer_clock_checks"],
    "actual_evidence": proposal["actual_evidence_association_proposed"],
    "conditional_operations": proposal["conditional_operations_from_inventory"],
    "future_controls_NOT_RUN": proposal["direct_future_proofs_not_run"],
    "unimplemented": proposal["unimplemented_prerequisites"],
    "root_bar_clock_choice": "For the future actual same-evaluation owner capture, correctedT=actualU+the proved original selected offset; X=correctedT//1000000; uncertainty_ms=(u_at_monotonic_after+999999)//1000000. Consume that conservative upper bound FROM THE START. Preserve actual originals; no retrospective rewrite or lower-end uncertainty-as-exact claim. Identical endpoint ceilings naturally produce the same upper-bound value, not a separate fallback authority.",
    "arithmetic_limits": "64 sample rows bounds arity only; no hard latency or bit-width guarantee, no guessed upper drift/uncertainty/age cap. Actual entry health is not signing usability.",
}
data["root_decisions_before_code"] = [
    "Design adoption settles SAME owner/root/lock and final trusted mono/UTC/mono/current U+offset; assign the concrete mandatory implementation seam only after exact claim/sync.",
    "Implement actual registered governing producer publication/value hooks, including global permission and clock invalidations; independent mutable providers keep real increases closed.",
    "Retain and verify StageA actual originals/full derived/method/BarClock and every actually consumed P01-P18 prelude/noninvocation, then implement COMPLETE exact temporal/joint clauses. No partial StageB certificate.",
    "Settle concrete entry-clock producer mapping, primitive ownership and companion receipt/evidence API plus explicit engine retry/budget behavior; no request-chosen callback/default retry count.",
    "Preserve safety bypass, original duplicate semantics, full captured cash/H1 conservatism, unsupported lifecycle/recheck/durable/P5 obligations and all old record bytes.",
]
for row in data["proof_plan_only"]:
    if row["id"] == "SR13":
        row["oracle"] = "Only owned comparisons, trusted compound mono/UTC/mono, bounded precompiled integer checks, actual small immutable evidence/PublicationLink/root shells and ONE swap; heavy callbacks/graphs/codec/math remain outside. Exceptions before swap publish nothing."
    if row["id"] == "SR14":
        row["case"] = "Exact temporal/mixed-clock boundary across final bracket; pause after accepted middle UTC while another writer/reader waits"
        row["oracle"] = "Full actual certificate/selection/health checks refuse crossed components without a swap. Successful operation linearizes at accepted middle U under SAME owner lock; later expiry changes dispatch eligibility, never original TTL/commitment. No executed owner proof."
data["limitations"] = "Design-only. Actual producer coupling, full compiler/StageA/prelude/entry clock proof and mandatory owner integration remain unimplemented; no source authentication, fullR11gate/mutations/durability/lifecycle/dispatch/router acceptance."
data["root_adoption"] = dict(utc=datetime.now(UTC).isoformat(), same_task=True,
                             original_v3_preserved=True, source_or_test_edits=0)
md_text = """# Governing source publication contract — revision 4, adopted design only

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
"""
assert target.read_bytes() == before and md.read_bytes() == md_before
target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
md.write_text(md_text, encoding="utf-8", newline="\n")
receipt = dict(utc=datetime.now(UTC).isoformat(), original_json=sha(before), original_md=sha(md_before),
               current_json=sha(target.read_bytes()), current_md=sha(md.read_bytes()),
               amendment=sha(proposal_bytes), independent_review=sha(peer_bytes),
               design_only=True, implementation_accepted=False)
with (HERE / "source-owner-clock-root-adoption.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(receipt, stream, indent=2); stream.write("\n")
print(json.dumps(receipt))
