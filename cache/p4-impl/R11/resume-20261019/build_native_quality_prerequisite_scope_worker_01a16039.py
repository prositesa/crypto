"""Read-only bounded code-current prerequisite proposal; no product imports/runtime."""

import ast
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent


def pin(path):
    raw = path.read_bytes()
    return {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def relpin(relative):
    return pin(ROOT / relative)


assess = HERE / "next-policy-source-boundary-code-current-01a16039-v2.json"
prior = HERE / "native-quality-time-next-review-01a15df5-v1.json"
assert pin(assess)["sha256"].startswith("7662b420")
assert pin(prior)["sha256"] == "747b1edb11784afb4a6165e481515e07b16a0405f394e277060410f46197da28"
current_assess = json.loads(assess.read_bytes())
for relative, expected in current_assess["source_pins"].items():
    assert relpin(relative)["sha256"] == expected

source_paths = [
    "src/trader/marketdata/publisher.py", "src/trader/marketdata/state.py",
    "src/trader/admin/ctl/market_source.py", "src/trader_domain/quality_publication.py",
    "src/trader/marketdata/session.py", "src/trader/marketdata/loopmon.py",
    "src/trader_domain/market_quality.py", "src/trader/marketdata/universe.py",
    "src/trader/marketdata/book_sync.py", "src/trader/marketdata/resync.py",
    "src/trader/marketdata/candle_store.py", "src/trader/marketdata/supervisor.py",
    "src/trader/marketdata/link.py", "src/trader/marketdata/reconcile.py",
    "src/trader/risk/market_source.py", "src/trader/risk/memory_store.py",
    "src/trader_domain/clock.py", "src/trader_domain/clock_plan.py",
]
test_paths = [
    "tests/unit/marketdata/test_quality_publication.py",
    "tests/unit/marketdata/test_publisher.py",
    "tests/unit/ctl/test_market_source_wiring.py",
    "tests/unit/risk/test_owned_clock_source.py",
    "tests/unit/clock/test_clock_plan.py",
    "tests/unit/domain/test_market_quality.py",
    "tests/unit/domain/test_market_quality_rules.py",
    "tests/unit/domain/test_market_quality_properties.py",
    "tests/unit/domain/test_market_quality_hardening.py",
    "tests/unit/domain/test_market_quality_aggregation.py",
]
selected = {
    "VerdictPublisher": {"run_pass", "_context", "_work_for", "_inputs", "_top_facts", "_global", "_show", "reset", "forget"},
    "ResumeTracker": {"update"}, "_QualityPassWriter": {"publish"},
    "MarketStateStore": {"_begin_quality_pass", "activity_rate", "links", "tracked_since_mono_ns"},
    "BinanceMarketSource": {"_check_links", "_quality_updates", "begin_quality_pass"},
    "LegacyQualityTime": {"judgment_utc_ns"}, "SampleWindow": {"stats"},
    "LatencyTracker": {"stats"}, "ActivityRate": {"rate_per_s", "_decayed"},
    "MarketHub": {"_run_publisher", "_resume_pending", "_repaired_since"},
    "OwnedClockController": {"capture", "estimate"}, "OwnedMarketController": {"_publish"},
    "ConnectionSupervisor": {"reconnect_times"}, "ResyncPolicy": {"in_window"},
}
anchors = []
for relative in source_paths:
    module = ast.parse((ROOT / relative).read_bytes())
    for node in module.body:
        if isinstance(node, ast.ClassDef) and node.name in selected:
            for function in node.body:
                if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) and function.name in selected[node.name]:
                    anchors.append({"path": relative, "name": node.name + "." + function.name,
                                    "line": function.lineno, "end_line": function.end_lineno,
                                    "ast_without_locations_sha256": hashlib.sha256(ast.dump(function, include_attributes=False).encode()).hexdigest()})
test_inventory = {}
for relative in test_paths:
    module = ast.parse((ROOT / relative).read_bytes())
    functions = [node for node in ast.walk(module)
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                 and node.name.startswith("test_")]
    test_inventory[relative] = {
        "pin": relpin(relative), "test_function_count_only_not_pytest_cases": len(functions),
        "module_ast_without_locations_sha256": hashlib.sha256(ast.dump(module, include_attributes=False).encode()).hexdigest(),
        "original_test_functions": [node.name for node in functions],
    }

report = {
    "schema": "same-r11-native-quality-frozen-raw-prerequisite-scope-worker-v1",
    "status": "CACHE_ONLY_PROPOSAL_NO_IMPLEMENTATION_OR_NEW_ACTUAL_CLAIM",
    "author": "/root/worker_failure_review / 01a16039",
    "basis": {"assessment": pin(assess), "prior_time_review": pin(prior),
              "assessment_scope": "Incremental refresh of unchanged quality source chronology, not a producer implementation or a whole-repository scan."},
    "gate_and_ownership_boundary": [
        "Same R11 claim. Parent owns tracked source/docs/memory/Git/sync/manifest/router and any later exact source claim. This helper writes this new cache proposal only.",
        "Actual guard18 adoption is a distinct current epoch; actual211 and authoritative whole gate are not accepted by this proposal. Current source969 plus parent inventory/hash-only item is not the old source968 clean snapshot.",
        "No product import, clock observation, probe, network, Docker/pytest/static rerun, source/runtime or account action. Existing completed tests are inventory/preservation requirements only, never rerun or acceptance here."
    ],
    "precedence": {
        "pins": {path: relpin(path) for path in ["docs/spec/RULES-PRECEDENCE.md", "docs/spec/master-prompt.md", "docs/spec/readme-answers.md", "docs/HANDOFF.md"]},
        "governing": [
            "RULES-PRECEDENCE makes master-prompt the product baseline with recorded later amendments. M55 missing/stale/corrupt critical data and abnormal latency -> NO TRADE; M66 never assume disconnected history; M73 never invent market facts.",
            "M84/M85 retain component design/implementation/test/run/validate/document and previous-phase gate discipline. The 2026-10-19 numbered decision-quality amendment explicitly requires code/tests and preserves mandatory source sufficiency, hard limits and gates.",
            "HANDOFF is a published historical checkpoint for the current guard claim; newer parent verified adoption/run status takes precedence over its older pending-cache wording. This report updates neither HANDOFF nor product decisions.",
            "A clock representation or source chronology engineering choice is not a new user threshold, quality policy, launch gate or assertion of exact UTC at M1. Linux product/runtime amendment remains in force."
        ],
    },
    "current_chronology": [
        {"at": "publisher.py:390-461", "fact": "Actual writer/predecessor starts first, then mono now, _context estimate, later host UTC and link facts, watch/candle source, snapshots/per-symbol sources/hysteresis, global mutable inputs, structural copy/native publish, legacy output. This is not freeze-before-bracket."},
        {"at": "publisher.py:463-483", "fact": "_estimate reads a current projection before a later host read. exchange_ms uses host_floor + offset_floor; it cannot be reinterpreted as floor((U+offset)/ms) or exact prior judgment UTC."},
        {"at": "publisher.py:505-621", "fact": "Admission, series, component/depth links, book/resync facts, activity/tracking/proofs, lag/loop/RTT/reconnect/resume and _seen/_hysteresis are consumed later. Freeze must cover them all, including zero/None/absent records and original instrument keys."},
        {"at": "market_quality.py:1031; loopmon.py:100; resync.py:164; supervisor.py:1242", "fact": "SampleWindow.stats prunes its live deque; resync.in_window prunes its live window; reconnect_times reads another monotonic clock internally. A pre-M0 result of these accessors is already time-projected and cannot just be labelled evaluated at M1."},
        {"at": "publisher.py:690; session.py:1210-1232", "fact": "ResumeTracker.update changes _epoch/_since and calls a live repair checker over streaming/links/listings/proof times/books. Treat resume history/repair operands as part of speculative state, not a read-only Boolean callback."},
        {"at": "publisher.py:365; market_quality.py:2443-2597", "fact": "Hysteresis mutates _tracks and _Track fields plus publisher _seen; reset/forget also alter accepted memory. Existing failed legacy passes intentionally have no rollback guarantee. New native accepted-history semantics cannot be retroactively attributed to legacy."},
        {"at": "state.py:269-306; risk/market_source.py:427-506", "fact": "Legacy _QualityPassWriter.publish discards source_pass.publish() result. ASSOCIATED means the structural legacy predecessor survived; native complete-root CAS may still be STALE after clock/financial publication. New native scratch acceptance must use the actual native publication outcome, not ASSOCIATED alone."},
        {"at": "memory_store.py:1446-1458; clock.py:111; clock_plan.py:174", "fact": "capture() is detached public clock inspection. estimate() reads later mono/UTC. New native producer must retain the same repository's actual private clock leaf from the writer's original root, then use original SystemClock.read_bracket and existing full-bracket arithmetic off-lock."}
    ],
    "recommended_bounded_contract": {
        "output": "A genuine historical native quality pass with retained original frozen raw graph, accepted hysteresis predecessor and original clock bracket/owned source association. It is neither current ENTRY authority nor a complete native risk policy input.",
        "chronology": [
            "Enter the existing fixed owner quality writer/invocation before any capture callback. Capture original quality control and the private same-root market/clock predecessor from that invocation. Exact graph ownership, declared native methods and accepted-history predecessor must be checked before any unknown descriptor/protocol/callback can run.",
            "Freeze the full finite actual raw graph and a coherent accepted-history predecessor. Use bounded native scalar/container copies, original nullable receipts and keys. Frozen lag samples retain the originally observed lag/offset history; do not recompute old lags using a new offset. No clock read or probe is needed to take a source snapshot.",
            "Finish raw capture, validate same invocation/source/predecessor survived capture, then take exactly the original native M0/U/M1 bracket through the held SystemClock implementation. No summary may be secretly refreshed or imported between these operations.",
            "At M1 evaluate the frozen graph with existing pure quality rules/configured thresholds on scratch state. Recompute age-dependent admission, windows/percentiles, resync/reconnect counts, activity decay and resume/hysteresis transitions at M1 from frozen operands. No live getters, source callbacks, estimator.estimate, host now, proof scheduling or probes enter the computation after freeze.",
            "Compile/project the retained original owned clock snapshot over the entire original closed bracket, preserving selected sample/index/offset, ordered reasons/state, full uncertainty endpoints and explicitly chosen dependency. U+offset is an observation association inside the bracket; M1 remains monotonic evaluation reference, not a point whose exact UTC was observed.",
            "Prebuild structural publication, copies, shells and scratch accepted-state replacement outside the existing publication lock. Final held original checks revalidate actual invocation/control, source/clock root and accepted-history predecessor. Full-root/source/clock A-B-A or governing close cannot be repaired by equal records or a fresh read. No automatic retry against a new predecessor.",
            "Install scratch accepted hysteresis/resume only after this actual native publication wins, using a prebuilt fixed-field no-callback finalization tied to that winner. On stale/copy/validation/failure discard scratch; retain the latest actual winner and its accepted history. Legacy display publication behavior remains its existing separately documented behavior.",
            "Delayed work/publication keeps the original M1/bracket/observation. No restamp, renewed sample, current offset substitution or native DTO flag can establish present validity. A future consumer still needs its actual current source/temporal predicate proof."
        ],
        "raw_inventory": [
            {"group": "symbol/universe/admission", "capture": "Detached SymbolSnapshot + original ContractRecord/session/timestamps/update IDs, tracker original fetched_mono per venue/configured listing max age, watch set and original symbol ordering; retained original instrument identities."},
            {"group": "connections/books/candles/proofs", "capture": "Every used component/depth link, ConnectionFacts and raw reconnect timestamps; actual book state/verified time/top mismatch + raw resync timestamps; SeriesFacts for each actual timeframe/source binding; original RestProof tuples, tracking origin and activity weight/last time/time constant."},
            {"group": "global monitors", "capture": "LatencyTracker sample-window pairs, baseline points and spans; existing lag uncertainty and its observed source meaning; loop-window pairs/span; per-host bounded REST RTT tuples and host membership. Recompute at M1 on detached native scratch, not on live stats(now)."},
            {"group": "resume and policy", "capture": "QualityPolicy and BookPolicy originals; store invalidation epoch; streaming flag, repair link frames/phases, listing presence, last proof success by actual venue, book usability; ResumeTracker epoch/since predecessor. Preserve unavailable/unknown instead of defaulting to health."},
            {"group": "accepted history", "capture": "Complete original hysteresis _Track state (effective/last/pending/clearing/worst/long_clear/transitions), _seen and reset/forget lineage. Display _shown/_last_global/_passes belong only if the new API emits PassResult/events; their acceptance must not silently advance on an aborted native pass."},
            {"group": "owned time", "capture": "Original writer invocation expected root, actual same-repository clock leaf/source/snapshot and fixed SystemClock binding. Outward ClockSourceView, public CompiledClockPlan or equal snapshot alone is insufficient provenance."}
        ]
    },
    "proposed_source_scope_for_later_root_claim": [
        {"path": "src/trader/marketdata/publisher.py", "bounded_delta": "Add a separate private native frozen-input evaluation path/scratch accepted history, preserving old run_pass/helpers/legacy mutation semantics. Never call old run_pass first and then a second native evaluation: that would consume hysteresis twice and produce two times."},
        {"path": "src/trader/admin/ctl/market_source.py", "bounded_delta": "Extend the existing fixed native writer with finite original-graph raw capture + original private clock association and native result handling; keep direct source/registry/inventory checks. No general callback provider, new source store or donated snapshot API."},
        {"path": "src/trader/marketdata/state.py", "bounded_delta": "Reuse existing writer/candidate/predecessor/copy seam; add explicit native result/final accepted-history integration without changing what old ASSOCIATED means or discarding actual latest legacy publication."},
        {"path": "src/trader_domain/quality_publication.py", "bounded_delta": "Add one factual exact new time variant/copy dispatch only if needed. Preserve LegacyQualityTime fields, judgment_utc_nsNone, old rows/graphs and signed split floors. No defaultNone added to legacy graphs and no new wire record/authority flag."},
        {"path": "src/trader_domain/market_quality.py", "bounded_delta": "Only if selected as home of closed raw/scratch copying: explicit finite snapshot/clone primitives for window/activity/RTT/hysteresis state, reusing current arithmetic/apply rules unchanged. Do not alter quality thresholds, warm-up/hold semantics or blanket-replace old live algorithms."},
        {"path": "src/trader/marketdata/session.py", "bounded_delta": "Only the explicitly reviewed original native invocation/routing and freezeable repair operands. Keep old diagnostic/injected publisher callers and event cadence semantics. Decide routing before an actual claim; a new method never called by the real owner is not runtime integration."}
    ],
    "read_only_dependency_paths_not_automatic_write_scope": [
        "src/trader/marketdata/loopmon.py", "src/trader/marketdata/universe.py",
        "src/trader/marketdata/book_sync.py", "src/trader/marketdata/resync.py",
        "src/trader/marketdata/candle_store.py", "src/trader/marketdata/supervisor.py",
        "src/trader/marketdata/link.py", "src/trader/marketdata/reconcile.py",
        "src/trader/risk/memory_store.py", "src/trader/risk/market_source.py",
        "src/trader_domain/clock.py", "src/trader_domain/clock_plan.py"
    ],
    "preservation_and_test_scope": {
        "old_modules": test_inventory,
        "preservation_rule": "All listed original tests/assertions stay meaningful. Existing legacy tests still exercise old path; any required fixture change needs precise AST/operand provenance. Counted functions are not collected parameterized cases or a new runtime PASS.",
        "especially_preserve": [
            "test_legacy_time_keeps_exact_signed_split_floor_not_new_corrected_arithmetic; test_actual_publisher_retains_original_m0_and_later_u_without_extra_observations; test_capture_does_not_read_clock_renew_age_or_synthesize_unknown; test_normal_market_tick_preserves_original_capture_instead_of_backfilling.",
            "test_actual_early_proof_request_is_not_rolled_back_by_reentrant_invalidation; test_failed_publication_preserves_previous_batch_without_hysteresis_rollback_claim; test_copy_failure_retains_latest_reentrant_legacy_publication_not_initial_pointer; test_failure_after_store_does_not_mislabel_completed_publication_unpublished. These remain legacy facts; do not weaken them to pretend new rollback was always present.",
            "Existing exact selected/reason/usable-set/expiry/floor/negative skew/interior-boundary clock-plan tests, owned clock source invalidation/probe/source-A-B-A/concurrent winner controls and native graph non-donation tests; no new clock algorithm or threshold justified by this plan."
        ],
        "new_focused_modules_if_claimed": [
            "tests/unit/marketdata/test_native_quality_publication.py (new producer/scratch/legacy coexistence)",
            "tests/unit/ctl/test_native_quality_time_wiring.py (new genuine original fixed owner + owned clock, donations/closures)",
            "tests/unit/marketdata/test_quality_publication.py (append exact legacy/time compatibility controls only if a real new edge is missing)",
            "tests/unit/clock/test_clock_plan.py (only a newly demonstrated arithmetic gap; default reuse existing controls)"
        ],
        "new_required_controls": [
            "Real fixed Binance bundle + actual writer/native MarketHub + actual owned clock sample installed via original probe path with local deterministic transport, then original fixed SystemClock bracket. No caller-created publication/snapshot/manual DTO used as provenance. Positive original invocation must publish exactly once.",
            "Ordered capture log proves last raw/hysteresis read before M0, U between M0/M1, evaluation reference M1. After freeze, make every live source getter fail/never-called; verify all evaluation uses captured values, including zero/None and original instrument keys.",
            "Freeze windows immediately before an existing exact age boundary, advance to M1 across minus1/exact/plus1. Recompute listing admission, activity decay, RTT/lag/loop, resync/reconnect, proof/candle/session freshness from frozen raw operands, not cached pre-M0 summaries.",
            "Unavailable/invalidated clock, empty samples, unstable selected/reason/required usable membership, reversed bracket and original exception identity remain unavailable. Explicit observation T and uncertainty retained; legacy floor differences/None and all old graph bytes unchanged.",
            "Modify original book/candle/link/proof/listing/policy/source/clock or reset/forget/resume predecessor during capture/evaluation/copy/finalization; include equal-value A-B-A, nested pass and real original clock invalidation/sample replacement. Actual later winner and accepted-history predecessor survive; stale attempt cannot commit scratch or relaunch itself.",
            "Clock/financial root replacement without quality.control replacement: demonstrate old legacy ASSOCIATED is insufficient for native acceptance. New native path must observe actual native STALE and discard its hysteresis/resume scratch.",
            "Aborted candidate after entering/clearing hold must not advance accepted good-since/pending history. Subsequent real pass must compute from last accepted predecessor. Genuine successful pass advances once; reset/forget/closed-source behavior keeps original quality rules.",
            "Proof already pending at freeze can affect that pass using original captured facts. Any proof request made later cannot donate pending/returned facts to the frozen pass; legacy immediate request behavior remains unchanged. Foreign callback/getter/descriptor is refused before invocation.",
            "Delayed computation/publication retains exact old M1/U/selected offset and no new read/probe; read/copy supplies no renewal/ENTRY. Symbols/global and accepted history form one native winner, never mixed from two passes."
        ],
        "validation_later_only": "After root claims/adopts exact bytes: meaningful focused Linux native positives/negative controls, precise legacy graph/byte/AST comparison, affected existing modules, then authoritative gate under unchanged known-debt ledger. Do not rerun accepted unchanged clock engines or current guard211 just for this proposal."
    },
    "real_design_choices_before_implementation": [
        {"choice": "Native producer invocation versus legacy routing", "recommendation": "Keep legacy run_pass exact and define an original fixed-owner private native route; select it explicitly through existing bridge/session composition, never via request DTO or default native=True. Root must settle whether first slice is producer-only or also actual session routing, and claim the exact session changes before source work."},
        {"choice": "Raw snapshot/copy ownership and finite bounds", "recommendation": "Prefer closed original native graph capture in the existing bridge plus small pure fixed-field scratch helpers. Reuse actual existing sample/entry/symbol bounds. Do not scatter new public snapshot protocols across every adapter. If six listed owners cannot capture a needed private operand safely, STOP and expand exact scope before editing its owner."},
        {"choice": "Accepted hysteresis/resume linearization", "recommendation": "Must name one actual native winner transition with final original history predecessor and actual source_pass PUBLISHED outcome. Preallocate scratch and keep final transition pure/no-callback. Do not use legacy ASSOCIATED, callbacks after store, a new business registry or public generation token as a substitute. Exact field placement and no-failure finalization need a dedicated cache design/peer review before implementation."},
        {"choice": "Early proof scheduling", "recommendation": "Native frozen evaluation may use only proof/pending facts already captured before M0. Schedule any new request outside/after that frozen evaluation; its result belongs to a later pass. Determine exact owner scheduling point and preserve legacy same-pass behavior. Do not mark this new pass proof_pending merely because a post-freeze request returnedTrue."},
        {"choice": "Time projection dependency and UTC consumers", "recommendation": "Document consumed projected components first. Use SELECTED_BRANCH_AND_USABLE_SET if the new retained/consumed evidence promises usable membership/counts, otherwise selected-branch dependency explicitly. Historical T=U+offset can be the declared observation convention for new candle/session checks, but never exact UTC(M1). If an intended consumer demands a current/interval-wide UTC predicate, it remains out of this slice until a real bound/check is designed; do not silently feed T into SymbolQuality.of as trusted judgment UTC."},
        {"choice": "Representation and compatibility", "recommendation": "Prefer one new structural time variant on the existing pass with exact-type copy dispatch, preserving every old field/value/None/byte. Existing public time graphs remain factual only. Keep frozenwire/MANIFEST/grants unchanged unless a separately reviewed compatibility requirement proves necessary."}
    ],
    "explicit_exclusions": [
        "No RiskEngine evaluate/recheck facade, native full69/effective18P/P01-P18 compiler, ENTRY/current validity, nonflat account/order/funding/liquidity/bracket producers, guard renewal, durable trading state, vault/mail/provider work.",
        "No restamp of old HOST_UTC_UNMAPPED listing times, old judgmentNone or legacy pass; no new timeout/threshold/limit/skip/ledger waiver; no host/current-offset fallback; no live getter or callback after freeze feeding its prior judgment.",
        "No arbitrary Python closure/class/private graph rewriting isolation claim. Native provenance remains existing fixed owners/original methods/private invocation/root lineage, never public object equality, False/ENDED or a DTO flag."
    ],
    "source_pins_read": {relative: relpin(relative) for relative in source_paths},
    "source_method_ast_anchors": anchors,
    "builder": pin(Path(__file__)),
}
out = HERE / "native-quality-prerequisite-scope-worker-01a16039-v1.json"
assert not out.exists()
out.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))
print(json.dumps({"path": str(out.relative_to(ROOT)), **pin(out), "status": report["status"],
                  "source_paths_pinned": len(source_paths), "test_modules_preserved": len(test_inventory),
                  "runtime_executed": False}, indent=2))
