"""Settle first-slice CACHE design choices; no candidate implementation/imports."""

import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[4]


def pin(path):
    raw = path.read_bytes()
    return {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


prior = HERE / "native-quality-native-winner-design-worker-01a16039-v1.json"
assert pin(prior)["sha256"] == "a7bfcfb9ceadb4333bd61058f47cd9dd58f94cdc27f289697f7a50ccf57c9954"
old = json.loads(prior.read_bytes())
for relative, expected in old["source_pins"].items():
    assert pin(ROOT / relative) == expected

report = {
    "schema": "same-r11-native-quality-native-winner-history-final-design-worker-v2",
    "status": "SETTLED_CACHE_DESIGN_PENDING_FINAL_PEER_AND_ROOT_IMPLEMENTATION_AUTHORIZATION",
    "basis": {"prerequisite": old["basis"]["prerequisite_scope"],
              "v1_design": pin(prior), "independent_cas_challenge": old["basis"]["independent_cas_challenge"],
              "scope": "This v2 settles the v1 spelling choices and supersedes its shared QUALITY/PASS native-route sketch. Source pins unchanged; no further broad inventory or runtime check."},
    "first_slice": "Genuine original fixed-bridge callable native producer only. Legacy run_pass remains exact; production session routing, native lifecycle repair and all consumer/current ENTRY integration remain explicitly pending.",
    "six_choices_settled": [
        {"id": "S1", "choice": "Original owner route", "decision": "Add BinanceMarketSource.produce_native_quality() with NO raw/time/history/policy/callback arguments. It calls one held original new VerdictPublisher._produce_native_quality method on its exact bound publisher. Add only that fixed callsite to the existing original registry. Do not edit MarketHub._run_publisher or legacy methods."},
        {"id": "S2", "choice": "Finite raw/history DTO home", "decision": "Append exact frozen native raw/history/time/publication value types and explicit copy validators to trader_domain/quality_publication.py. Native bridge captures original private owner fields; pure new publisher helpers rebuild detached native scratch using existing rule/window/hysteresis implementations. No market_quality.py algorithm/API changes or new snapshot protocols across adapter owners."},
        {"id": "S3", "choice": "One accepted winner/history", "decision": "Add immutable _OwnedMarket.native_quality child, prebuild publication+posthistory inside the same candidate before the existing full-root CAS. All ordinary root/market descendants preserve it. No write to Store._quality, legacy publisher memory/counters/events or a second accepted-history location."},
        {"id": "S4", "choice": "Prepared native completion and source scope", "decision": "Use a distinct exact private _NativeQualityUpdate in the existing operations update union. New publisher __init__ gets one transient candidate slot; the new native method stages (actual invocation, exact prepared native update). Existing _SourceOperations._complete calls a bridge special prepared-native branch which validates the slot and uses original _stage/_claim/_consume/_publish/_discard/_abort/_end rules without live _updates recapture. Use QUALITY/('NATIVE_PASS',) with a new fixed scope shape so it can never repair old QUALITY/PASS evidence."},
        {"id": "S5", "choice": "Native controls and proof action", "decision": "Original legacy reset/forget callsites block native continuation in the same original negative close root, preserving last accepted winner; None never seeds/reset-repairs. Explicit native reset/forget/lifecycle repair remains unsupported pending later exact wiring. Schedule NO proof requests in first slice; pre-existing asked/pending facts alone may enter the frozen pass. No postwinner scheduler callback or error boundary is required now."},
        {"id": "S6", "choice": "Time and UTC consumers", "decision": "Retain selected branch AND usable set/count evidence with original full-bracket projection. Separate NativeQualityTime/NativeQualityPassPublication leaves all legacy classes/functions/graphs unchanged. T=U+offset is observation association, never UTC(M1) or trusted judgment as_of. If any required candle/session/UTC-dependent consumer predicate lacks an adopted interval/reference rule, the first native API returns a fixed unavailable outcome BEFORE CAS; no partial positive/hysteresis advance or invented scalar-current value."}
    ],
    "exact_history_field_contract": {
        "private_root_types": {
            "_OwnedMarket": "governing, observations, fences (existing) plus native_quality: _NativeQualityState | None",
            "_NativeQualityState": "last_winner: _AcceptedNativeQuality | None; continuation: _FrozenNativeQualityHistory | None",
            "_AcceptedNativeQuality": "publication: NativeQualityPassPublication; history: _FrozenNativeQualityHistory (same immutable value used as continuation)",
            "_NativeQualityUpdate": "publication: NativeQualityPassPublication; post_history: _FrozenNativeQualityHistory; predecessor_history: _FrozenNativeQualityHistory. Held predecessor pointer is validated against expected_root.market.native_quality.continuation BEFORE any structural copy; it is not supplied as public API authority."
        },
        "frozen_history_contents": [
            "Native subject/kind tracks: exact subject/key, effective InputVerdict orNone, last_ns, pending_since_ns, clearing_since_ns, clearing_worst orNone, long_clear, transitions; exact native _seen tuple/set membership rebuilt on scratch. Nested verdict originals copied with existing closed copy logic.",
            "Native hysteresis backward_steps and native resume epoch/since are retained explicitly so no mutable legacy counter/history is silently inherited. Window/activity diagnostic counters matter only when part of the actual captured/evaluated original algorithm; first API exposes no legacy publisher passes/transitions display claim.",
            "No live _Track, VerdictHysteresis, ResumeTracker, dict/set/deque, Pydantic __dict__ or original mutable model aliases in accepted history; only exact detached finite immutable fields. The new evaluator may allocate native scratch privately and discard it on failure."
        ],
        "genesis_and_blocking": [
            "native_quality=None means unbound/unsupported, ALWAYS unavailable. Initialize _NativeQualityState(last_winner=None, continuation=explicit empty immutable history) exactly once during genuine original bridge bind, off-lock before that existing bind CAS. Never initialize when a later pass seesNone.",
            "An actual native winner installs last_winner(publication,history) and continuation pointing to that immutable history together. The next pass retains that exact actual continuation as its predecessor.",
            "An actual legacy reset or forget changes only continuation toNone while preserving last_winner/history in the same close descendant. Further native calls fail unavailable; no empty-history fallback, automatic repair or copying current mutated legacy hysteresis.",
            "A removed previously retained native subject without supported original selective-control wiring is also unavailable, not an inferred forget/reset. Native lifecycle repair remains a declared future producer-control task."
        ],
        "three_constructor_rule": "Existing _OwnedMarket initialization explicitly creates original native genesis; original _close explicitly carries/block-preserves the child; ordinary _publish explicitly carries it unless this exact prepared native completion supplies its prebuilt replacement. _Root layout/memory_store writers are unchanged."
    },
    "native_scope_and_legacy_preservation": [
        "New actual native operation is QUALITY/('NATIVE_PASS',) with the fixed original VerdictPublisher._produce_native_quality callsite and a distinct exact registry key-shape. Old QUALITY/('PASS',) allowlist/semantics are unchanged.",
        "For ONLY this actual native scope, original begin/abort close must preserve old observations.quality and all old legacy fields; it closes the native scope's own fence and changes the actual governing/root identity. Ordinary original closes keep their old legacy invalidation semantics.",
        "Prepared native success replaces only native_quality and repairs only the matching NATIVE_PASS fence using existing lineage logic. It never clears/repairs a legacy PASS closure or stamps old legacy quality as the new native result. Old legacy Store/public frame fields and event counters are not overwritten by native outcome.",
        "Bridge _source_begin recognizes actual original reset/forget owner/callsite, not the generic QUALITY_CLOSED kind, and passes a private negative-only continuation-block discriminator to controller close. Its shape is closed/native and only removes continuation eligibility. Legacy reset/forget bodies/parameters stay exact; no guessed gone set.",
        "Public inspection returns detached historical last_winner with its own native source scope. History/DTO equality, a repaired legacy PASS, generic False/ENDED, or another bridge's result never creates native producer authority."
    ],
    "no_failure_atomic_section_and_cleanup": [
        "All raw captures, projections, native model/history validation, exact update copies, result allocation and complete root candidate are finished off-lock. Preserve current original owner/operations/candidate pointer checks before lock.",
        "Under existing repository._publication: repository._root is expected_root AND actual owner/current claimed completion AND original continuation predecessor/candidate identities. Only then assign repository._root=candidate. Full-root identity remains mandatory for clock-only/financial-only siblings, including A-B-A.",
        "There is no fallible callback after store that grafts accepted history. Pub/history are already stored together, no dual Store/native acceptance, no history pointer installed elsewhere and no callback/clock/copy/model work under lock.",
        "Original _discard, _complete slot finalization and _end remain after publication. Their exceptions cannot retrospectively mean unpublished; preserve actual installed last_winner/history in every latest descendant, including abort closes. Tests distinguish a pre-CAS failure from publication-then-cleanup-error. No rollback/retry/default reseed.",
        "A prebuilt outward result avoids fresh post-CAS result copy allocation. This does not claim arbitrary Python cleanup is exception-free; honest post-CAS exception identity remains possible, with the actual root providing the installed historical winner."
    ],
    "fixed_workflow": [
        "Noarg original bridge API -> held original new publisher method -> begin registered NATIVE_PASS original invocation/close -> retain expected full root, actual clock leaf and native history continuation.",
        "Closed finite bridge capture of original complete raw graph and detached native scratch predecessor, with exact original owner/type/container/method guards. Capture existing raw bounds, never time-projected live stats/admission/resume/ask calls. Recheck original source/root/control after capture.",
        "Held original SystemClock.read_bracket M0/U/M1 exactly once AFTER freeze. Pure evaluator recomputes all mono ages/window statistics/activity/resume/hysteresis at M1. Any required unadopted UTC-dependent predicate -> unavailable before stage/CAS, no history advance.",
        "Pure evaluator builds factual native publication+immutable posthistory. Set the publisher's transient candidate slot to the exact invocation/update pair; no accepted state is stored there.",
        "Existing operations._complete -> bridge specific prepared-native branch validates fixed original caller graph/slot/currentness -> original stage and claim -> controller._publish native-update branch validates predecessor identity before copy, prebuilds full native candidate then performs existing full-root CAS.",
        "Always clear the transient slot/end the original invocation without deleting a later nested invocation's slot. On native success, do not touch legacy outputs, counters or mutable history. On stale/error, discard only this speculative candidate and preserve the actual latest root."
    ],
    "finite_capture_boundaries": {
        "reuse": "Complete inventory/chronology in 34d3988e remains the operand checklist. No duplicate broad source scan here.",
        "original_bounds": "Actual native SampleWindow max_samples/window, baseline deque maxlen/configured span, MAX_LAG_SAMPLES50000, REST hosts8/boundedRTTperhost, reconnectlog512 per actual runner, actual configured watch/resync/native registries and current original instrument/timeframe keys. Retain all required original samples; no new truncation/threshold or manufactured universe cap.",
        "unsupported_shape": "Exact native type/backing/finite bound/original field guard failure yields unavailable before original bracket/CAS. Never invoke foreign hash/eq/iteration/descriptor to validate raw inputs. If an actual needed operand has no safe finite original bound/capture in these owners, that is a concrete candidate blocker requiring root scope review, not permission to silently expand adapters.",
        "history_not_legacy": "Accepted native history is private-root sourced; legacy mutable hysteresis/resume/shown/counters are not accepted history. Capture raw repair facts directly, not hub._resume_pending; raw reconnect history, not reconnect_times() hidden monotonic read; raw resync/windows, not pruning summaries.",
        "proof": "Frozen _asked_at and original wait/failure/blocked/attempt/listing operands may establish already-pending status at M1. No new ask_proof call in this slice; absence/expiry remains the existing conservative raw outcome."
    },
    "final_source_owners_for_later_root_cache_implementation_authorization": [
        {"path": "src/trader/risk/market_source.py", "delta": "Private native state/winner types; initialize/preserve/block child at3constructors; NATIVE_PASS close preserveslegacyrow; prepared-native update handling and prebuilt candidate/full-rootCAS. Existing financial/clock/root layout and ordinary source semantics preserved."},
        {"path": "src/trader/admin/ctl/market_source.py", "delta": "Noarg original fixed bridge API; held method/callsite+native scope shape in existing registry; closed finite raw capture; prepared completion branch; reset/forget negative block. No production session route or general raw-provider callback API."},
        {"path": "src/trader/marketdata/publisher.py", "delta": "One __init__ transient native candidate slot insertion plus new native entry/pure scratch helpers. Original run_pass/reset/forget/helpers ASTexact; no mutable legacy accepted-history/output/counter writes."},
        {"path": "src/trader_domain/quality_publication.py", "delta": "Append frozen native raw/history/time/publication value types and exact closed copiers/validation. Preserve all old legacy definitions/fields/None/split-floor and old graph bytes. No frozenwire/MANIFEST/RECORD_TYPES edit."},
        {"path": "src/trader_domain/market_source.py", "delta": "Add exact private _NativeQualityUpdate and closed copy/union support only; preserve all original operation lifecycle methods and old records. Fixed native scope registration remains in actual bridge. No generic positive DTO completion API."}
    ],
    "explicit_read_only_source_dependencies": [
        "src/trader/risk/memory_store.py (_Root layout and financial code)",
        "src/trader/marketdata/state.py (old writer/store shell)",
        "src/trader/marketdata/session.py (runtime loop/start/reset/forget routing)",
        "src/trader_domain/market_quality.py (existing evaluators/hysteresis/window algorithms)",
        "Existing loop/book/candle/tracker/reconciler/supervisor/clock/plan source owners; no algorithm or adapter rewrites without a new concrete blocked operand."
    ],
    "final_test_scope": {
        "new_files": [
            "tests/unit/ctl/test_native_quality_producer.py: genuine original fixed bridge/owned clock/operation route, root/history winner, control/currentness/donation/cleanup/legacy independence",
            "tests/unit/marketdata/test_native_quality_inputs.py: raw freeze order, exact finite scratch/history copies and M1 arithmetic, pending proof/UTC-unavailable boundaries, new structural time/legacy graph compatibility"
        ],
        "existing_tests_preserved": "All10 modules/AST inventories in34d3988e remain unchanged by default. Reuse original fixture helpers without rewriting them if sufficient; any newly necessary helper file must be explicitly disclosed before claiming the exact cache bundle. Do not rerun existing accepted tests merely for design.",
        "meaningful_matrix": [
            "Positive genuine noarg native call and second success consuming exact last native history; old Store/public legacy frame values and publisher mutable history/counters remain unchanged. NATIVE_PASS cannot reopen legacy PASS fence.",
            "Ordered complete raw capture before original M0/U/M1; poison every live getter afterfreeze/nevercalled; actual original raw-bound checks and hostile native-type/descriptor/container refusals before callbacks. M1boundary tests for raw monitor/activity/listing/resume/hysteresis, not cached early summaries.",
            "Clock-only/financial-only/root A-B-A/nested original close during off-lock work while native leaf equal -> STALE with exact later winner/history. No leaf-only comparison, retry or current-root substitution.",
            "Pre-CAS enter/clear/resume/copy failure leaves history exact; post-CAS _discard/slot/end failure leaves publication+history together in latest descendant, with no false unpublished/rollback. Transient candidate cleanup cannot clear a later nested candidate.",
            "Real original reset/selective forget blocks continuation and old candidates while preserving lastwinner. Ordinary legacy pass/begin/close does not resetnativehistory or mistakenlyrepair NATIVE_PASS; unsupported removed-subject/native repair stays unavailable.",
            "Actual missing/invalid/unstable owned clock, interior selected/membership boundary, unadopted required UTC predicate -> unavailable beforeCAS, no stamp/current/judgment donation. Full branch+usable set and uncertainty/floor observations retain old original arithmetic tests.",
            "Existing pre-asked proof may affect frozen pass; new need schedulesnothing and cannot become samepasspending. No proof/transport/model I/O invoked by read/copy or native producer firstslice.",
            "Exact original legacy run_pass/reset/forget/operation-lifecycle function AST and old29quality/62publisher assertions/graphs/None/splitfloor retained; newtype copier does not rewrite old quality graph/wire. Cached/static/runtime epochs never relabelled."
        ]
    },
    "choices_remaining": "None of the six root defaults remains open as a design choice for this five-source/two-new-test first slice. A concrete code blocker or additional helper owner requires root review rather than silent expansion. Final peer reviews this v2 before parent authorizes CACHE implementation.",
    "source_pins": old["source_pins"], "builder": pin(Path(__file__)),
    "limits": "CACHE design only; no candidate/source/docs/memory/Git/router/manifest/clock/probe/runtime/test mutation or execution; no actual211/whole acceptance, production routing, native lifecycle repair, exactUTC(M1), consumerENTRY/fullpolicy or arbitraryPython closure/privategraph isolation claim."
}
out = HERE / "native-quality-native-winner-design-worker-01a16039-v2.json"
assert not out.exists()
out.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))
print(json.dumps({"path": str(out.relative_to(ROOT)), **pin(out), "status": report["status"],
                  "source_owners": 5, "new_test_files": 2}, indent=2))
