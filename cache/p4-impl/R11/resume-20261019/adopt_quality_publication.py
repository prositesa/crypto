"""Root adoption of the narrow actual legacy producer binding after claim4ac sync."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
expected = {
    "quality-publication-api.json": "21388cc3401e94d8fda029c4e30a2ee8e5971cec14567a49334a409d20a5e630",
    "quality-publication-api.md": "bd2b6d1ad0a8df2d5f0174d0647784bbfdc271f89a3a91126083835dd26276d5",
    "quality-publication-history/reviewed-5b96897b/quality-publication-api.json": "5b96897bdb20ef86cd5b7a0a1d85cf4c60e2db3c512d4b40f1b36e9119add6de",
    "quality-publication-history/reviewed-5b96897b/quality-publication-api.md": "ef689a71161a08647d156b98619674f8c5df4850e80b343508af0581cfadc3aa",
}
for name, digest in expected.items():
    assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest, name
proposal = json.loads((HERE / "quality-publication-api.json").read_bytes())
pins = {}
for name, pin in proposal["source_pins"].items():
    raw = (ROOT / name).read_bytes()
    assert len(raw) == pin["bytes"] and hashlib.sha256(raw).hexdigest() == pin["sha256"], name
    pins[name] = pin["sha256"]
assert len(pins) == 14
for stem in ("publisher", "state"):
    name = f"src/trader/marketdata/{stem}.py"
    with (HERE / f"quality-publication-history/{stem}-before-{pins[name][:8]}.py").open("xb") as stream:
        stream.write((ROOT / name).read_bytes())
old_tests = {}
for stem in ("test_publisher", "test_view", "test_state_listing", "test_state_unproven",
             "test_state_tops", "test_state_marks", "test_state_books"):
    name = f"tests/unit/marketdata/{stem}.py"
    old_tests[name] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
for name in ("src/trader_domain/quality_publication.py", "tests/unit/marketdata/test_quality_publication.py"):
    assert not (ROOT / name).exists(), name
result = {
    "utc": datetime.now(UTC).isoformat(),
    "decision": "ADOPT_ACTUAL_LEGACY_STRUCTURAL_QUALITY_BATCH_ONLY",
    "claim": "4ac102e6 committed and normal sync complete: main pushed, state up6/conflicts0, router reachable5drift, before product coding",
    "proposal_pins": expected,
    "all14_current_source_design_pins_exact_before_code": pins,
    "old7_test_modules_frozen_before_code": old_tests,
    "root_read": "Full15858B reentrant JSON draft; complete9040B MD; full final pin/edge note delta; full amended types/MD diff. All14 source pins independently exact.",
    "independent_read": "venues_review full5b968/ef689 finiteAPI cleared in direct root message; exact as_of-vs-since and original estimate/globalclock association refinements adopted explicitly.",
    "ownership": {
        "router_tests": ["src/trader_domain/quality_publication.py", "src/trader/marketdata/publisher.py", "src/trader/marketdata/state.py"],
        "recorder_review": ["tests/unit/marketdata/test_quality_publication.py"],
        "venues_review": "read/cache independent; no product/runtime",
        "root": "integration/HANDOFF/SAME existing Claude memory/Git/sync/focused evidence",
    },
    "requirements": [
        "Preserve original run_pass mono/estimate/host call order/count and split floors; judgment_utc_ns ALWAYS None, no corrected UTC reconstruction or new evaluator/native reads",
        "Actual full producing rows including EXCLUDED/LISTING_UNKNOWN, original snapshot/record/admission/requirements/SHOWN inputs/provisional/final/global retained in original order",
        "Strict complete native original graphs before any default repair/model normalization; missing optional default field and book_judged must fail; preserve Decimal encodings and nullable times",
        "Actual aggregate_symbol provisional/final and aggregate_global complete comparisons; bind global.clock_state to original estimate.state or None. ONLY Symbol/Global as_of=M0; preserve older/None InputVerdict.since and receipt times",
        "Separate detached private and legacy graphs, fresh detached outward captures, one complete private publication pointer, no caller flags/hash authority",
        "Private writer captures actual control beforeM0; all copies/validation/two fresh-control candidate shells BEFORE final predecessor identity compare and one selected pointer swap",
        "Any valid disconnect includingempty/unrelated, invalidate_all, actuallistingchange/add/remove, directlegacy/nestedpass publication changes actual identity; ABA cannot restore it",
        "Changed predecessor preserves legacy successful pass outputs with provenanceNone and explicit INVALIDATED_DURING_PASS; no resurrected complete provenance; ordinaryticks/equalrecordrefresh do not renew qualitytime",
        "Directlegacy publish stays legalpartial/unknown with provenanceNone; legacyfallback UNKNOWN neverrenewbatch; newcapture readsnoclock",
        "No hysteresis/request/window rollback/pureprepare or thread safety/sourceowner/ENTRY claim; actual before/afterstore failure boundaries remain explicit",
        "Statics allowed after adoption; no runtime until root+peer complete source/test review and external pin freeze",
    ],
    "verification_plan": "FIRST focusedWindows newtest+unchangedpublisher/view/all5state modules; Linuxsame+3exactarchitecture,917canonical inputs/12externalpins/actualorigins/rawownedcontainer. No repeatclock/StageA/cash.",
    "not_implemented": "SAMErepositorysourceowner/rootmutex/allwriterhooks/ownedClockSyncinstall/neworiginalcorrectedqualityUTC/commonvirtualledger/completecollector69including18P/initialupperBarClockStageA/engine/recheck/lifecycle/durability/fullR11gate+mutations",
    "source_owner_or_entry_authority": False,
    "phase_acceptance": False,
}
out = HERE / "quality-publication-root-adoption.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "inputs": len(pins)}))
