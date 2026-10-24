"""Freeze released event sources and a static-only native selection, no imports/tests."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"
OUT = ROOT / ".cache/continuation-20261024/phase5-continuation/E1-user-events-implementation"
FILES = ("src/trader_domain/user_events.py", "tests/unit/execution/test_user_events.py")
PROPOSAL = OUT.parent / "E1-user-events-proposal/ownership-abi-proposal.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(path: Path, value: object) -> str:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return sha(path.read_bytes())


sources = {p: (WT / p).read_bytes() for p in FILES}
trees = {p: ast.parse(data.decode("utf-8")) for p, data in sources.items()}
tests = trees[FILES[1]]
cases = []
for node in tests.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
        continue
    count = 1
    dimensions = []
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != "parametrize":
            continue
        values = decorator.args[1]
        if isinstance(values, (ast.List, ast.Tuple)):
            dimension = len(values.elts)
        elif isinstance(values, ast.Name) and values.id == "EVENTS":
            dimension = 8
        elif isinstance(values, ast.Call) and ast.unparse(values) == "tuple(ue.StreamStateCause)":
            dimension = 5
        else:
            raise ValueError(f"Uncounted parameter source: {ast.dump(values)}")
        count *= dimension
        dimensions.append(dimension)
    cases.append({"node": FILES[1] + "::" + node.name, "param_dimensions": dimensions, "static_expected_cases": count})
selection = {
    "selectors": [FILES[1]], "static_expected_cases": sum(r["static_expected_cases"] for r in cases),
    "static_named_tests": len(cases), "case_accounting": cases,
    "execution_policy": "ROOT checkpoint/archive first; unchanged run_pinned_linux.py, only this new unit module. Record actual native collection/results/origins/full-source pins. No earlier IDs94/models132/outcomes/property cohort replay.",
    "hypothesis": "No property tests introduced here; no new thorough count claim.",
    "executed": False,
}
selection_pin = write(OUT / "native-selection.json", selection)
for path, data in sources.items():
    destination = OUT / "source" / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
dependencies = {p: sha((WT / p).read_bytes()) for p in (
    "src/trader_domain/venue_models.py", "src/trader_domain/venue_ports.py",
    "src/trader_domain/exchange_models.py", "src/trader_domain/stream_seam.py",
    "src/trader_domain/venues.py", "src/trader_domain/contract_family.py",
)}
producer = trees[FILES[0]]
public_classes = [n.name for n in producer.body if isinstance(n, ast.ClassDef) and not n.name.startswith("_")]
statics = OUT / "static-r2/receipt.json"
static_data = json.loads(statics.read_text(encoding="utf-8"))
receipt = {
    "status": "FROZEN_TWO_NEW_EVENT_PATHS_STATIC_PASS_FIRST_NATIVE_PENDING",
    "owner": "/root/mv14c_review", "worktree": str(WT),
    "claim": "da812693acaffc5bcca7988d0b088d1bc0fbd43c",
    "release": "manual sync68147 EXIT0/up20/down0/conflicts0; canonical8a8fca15",
    "preimages": {p: {"existed": False, "evidence": "Both Test-Path reads returned False immediately before source edits in release turn."} for p in FILES},
    "proposal": {"path": str(PROPOSAL), "sha256": sha(PROPOSAL.read_bytes())},
    "owned_pins": {p: {"bytes": len(data), "sha256": sha(data)} for p, data in sources.items()},
    "snapshot": str(OUT / "source"), "direct_dependency_pins": dependencies,
    "public_record_classes_and_local_cause_enum": public_classes,
    "strict_eight_variants": ["OrderEvent", "AlgoEvent", "AccountEvent", "ConfigEvent", "MarginCallEvent", "TradeLiteHint", "ListenKeyExpired", "StreamState"],
    "static": {"receipt": str(statics), "sha256": sha(statics.read_bytes()), "status": static_data["status"], "ruff": 0, "format": 0, "strict_mypy": 0, "initial_static_failures_preserved": str(OUT / "static-r1/receipt.json")},
    "native_selection": {"path": str(OUT / "native-selection.json"), "sha256": selection_pin, "static_expected_cases": selection["static_expected_cases"], "actual_executions": 0},
    "implementation": [
        "Required explicit native E/T nullable times and actual receiver stamps; no defaults, clock read or ordering invention.",
        "Frozen/closed/strict discriminated eight-variant union. Existing enums/scalars/scope/keys reused; tuple partial updates preserve None versus empty and signed native amounts.",
        "Raw declared fields and native InstrumentKey remain native input types; inherited revalidate_instances always and key/CloseInfo validators detach nested objects, without serializing keys through strict dataclass input.",
        "Order normal store versus algo/child identifiers and own trade T remain distinct. Unknown enum plus raw text retained; provisional commission has no booking meaning.",
        "Margin call/expiry are scoped notifications; TradeLiteHint has no cumulative/fill authority; local StreamState cannot carry native E/T or reconciliation state.",
        "No normalize_event stub, Any field, raw frame/body, credential, backend, transport, reconciliation, journal or financial write.",
    ],
    "native_evidence_and_definition_debt": [
        "Documentation-shaped field vectors are not live captures. UM commission per-fill/cumulative interpretation remains F20a unverified; CM algo/TradeLite delivery not asserted.",
        "Config ai.j decoding/requiredness and margin-call financial schema remain deferred to genuine normalizer/native evidence; no guessed detail fields.",
        "VenueEvents port not edited by this owner; add a real def events()->AsyncIterator[UserEvent] only under its separate claim after this union is frozen.",
        "Scope metadata integration: source.py regex inspection shows mandatory ListenKeyExpired/its kind literal will require precise type-only SCOPE-STREAM ownership and guard. No scanner run or grant added under this two-file claim.",
    ],
    "scope_metadata_expected_unique_details_from_read_only_regex_source": ["identifier ListenKeyExpired", "literal 'ListenKeyExpired'", "literal 'listenKeyExpired'"],
    "actions": {"tests": 0, "native": 0, "project_imports": 0, "Git": 0, "docs": 0, "other_source_paths_edited": 0},
    "acceptance": False,
    "exact_NEXT": "ROOT record current Now/row/summary and checkpoint these two pins; independently review source and run only the new module via immutable native archive once. Separately claim precise type-only scope metadata and actual VenueEvents iterator; E3 normalize/reconciliation/E9/full E1 remain explicit.",
}
pin = write(OUT / "source-ready.json", receipt)
print(json.dumps({"source_ready": str(OUT / "source-ready.json"), "sha256": pin, "owned_pins": receipt["owned_pins"], "static_expected_cases": selection["static_expected_cases"], "static_named_tests": len(cases), "static_status": static_data["status"]}))
