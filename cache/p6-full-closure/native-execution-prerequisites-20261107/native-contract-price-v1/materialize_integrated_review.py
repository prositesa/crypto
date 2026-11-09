"""Materialize independent static review evidence; never import project modules."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = ROOT / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1"
W = ROOT / ".claude/worktrees/p5-native-contract-price"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

identities_path = Q / "INTEGRATED_REVIEW_INPUT_IDENTITIES.json"
identities = json.loads(identities_path.read_text(encoding="utf-8"))
if "unchanged" in identities["old_AST"]:
    identities["old_AST"]["unchanged_class_or_function_nodes"] = identities["old_AST"].pop("unchanged")
identities_path.write_text(json.dumps(identities, indent=2) + "\n", encoding="utf-8")
inputs = [
    Q / "ROOT_SOURCE_LEASE.json",
    Q / "ROOT_INGEST_COFACTOR.json",
    Q / "ROOT_CLOCK_BINDING_COFACTOR.json",
    Q / "HANDLER_TO_SOURCE_PREFLIGHT_E11.json",
    Q / "series-slot-remedy-v1/CURRENT_REVIEW_READY_E11.json",
    Q / "series-slot-remedy-v1/SOURCE_AND_TEST_PROOF_E11.json",
    Q / "series-slot-remedy-v1/FIXED_DELTA_INVERSE.json",
    Q / "series-slot-remedy-v1/PG_PRICE_SLOT_FFDB_RECEIPT.json",
    ROOT / ".cache/p5-design/PLAN.md",
    ROOT / "docs/spec/RULES-PRECEDENCE.md",
    identities_path,
]
report = {
    "grade": "OPEN1_SOURCE_ONLY",
    "reviewer": "/root/price_integrated_review, independent nonauthor",
    "utc": datetime.now(timezone.utc).isoformat(),
    "pr": "https://github.com/prositesa/crypto/pull/167",
    "pr_status_observed": {"state": "OPEN", "draft": True, "head": "dc75a5b43b395b678cd5497e48f80a4e54271786", "base_at_read": "b60d8b7e5b3450af3ddd4b43cd72ca0c4dfc21b3"},
    "base": "773b8c329743dedbcea861eb483c9149f09c4fe3",
    "source_head": "ffdb11a267e0905a844d4bf5b2753cc0ed4ca574",
    "carrier_head": "dc75a5b43b395b678cd5497e48f80a4e54271786",
    "carrier_delta": "docs/HANDOFF.md only; all eight production/test files working bytes match frozen source blobs and author proof hashes",
    "worktree": str(W),
    "source_and_test_identities": identities["source_files"],
    "inputs": [{"path": str(path), "sha256": digest(path)} for path in inputs],
    "review_method": "Read complete base-to-source diffs for seven production modules and whole 633-line test module, defining original helpers and upstream ingest/state/clock call sites. Independent git/blob/AST static identity comparison only. Saved 268 unchanged old function and 16 changed-node/field inverses and byte-exact clock prefix were read as inputs, not substituted for review. No imports, test execution, native, Docker, source edit or gate rerun.",
    "preparation_history": "The initial report was emitted at 06:39 UTC. Correcting its first location from 3074 to 3079 hit a report-writer-only KeyError on a previously renamed identity field before any report rewrite. The writer now preserves already-normalized identities on repeat; this preparation refusal is retained here. No product or test source changed. Lesson: report field migrations must be idempotent when evidence is updated.",
    "finding_count": 1,
    "findings": [{
        "id": "PRICE-IR-01",
        "severity": "Medium (P2)",
        "status": "OPEN",
        "title": "New contract-price context calls unguarded mutable clock aliases",
        "locations": [
            {"path": "src/trader/admin/ctl/market_source.py", "line": 3079, "symbol": "_make_contract_source_context.context", "role": "Calls captured original _native_bundle_values after checking only the defining paper_clock_binding namespace"},
            {"path": "src/trader/admin/ctl/market_source.py", "line": 2041, "symbol": "_native_bundle_values", "role": "Looks up is_native_paper_market_bundle and native_paper_market_bundle_values dynamically in this module namespace"},
            {"path": "src/trader/admin/ctl/market_source.py", "line": 2484, "symbol": "_nq_paper_bundle_current", "role": "The subsequently consumed original root context/current closure uses the same two unchecked aliases"},
            {"path": "tests/unit/service/test_native_paper_contract_prices.py", "line": 122, "symbol": "_closed_reader_controls", "role": "Mutates defining binding namespace wrapper exports only, leaving consumer alias replacements untested"}
        ],
        "cause": "The new context freezes the original helper function objects, their Code/globals identity and the binding module's four defining wrapper/current roles. Neither check constrains the values of market_source.is_native_paper_market_bundle or market_source.native_paper_market_bundle_values. Those aliases are the globals actually dispatched by _native_bundle_values and _nq_paper_bundle_current. Replacing either alias leaves every preceding check true while prices.latest on a genuine original owner calls the donor. Freezing helper Code does not freeze its dynamic global operands.",
        "static_reproduction": [
            "Use the genuine native owner from the current positive test; keep binding module and all original function Code/closures unchanged.",
            "Replace one of the two names in trader.admin.ctl.market_source with a counting donor that delegates to its saved original and returns the same valid result.",
            "Call prices.latest(BTC). _clock_binding and context metadata checks pass, then the donor executes via _native_bundle_values or _nq_paper_bundle_current. The delegated DATA can still produce a normal print.",
            "This trace is derived from the frozen source; no runtime execution was performed by this reviewer."
        ],
        "impact": "A changed callback can execute and supply apparently valid native clock/repository DATA at an explicitly closed call boundary. This violates the required before-call donor0/source provenance contract of the new reader even if the donor returns the genuine values.",
        "required_remedy": "Within the new context's finite pre-call guard, compare BOTH actual market_source namespace aliases to the defining original wrapper references already available in _CONTRACT_CLOCK_ROLES before invoking native_values/root_context/current. Alternatively use exact defining operations throughout this bounded path while ensuring no old helper/current call can dispatch those mutable aliases. Preserve every existing function body/ABI and all public/durable behavior; no new registration or authority is needed.",
        "required_controls": "Cover each alias replacement before first price consumer import and after real owner binding, require zero donor calls, and restore a successful genuine read after restoration. Extend the existing whole test/helpers; preserve original six cases and their oracles. Run only changed/new and concretely affected scope after the same review closes and current source qualification. Do not replay prior GREEN or claim native acceptance from this source review."
    }],
    "reviewed_without_other_blocking_source_findings": [
        "Actual ingress ephemeral same decoded event/Receipt/frame/IngestSource join, original handler and serving name/generation/frame sequence checks, original source operation stage/claim/CAS.",
        "Forming raw close remains only explicit scalar PRICE; accepted closed histories, aggregation, ATR/decision inputs and recheck fences remain distinct. Original stage rejects non-increasing raw event/receipt chronology; naked event/Receipt cannot issue a CAS witness.",
        "One explicit scalar-only SERIES branch reuses existing immutable closed history through defining original slots. No new SQL/history serialization or history deep clone per raw price tick is introduced.",
        "Reader uses original native Clock/Source/Hub/Repository lifetime and same constructor issuance. Post-CAS scalar identity/body and CANDLE_BINDING stamp protect copied scalar, mutated counter, changed class property and handler ABA. Own reader copy/unissued/closed/reconstruction controls remain strict.",
        "Defining clock private wrapper/current Code, globals and closure metadata is frozen before consumer import; five current fresh-import controls cover those defining bindings. The finding concerns the separate module aliases still dispatched by old helper bodies.",
        "Whole new test uses one actual GR1/native PaperClock/SystemClock/source/HTTP-WS lifecycle with 1500 closed bars plus five fresh native interpreter cases. External peer contributes DATA only; original 4s age/future refusal and financial/physical no-effect witnesses remain. Actual test execution is still required.",
        "Original public/durable nonnative candle path is gated away from native-only scalar completion. Original clock file prefix remains byte exact; saved old-node inverses are preserved."
    ],
    "existing_results_reused": "Author's source static checks and exact ffdb current pregate GREEN171/CLEAN are read as existing evidence only. This review ran none of them and upgrades no gate.",
    "native": "ALL6_UNRUN",
    "open_separate_acceptance": ["Remedy PRICE-IR-01 and SAME reviewer follow-up", "Changed-source statics/current pregate", "Actual native six and changed controls plus affected original architecture/callees", "Current coherent full gates and integration", "Actual economic PAPER/SYSTEM/LEVERAGE/default prerequisites", "Independent union review and verified merges", "Required release/deployment/final Phase5/6 acceptance"],
    "no_new_defect_from": "Phase9 AAL, SYSTEM/default/economic/release/full-phase items were not demanded as new defects in this bounded PR.",
    "next_owner": "E11 author exact remedy under Root's lease, then this SAME review is resumed; Root retains native and merge queue."
}
target = Q / "INTEGRATED_REVIEW_FFDB_OPEN1_SOURCE_ONLY.json"
target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(target), "sha256": digest(target), "utc": report["utc"], "grade": report["grade"], "identities_sha256": digest(identities_path)}, indent=2))
