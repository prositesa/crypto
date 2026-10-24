"""Offline APIr1 source/provenance audit. Never imports project modules."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parents[1] / "linux-archives/P4-H4-041-BOUNDARY/source"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def functions(text):
    result = {}
    def walk(body, prefix=""):
        for item in body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result[prefix + item.name] = item
            elif isinstance(item, ast.ClassDef):
                walk(item.body, prefix + item.name + ".")
    walk(ast.parse(text).body)
    return result


receipt = json.loads((ROOT / "receipt.json").read_text(encoding="utf-8"))
assert sha(ROOT / "receipt.json") == "a12032db6b89c53d7e48b5511f27107067c96bea4195752f1012d4f534686e39"
pins = {}
for relative, expected in receipt["pins"].items():
    path = ROOT / relative
    assert sha(path) == expected, relative
    oldpath = BASE / relative
    old = functions(oldpath.read_text(encoding="utf-8")) if oldpath.exists() else {}
    new = functions(path.read_text(encoding="utf-8"))
    unchanged, changed, added = [], [], []
    for name, node in new.items():
        if name not in old:
            added.append({"name": name, "line": node.lineno})
        elif ast.dump(node, include_attributes=False) == ast.dump(old[name], include_attributes=False):
            unchanged.append(name)
        else:
            changed.append({"name": name, "line": node.lineno})
    pins[relative] = {"sha256": expected, "baseline_sha256": sha(oldpath) if oldpath.exists() else None,
                      "unchanged_function_asts": unchanged, "changed_function_asts": changed, "new_functions": added}

findings = [
    {"id": "KR12-R1-FLOW-PURPOSE", "severity": "high", "status": "AUTHOR_ACKNOWLEDGED_REPAIR_PENDING_AUTHORITY_RESOLUTION",
     "source": ["src/trader/risk/settlement.py:99", "src/trader/risk/settlement.py:165", "src/trader_domain/risk_aggregate.py:293"],
     "cause": "flow_amounts values the aggregate flow at worst-case approval equity, then observe books it into the p_last trip NAV ledger. Native ledger.flow updates both R and units by that one amount.",
     "example": "At stale p_last=1 and b=.02, a pure USD100 deposit raises trip E by100 but R/units by98.03921568. Trip NAV and the stored R-E therefore move without PnL.",
     "authority": [".cache/kr-design/PLAN.md:415-418", ".cache/kr-design/PLAN.md:1553-1558", ".cache/kr-design/PLAN.md:1570", ".cache/p4-design/PLAN.md:1869-1872", "src/trader_domain/settlement.py:275-310"],
     "authority_caveat": "KR12 explicitly names FxRole FLOW/EQUITY for fixed booked R, while limiting worst-case valuation to approval/new-risk headroom and requiring p_last/par trips plus UNKNOWN flow neutrality. Do not silently substitute p_last R or redefine KR1 FLOW.",
     "root_dual_flow_proposal_math": "R+=reference_flow(worst-case), units+=unit_flow(p_last)/NAV preserves approval-projection R-E and trip NAV independently, with no old-R revaluation. It does NOT preserve literal stored NavLedger.reference_capital-NavLedger.equity when these flows differ. A precise typed/audited per-purpose contract and scoped properties are required before acceptance; unchanged same-flow behavior must remain exact.",
     "needed_controls": ["stale USD deposit and withdrawal", "USDT collateral flow", "replayed id books R/units once", "FX movement is never a flow", "same-argument legacy flow invariants", "separate approval R-E and stored trip-equity invariants"]},
    {"id": "KR12-R1-NEGATIVE-TRIP", "severity": "high", "status": "AUTHOR_ACKNOWLEDGED_REPAIR_PENDING",
     "source": ["src/trader_domain/risk_inputs.py:945", "src/trader_domain/risk_aggregate.py:293", "src/trader_domain/risk_aggregate.py:441", "src/trader/risk/settlement.py:165"],
     "cause": "SettlementPool permits signed margin_equity. aggregate_valuation first constructs nonnegative VenueStanding sizing equity; negative fresh Kraken equity raises before the driver can clamp the final trip observation and publish TOTAL_LOSS.",
     "needed_controls": ["fresh collateral100/margin-1", "negative Kraken contribution with another venue positive", "signed sum before final ledger clamp", "entry refusal remains fail-closed"]},
    {"id": "KR12-R1-RAW-STATE-FRESHNESS", "severity": "high", "status": "AUTHOR_ACKNOWLEDGED_REPAIR_PENDING",
     "source": ["src/trader_domain/risk_verify.py:716", "src/trader_domain/risk_aggregate.py:462"],
     "cause": "Raw stale-FX total-loss headroom verifier checks account age/reconciliation but omits venue-state missing/UNKNOWN/age checks used by producer venue_standings. A forged approval can include that excluded account only in the mandatory threshold gate.",
     "example": "R800/floor480, candidate USDT292+KrUSD190/1.02=478.27 must block. Another age-fresh/reconciled account100 with UNKNOWN venue state raises only raw threshold equity to578.27. A small candidate may satisfy independent portfolio caps on478.27, so those caps do not close the threshold bypass.",
     "needed_controls": ["forged approval with UNKNOWN other venue", "missing/stale other venue activation", "native coin index valuation rather than stable-only refusal"]},
    {"id": "KR12-R1-PARTIAL-OBSERVATION", "severity": "high", "status": "SENT_TO_AUTHOR_REPAIR_PENDING",
     "source": ["src/trader/risk/settlement.py:165", "src/trader_domain/risk_state.py:433", "src/trader_domain/risk_state.py:789", "src/trader_domain/risk_state.py:835"],
     "cause": "SettlementDriver supplies only equity/flow/estimated to evaluate_trips. Defaults data_bad/no_brain/exchange_fault=False, positions_open=False and reconciled=True become fabricated clean/flat facts. Existing transient conditions can be cleared and automatic resume progressed by a settlement-only observation despite actual operating faults/open positions.",
     "needed_controls": ["existing exchange/AI/outage trip stays held while source condition fails", "open positions and unreconciled source are retained", "narrow settlement observation cannot authorize unrelated resume"]},
    {"id": "KR12-R1-LEGACY-WIRING", "severity": "compatibility", "status": "WIRING_DEPENDENT_CONCERN_NOT_PROVED_PRODUCTION_REGRESSION",
     "source": ["src/trader/risk/inputs.py:1329", "src/trader/risk/inputs.py:1803", "src/trader_domain/risk_evaluate.py:424"],
     "cause": "Default None extensions preserve old absence serialization, but configured global settlement port/terms are copied and policy-hashed even on a book with no Kraken/USD pool. Native wiring must scope irrelevant facts or otherwise prove the required old-venue byte identity.",
     "needed_controls": ["configured public FX reader/terms plus Kraken absent, exact legacy packet/verdict hash comparison"]}
]
review = {
    "status": "BOUNDED_STATIC_REVIEW_COMPLETE_CONCRETE_FINDINGS_UNACCEPTED_DRAFT",
    "snapshot_receipt_sha256": sha(ROOT / "receipt.json"), "snapshot_claim": receipt["claim"],
    "source_pins": pins, "findings": findings,
    "positive_source_observations": [
        "Typed collateral totals bind to original Kraken USD pool wallet/margin balances and timestamp; collateral rows retain live haircut; zero quantity/value pairing avoids division by zero.",
        "Component conversion leaves haircut-adjusted USDT quantity unconverted and applies adverse signed residual rounding; exposure conversion leaves nonKraken row identities untouched.",
        "Independent verifier implements FX factors and basis hysteresis with Fraction rather than importing producer aggregate/evaluator helpers.",
        "Existing memory-store commit_state_events performs stamp/root CAS, audit-before-swap, full state/event validation; driver notices occur only after actual StateEventsCommitted and mail failure does not roll back the publication.",
        "New None fields use absence serialization. Policy hash extension is conditional on configured settlement fields; runtime old-byte preservation has not been established."
    ],
    "not_claimed": ["tests", "project imports", "native execution", "mutation kills", "repair acceptance", "complete KR12", "old-venue runtime byte identity"],
    "active_source_edited": False,
}
output = Path(__file__).parent / "review.json"
output.write_text(json.dumps(review, ensure_ascii=False, indent=2)+"\n", encoding="utf-8", newline="\n")
print(json.dumps({"path": str(output), "sha256": sha(output), "snapshot_pins": len(pins), "findings":len(findings)}))
