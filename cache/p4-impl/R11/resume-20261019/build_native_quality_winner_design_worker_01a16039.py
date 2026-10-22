"""CACHE design only; hashes and AST, no candidate imports/source/runtime actions."""

import ast
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[4]


def pin(path):
    raw = path.read_bytes()
    return {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


prereq = HERE / "native-quality-prerequisite-scope-worker-01a16039-v1.json"
peer_path = HERE / "native-quality-native-cas-history-challenge-01a16039-v1.json"
assert pin(prereq)["sha256"] == "34d3988eecb9f8f0aa85eee69dde9615de5fdea6eb169f6aa148119667d18462"
assert pin(peer_path)["sha256"] == "794417db2d3f1bce993676f49eac34738acd6a3189654fb1237845e074b872e5"
previous = json.loads(prereq.read_bytes())
peer = json.loads(peer_path.read_bytes())
for relative, expected in previous["source_pins_read"].items():
    assert pin(ROOT / relative) == expected
for relative, digest in peer["basis"]["quality_source_pins_from_current_guard_epoch"].items():
    assert pin(ROOT / relative)["sha256"] == digest
paths = [
    "src/trader/risk/market_source.py", "src/trader/risk/memory_store.py",
    "src/trader_domain/market_source.py", "src/trader/admin/ctl/market_source.py",
    "src/trader/marketdata/publisher.py", "src/trader/marketdata/state.py",
    "src/trader_domain/quality_publication.py", "src/trader_domain/market_quality.py",
    "src/trader/marketdata/session.py", "src/trader/marketdata/reconcile.py",
]
constructors = []
relative = "src/trader/risk/market_source.py"
for node in ast.walk(ast.parse((ROOT / relative).read_bytes())):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_OwnedMarket":
        constructors.append({"path": relative, "line": node.lineno, "positional_arity": len(node.args)})
assert len(constructors) == 3 and all(row["positional_arity"] == 3 for row in constructors)

design = {
    "schema": "same-r11-native-quality-native-winner-history-design-worker-v1",
    "status": "CONCRETE_CACHE_DESIGN_FOR_ROOT_REVIEW_NO_IMPLEMENTATION_OR_RUNTIME_CLAIM",
    "basis": {"prerequisite_scope": pin(prereq), "independent_cas_challenge": pin(peer_path),
              "chronology": "Parent supplied later published 2c60f3 guard checkpoint; this report checks only unchanged relevant source pins. It neither accepts actual211 nor an authoritative whole gate and makes no full source/cleanliness assertion."},
    "root_defaults_applied": [
        "Legacy VerdictPublisher.run_pass stays exact. First slice is a genuine callable native producer through the bound fixed original bridge, while production session routing explicitly stays pending.",
        "Raw capture is closed native owner capture. All raw facts and detached accepted-history scratch precede the held original M0/U/M1. No post-freeze source/estimator/proof callback contributes to the frozen pass.",
        "If retained estimate evidence includes usable counts/membership, use SELECTED_BRANCH_AND_USABLE_SET. T=U+offset is the original observation association; never UTC(M1), never donated to trusted SymbolQuality.judgment/as_of.",
        "Unavailable clock/UTC-dependent predicates stay unavailable; preserve old LegacyQualityTime fields, split floors, judgmentNone and old graph/byte behavior."
    ],
    "selected_linearization": {
        "decision": "One private immutable native-quality child in existing _OwnedMarket; publication and accepted history are fields of the same prebuilt winning candidate. Do not use the legacy Store writer as a dual-store commit bridge.",
        "field_placement_pseudotypes_not_code": {
            "_OwnedMarket": "existing governing, observations, fences + native_quality: _NativeQualityState | None",
            "_NativeQualityState": "last_winner: _AcceptedNativeQuality | None; continuation: _FrozenNativeQualityHistory | None",
            "_AcceptedNativeQuality": "publication: NativeQualityPassPublication; history: _FrozenNativeQualityHistory; no mutable publisher/store references",
            "_FrozenNativeQualityHistory": "immutable exact tuples of subject/kind _Track values + native _seen, backward-step accounting if exposed, and native resume epoch/since. Nested verdicts are exact detached copies, not legacy _Track/dict/set aliases.",
            "NativeQualityTime": "original ClockBracketRead, factual retained owned snapshot/selected branch+usable-set evidence, uncertainty endpoints, T_observation; evaluation_mono_ns=M1. No exact judgment_utc_ns field or native approval flag.",
            "NativeQualityPassPublication": "separate factual structural pass graph using the new time variant and existing symbol rows/global model rules; a separate class/copy function can leave every existing LegacyQualityTime/QualityPassPublication function AST exact. Public construction grants no source authority."
        },
        "why_here": [
            "_Root already owns market; adding a child inside _OwnedMarket preserves _Root layout and all financial/clock/book fields. memory_store.py is a read-only dependency for this first design, not a required source edit.",
            "Only three current _OwnedMarket constructors exist, all in risk/market_source.py: initial bind, governing close, ordinary publication. Each must explicitly initialize/preserve/block the native child as specified; no implicit default can silently reset it.",
            "Keep _MarketRows and public MarketSourceFrame/legacy Store shell unchanged. New native producer does not write MarketStateStore._quality, publisher._hysteresis/_seen/_shown/_last_global/_passes, legacy PassResult or subscriber events. No post-store callback is needed to synchronize a second authoritative copy.",
            "The returned public graph is detached historical inspection. The next native pass reads only the actual root's private continuation; it never accepts caller-returned graph/history or reconstructs authority from equality."
        ],
        "states": [
            {"name": "UNBOUND_OR_UNSUPPORTED", "representation": "native_quality is None", "rule": "Native producer is unavailable. None never means initialize on demand."},
            {"name": "ORIGINAL_NATIVE_GENESIS", "representation": "_NativeQualityState(last_winner=None, continuation=explicit empty immutable history)", "rule": "Construct once off-lock during the existing genuine fixed native bind, and install with that bind's original root CAS. Do not copy mutable legacy history. Empty native history has ordinary initial hysteresis/resume semantics, no prior good-time credit."},
            {"name": "ACCEPTED", "representation": "last_winner=(publication,history), continuation is that immutable history", "rule": "Only the actual native full-root winner produces this state; next native pass starts from that exact retained continuation."},
            {"name": "CONTROL_BLOCKED", "representation": "last_winner retained; continuation=None", "rule": "Keep the historical winner available as historical data but refuse further native production/initialization. Original explicit native reset/forget repair and production lifecycle routing are separate pending work; no automatic reseed after failure, None, closure or equal records."}
        ],
        "candidate_and_final_section": [
            "Prepare all copies, frozen post-history, NativeQualityPassPublication, private native state, complete root shell and detached outward result before entering the publication lock. Freeze predecessor root, original native-quality continuation identity and actual invocation/slot revision.",
            "Inside existing repository._publication use only original fixed pure identity/currentness checks: repository._root is expected_root, same fixed bridge/controller, registered original operations/current claimed completion, exact invocation/candidate pointers, retained private continuation predecessor. Full root identity is mandatory even if market/history identity is unchanged.",
            "The only installation is repository._root = fully_prebuilt_candidate. At that point native publication AND history win together. No graph copying, object construction beyond already existing fixed-shell conventions, user callbacks, projection, clocks, providers or legacy shell swaps belong in the final section.",
            "No new synchronization store, public generation token, DTO equality, leaf-only CAS, rebase to latest root or automatic retry substitutes for the existing actual root and operation lineage. _SourceOperations remains per-owner reentrancy bookkeeping, not a promise of arbitrary thread safety."
        ]
    },
    "fixed_original_owner_api": {
        "proposed_entry": "BinanceMarketSource.produce_native_quality() -> detached native producer outcome, no raw/time/history/policy/callback arguments",
        "invocation": [
            "The bound bridge checks its original hub/publisher/clock/repository/collaborator graph before capture and calls a held original new private publisher method. Reuse the publisher's existing registered _SourceOperations; add exactly one fixed native producer callsite to the existing allowlist/metadata inventory.",
            "Begin QUALITY/PASS with the existing governing closure semantics before raw capture. The returned invocation.expected_root supplies the actual private clock leaf and native-quality continuation. Capture no later root as a replacement predecessor.",
            "Bridge captures finite exact native operands; a pure private publisher evaluator receives only these frozen operands and detached scratch. It returns a prebuilt factual candidate and post-history; it cannot publish or call live sources itself.",
            "Stage/claim that original prepared update using existing operation bookkeeping, and consume it through the same owned controller/full-root publication path. Do not call _updates(invocation) after freeze if it re-reads live getters; use a dedicated prepared-native completion branch analogous in custody to the existing special risk-listing branch.",
            "The prepared-native branch must validate the exact original invocation/owner/callsite and its own held candidate tuple before staging; arbitrary public NativeQualityPassPublication/_NativeQualityUpdate construction is never sufficient. A private transient candidate slot, if needed to preserve _complete plumbing, is one invocation-local pending value cleared on end, not a second accepted-history/business store.",
            "Root should choose the exact staging spelling in the cache candidate: either existing _complete with a one-invocation held prepared candidate branch, or an explicit prepared completion helper that retains all _current/_valid/_stage/_claim/_discard/_abort/_end rules. Do not silently skip lifecycle finalization to avoid the legacy live-capture branch."
        ],
        "no_session_route": "Do not change MarketHub._run_publisher, start/stop/readiness/event counters or real production loop in this slice. A genuine fixed-bridge method tested with original owners is a producer implementation; it is explicitly not production runtime integration.",
        "inspection": "A separate no-clock capture_native_quality() may return a detached copy of last_winner plus unavailable continuation status; it cannot initialize, renew, advance history, probe or repair a fence. Public fields do not grant current native authority."
    },
    "reset_forget_and_other_controls": {
        "current_gap": "Original reset, forget and Store._begin_quality_pass all use QUALITY_CLOSED/PASS. The sink sees actual invocation.callsite/owner but not forget(symbols) arguments. Treating every generic close as reset would erase history each pass; ignoring real reset/forget would preserve a wrong predecessor.",
        "first_slice_choice": [
            "At original bridge _source_begin, recognize the fixed original VerdictPublisher.reset/forget callsites and propagate a closed private negative-only native-continuation block to the existing controller close. Never derive this from caller data or generic QUALITY_CLOSED alone.",
            "The controller close still uses the actual latest root and preserves last_winner/history in any new descendant. For these exact original controls only, replace continuation with None in a fixed native shell in the SAME close root assignment. All other ordinary close/publish constructors preserve native_quality verbatim unless executing the actual prepared native winning update.",
            "This is an explicit unsupported continuation boundary, not native reset/forget implementation. Existing legacy reset/forget bodies/semantics remain exact. No newly opened native pass repairs CONTROL_BLOCKED merely by closing/repairing QUALITY/PASS or finding equal records.",
            "Without forwarding genuine removed subjects, a selective native forget cannot be implemented honestly. Direct native capture that detects a removed former subject without supported original control must return unavailable rather than silently drop/reseed other tracks. Root may later claim exact typed native reset/forget/gone-set wiring as its own bounded follow-up.",
            "Other data/clock/financial changes invalidate an in-flight expected full root. Their ordinary descendants retain accepted history as history; future supported passes reevaluate the new frozen facts/resume epoch from that history without retroactive timestamp changes. A genuine new native winner alone advances continuation."
        ],
        "source_scope_of_block": "One explicit negative-only control discriminator in bridge->controller._close (or equivalent fixed original private method), exact native scalar shape checked. No new product quality policy/reason enum or public favorable flag is required."
    },
    "failure_and_cleanup_truth_table": [
        {"when": "before full-root CAS / copy or evaluation exception", "publication": "No new native winner", "history": "Prior immutable state unchanged; actual later root preserved", "action": "Abort/end original invocation once. No automatic retry or default reinitialization. Original exception identity follows the existing internal API contract."},
        {"when": "full-root CAS refuses", "publication": "STALE, no new native winner", "history": "Latest actual state exact", "action": "No proof request, no legacy output write, consume/end attempt; preserve any real sibling/closure winner."},
        {"when": "CAS stores candidate", "publication": "Publication and accepted history already installed atomically", "history": "Stored inside accepted native leaf", "action": "Return/outward copy was prebuilt. Subsequent operation cleanup cannot define whether the CAS occurred."},
        {"when": "_discard / slot.closed / _end fails or triggers descendant close AFTER CAS", "publication": "PUBLISHED_THEN_ERROR boundary, never silently called unpublished", "history": "Every descendant close retains the installed last_winner/history; continuation may be blocked only by an actual supported negative control", "action": "Propagate/report cleanup error honestly without rolling back or repeating the producer. The actual root leaf remains the durable-in-memory evidence of the winner even when no success result was returned. No claim of arbitrary Python exception-free cleanup."},
        {"when": "caller-side result rendering/copy fails AFTER method returns", "publication": "No retroactive effect", "history": "Actual accepted root unchanged", "action": "Inspection/rendering supplies no renewal or second commit."}
    ],
    "finite_raw_capture_design": {
        "owner": "Existing exact bound BinanceMarketSource native graph; no general new raw-source protocol. Validate fixed types, native dict/tuple/deque backing and exact original method identities before invoking declared original getter or copying fields. Unknown descriptor/hash/eq/iteration callbacks must not run.",
        "before_M0": [
            "Copy snapshots/records/session/nullable original receipts and update IDs; actual original listing fetch-mono/configured max age; current watch and candle-binding identity; component/depth links and ConnectionFacts; original candle SeriesFacts; RestProof inputs and tracking origin.",
            "Copy raw SampleWindow timestamp/value pairs and spans/max_samples; LatencyTracker baseline point pairs and spans; actual lag uncertainty (do not recompute historical lag samples with a new offset); loop sample pairs; original per-host RTT deques/host set; reconnect timestamps from native runner policy histories WITHOUT reconnect_times() hidden clock read.",
            "Copy activity tau/weight/last timestamp; resync timestamp windows, not resync.in_window() pre-pruned counts; original resume raw repair facts (store epoch, streaming, link frame/phases, listing presence, actual per-venue last success, book states). Use native accepted resume epoch/since, never hub._resume_pending() or mutable legacy ResumeTracker as accepted history.",
            "Copy only accepted native root history into detached scratch using closed fixed fields for every _Track value/effective verdict, _seen and native resume. Old failed legacy mutations and display counters are not an eligible predecessor.",
            "Copy pre-existing early-proof _asked_at/last failure/blocked/attempt/listing raw facts needed by the original pending predicate, including original spacing/wait semantics. Existing pending count alone is insufficient. No ask_proof mutation belongs to capture/evaluation.",
            "Recheck actual invocation/revisions/control and retained root/history after all copies, then call held original SystemClock.read_bracket exactly once. Freeze is complete before M0; no source call or public estimator projection gets relabelled as a raw original input after this point."
        ],
        "finite_bounds": [
            "Use existing original MAX_LAG_SAMPLES=50000, actual SampleWindow._max_samples, native baseline deque maxlen derived from configured baseline, MAX_REST_HOSTS=8/REST_RTT_SAMPLES, MAX_RECONNECT_LOG=512 per actual native runner, actual configured watch limits and existing resync tracked-symbol/history bounds. Do not create new favorable data truncation or numeric product limits.",
            "Instrument/link/timeframe domains are the exact finite actual current native owner registries and retained accepted-history keys. Validate size/shape against the original owner configuration/bounds before copying; malformed/unbounded/foreign private state makes the new producer unavailable, not partially successful.",
            "The native producer slice must not claim a global universe cap that actual source does not expose. If a required retained-history domain cannot be bounded by the native owner contract without silently dropping old states, treat it as an explicit implementation blocker or supported-control prerequisite before expanding scope."
        ],
        "after_M1": "Pure scratch evaluation at M1 recomputes windows/age/activity/resume/hysteresis. UTC-dependent candle/session judgments may be explicitly unavailable if the original observation interval does not support the required predicate. Full selected-branch+usable-set evidence is retained; no exact UTC(M1) or native health from stable reason labels alone."
    },
    "proof_request_disposition": {
        "recommended_first_slice": "No scheduling side effect in this producer slice. Evaluate only already asked/pending raw facts frozen before M0; any new proof-needed fact is retained only as inert diagnostic intent for a later explicitly wired scheduler. No requested=False/True argument controls source authority.",
        "why": "Original ask_proof changes actual proof controls and can close a source. Adding it after a native winner would immediately create a later descendant and another failure boundary; it is unnecessary to establish frozen producer chronology.",
        "if_root_requires_postwinner_scheduling_now": [
            "Finalize/end the native invocation and expose its actual winner outcome first. Only PUBLISHED may trigger held original request scheduling, outside publication lock and outside the native candidate/acceptance try fence. STALE/pre-CAS error schedules nothing.",
            "The request has its own current scheduling reference and may cause a new original proof-source close. It never changes the historical native publication/history or donates proof_pending/returned data to that same pass.",
            "Record an independent requested/refused/post-publication-error outcome; do not relabel an already published native pass as unpublished, rollback history or retry the producer on scheduler exception. Original network/pending bounds remain unchanged."
        ]
    },
    "smallest_proposed_owner_scope_now": [
        {"path": "src/trader/risk/market_source.py", "required": "Add private immutable native-quality child/type(s); initialize once at original bind; preserve at all three constructors/ordinary changes; negative-only continuation block on exact original controls; prepared-native candidate branch with unchanged full-root/operation CAS semantics."},
        {"path": "src/trader/admin/ctl/market_source.py", "required": "No-argument fixed native bridge API, original graph/finite raw capture, exact native callsite registration, prepared completion route and explicit reset/forget blocking. No live recapture after freeze."},
        {"path": "src/trader/marketdata/publisher.py", "required": "New private frozen-input evaluator/native entry method using detached accepted native history. Legacy run_pass/reset/forget/helpers stay exact; no legacy counters/shell writes."},
        {"path": "src/trader_domain/quality_publication.py", "required": "New exact factual time/publication copy/validation variant without modifying legacy graph semantics. Old public construction remains non-authoritative."},
        {"path": "src/trader_domain/market_quality.py", "required": "Only finite immutable raw/history/scratch helpers if hosted here; reuse current rule algorithms and configured bounds. No policy/threshold/hold change."},
        {"path": "src/trader_domain/market_source.py", "required": "Only if the shared operation update tuple requires a distinct exact _NativeQualityUpdate/copy allowance. Keep old records/fields/graphs unchanged; no public backend donation or generic prepared-update API. A controller-local exact private completion branch may avoid this edit if it preserves original operation custody."}
    ],
    "not_required_source_edits_for_first_slice": [
        "src/trader/risk/memory_store.py/_Root layout, financial book/current_reason/CAS paths: read only; private market child is already carried through all root writers.",
        "src/trader/marketdata/state.py and legacy _QualityPassWriter/MarketStateStore._quality: read only; deliberately not the new native acceptance path.",
        "src/trader/marketdata/session.py production loop/start/stop/events/readiness: read only and explicit pending integration; first native API does not claim runtime routing.",
        "Raw monitor/book/series/reconciler adapter owners stay read only if safe fixed native capture is possible. If an operand cannot be captured using supported exact original fields/bounds, expand exact owner claim before source editing; do not hide an extra adapter rewrite."
    ],
    "required_new_meaningful_controls": [
        "Genuine fixed bridge/no-argument original producer with actual owned clock and real current native collaborators, plus second successful pass using exact prior accepted native history. All legacy store/publisher graphs/counters remain byte/identity exact.",
        "Full-root clock-only and financial-only replacements while market/history identity stays equal; native CAS must be STALE. No partial history acceptance and no proof request.",
        "Fail after speculative enter/clear/resume transition before CAS: original accepted history exact; next genuine pass starts there. Invalidation cannot turn missing continuation into a fresh empty history.",
        "Deterministic post-CAS _discard/_complete/_end error or governing close: installed publication/history remain together in latest descendant; no false unpublished, rollback, hidden retry or legacy overwrite.",
        "Legacy ordinary run_pass close preserves native history; real reset and selective forget block native continuation and old in-flight candidate. Equal rows, nested invocation, late closure and unsupported removed subject cannot reseed or infer a forgotten set.",
        "A public equal NativeQualityTime/publication/history record or caller-created update cannot publish without actual original active invocation/held completion. Malformed descriptors/backing mappings are refused before callback; declared arbitrary closure/private graph rewriting remains outside claim.",
        "Raw capture order finishes before original M0/U/M1; no getter after freeze, no hidden reconnect mono or live prune. Boundary tests evaluate captured raw samples and hysteresis at actual M1 and retain T/uncertainty/selected usable evidence.",
        "Already pending proof versus new post-freeze need are distinct. First slice schedules nothing; if postwinner scheduling included, its stale/error/descendant semantics are independently controlled and same pass never receives its result.",
        "All legacy quality publication/publisher/clock/source ownership tests retained. Exact original LegacyQualityTime fields/None/split-floor/old graph bytes and original run_pass AST verified without weakening existing failed-legacy-no-rollback tests."
    ],
    "remaining_exact_spelling_choices_before_candidate": [
        "Choose controller-local prepared-native completion versus a distinct exact private native update type in the existing operations union. Both must retain stage/claim/currentness/abort/end and full-root CAS; neither may recapture live data after freeze.",
        "Choose the domain home/names of immutable raw/history DTOs and the exact fixed source-shape/finite-copy guards. No favorable new truncation cap or claimed memory bound absent from actual owners.",
        "Review native genesis and negative reset/forget continuation blocker as the first slice's explicit supported lifecycle; original native repair/control/routing is pending, not silently implemented by None/defaults.",
        "Parent may keep the recommended no-proof-scheduling first slice or explicitly claim the extra separate postwinner action boundary. No callback belongs in native winner finalization either way."
    ],
    "scope_limits": "Design and local AST/hash reads only. No candidate implementation, imports, clock/probe/transport reads, tests, source/docs/memory/Git/router/manifest mutation, actual adoption, whole gate acceptance, current UTC/ENTRY/native full policy authority or session integration claim.",
    "source_pins": {relative: pin(ROOT / relative) for relative in paths},
    "three_current_ownedmarket_constructors": constructors,
    "builder": pin(Path(__file__)),
}
out = HERE / "native-quality-native-winner-design-worker-01a16039-v1.json"
assert not out.exists()
out.write_bytes((json.dumps(design, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))
print(json.dumps({"path": str(out.relative_to(ROOT)), **pin(out), "status": design["status"],
                  "source_candidate_written": False, "runtime_executed": False}, indent=2))
