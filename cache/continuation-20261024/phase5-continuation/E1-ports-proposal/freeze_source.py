"""Freeze owned E1 bytes and static evidence without importing or executing them."""
import ast
import copy
import hashlib
import json
from pathlib import Path

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-p5-e1-vocabulary"
HERE=Path(__file__).resolve().parent
OUT=HERE/"final"
OUT.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
files=["src/trader_domain/venue_models.py","src/trader_domain/venue_ports.py","tests/unit/execution/test_venue_models.py","tests/unit/execution/test_venue_ports.py"]
pre=json.loads((HERE/"source-preimages.json").read_text())
for rel,pin in pre["stable_dependency_pins"].items():
    assert sha(WT/rel)==pin,rel
pins={}
trees={}
for rel in files:
    raw=(WT/rel).read_bytes()
    trees[rel]=ast.parse(raw,filename=rel)
    target=OUT/"source"/rel
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(raw)
    pins[rel]={"sha256":sha(target),"bytes":len(raw)}

r2=json.loads((HERE/"static-r2/receipt.json").read_text())
r3=json.loads((HERE/"static-r3-test-only/receipt.json").read_text())
assert r2["status"]=="STATIC_PASS" and r3["status"]=="PASS"
assert r3["source_after"]==pins[files[2]]["sha256"]
assert all(pins[rel]["sha256"]==r2["after"][rel] for rel in (files[1],files[3]))
current=(WT/files[0]).read_bytes()
new=(b"    ``exch_code`` is the legacy stable catalogue reason view, including NTC gate\n"
     b"    statuses. The native integer stays in outcome.exchange_code; string native\n"
     b"    codes have separate metadata.\n")
old=(b"    ``exch_code`` is the legacy stable EXCH reason view. The old native integer\n"
     b"    stays in outcome.exchange_code; string native codes have separate metadata.\n")
assert current.count(new)==1
previous=current.replace(new,old)
assert hashlib.sha256(previous).hexdigest()==r2["after"][files[0]]
def without_docs(node):
    node=copy.deepcopy(node)
    for child in ast.walk(node):
        if isinstance(child,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            if child.body and isinstance(child.body[0],ast.Expr) and isinstance(child.body[0].value,ast.Constant) and isinstance(child.body[0].value.value,str):
                child.body.pop(0)
    return ast.dump(node,include_attributes=False)
assert without_docs(ast.parse(previous))==without_docs(ast.parse(current))

def cases(expr):
    if isinstance(expr,(ast.List,ast.Tuple,ast.Set)):
        return len(expr.elts)
    if isinstance(expr,ast.Call) and isinstance(expr.func,ast.Name):
        if expr.func.id=="tuple" and isinstance(expr.args[0],ast.Name):
            return {"ContractVenue":5,"RiskBook":4,"OutcomeClass":8}[expr.args[0].id]
        if expr.func.id=="sorted":
            item=expr.args[0]
            if isinstance(item,ast.Name) and item.id=="READS": return 18
            if isinstance(item,ast.Call) and isinstance(item.func,ast.Attribute) and isinstance(item.func.value,ast.Name) and item.func.value.id=="WRITES": return 7
    raise AssertionError(ast.dump(expr))

inventory=[]
for rel in files[2:]:
    for node in trees[rel].body:
        if not isinstance(node,ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        count=1
        for deco in node.decorator_list:
            if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=="parametrize":
                count*=cases(deco.args[1])
        inventory.append({"selector":rel+"::"+node.name,"static_expected_cases":count})

dependencies={p:sha(WT/p) for p in [
    "src/trader_domain/outcomes.py","src/trader_domain/risk_codes.py",
    "tests/architecture/rules/exec_static.py","src/trader_domain/exec_ids.py",
    "src/trader_domain/exchange_models.py","src/trader_domain/guard_wire.py",
]}
assert dependencies["src/trader_domain/outcomes.py"]=="a718b650aead56222fa16acbd3b8de0b9c8d62c8f1e519bde9ed0486ae104333"
assert dependencies["src/trader_domain/risk_codes.py"]=="0d8cd710af0148e2caa97f0eadf5556fc89aef1cea53dd0fcee7c6e9a89c8c4d"
selection={"status":"PREPARED_NOT_EXECUTED","selectors":files[2:],"static_expected_cases":sum(row["static_expected_cases"] for row in inventory),"named_inventory":inventory,"functional_runs":0,"scope":"Only two NEW model/port modules; retain old IDs94 and native write426/2x10000 without replay."}
(OUT/"native-selection.json").write_text(json.dumps(selection,indent=2,sort_keys=True)+"\n")
receipt={
    "status":"FROZEN_SOURCE4_SCOPED_STATIC_PASS_NATIVE_PENDING",
    "owner":"/root/kr4_review",
    "worktree":str(WT),"root_reported_committed_base":"2c902aff3adfaa2f4f346e1393456c8a1aeec78b",
    "claim":"7a2d2e25f4b3a4bf9fbed6479fe756116bc87866","sync":"71470 EXIT0/up9/down0/conflicts0",
    "owned_pins":pins,"preimages":{"path":str(HERE/"source-preimages.json"),"sha256":sha(HERE/"source-preimages.json")},
    "dependency_pins":dependencies,
    "static":{"all4":{"path":str(HERE/"static-r2/receipt.json"),"sha256":sha(HERE/"static-r2/receipt.json")},
              "final_test_only_PAPER_fixture_correction":{"path":str(HERE/"static-r3-test-only/receipt.json"),"sha256":sha(HERE/"static-r3-test-only/receipt.json")},
              "final_model_doc_only":{"old_hash_matches_r2":True,"all_non_doc_AST_exact":True,"ruff_exit":0,"format_check_exit":0,"tool_outputs":["All checks passed!","1 file already formatted"]},
              "original_r1_red_retained":{"path":str(HERE/"static-r1/receipt.json"),"sha256":sha(HERE/"static-r1/receipt.json"),"meaning":"Initial routine style/type diagnostics; not a functional regression or causal RED proof."}},
    "native_selection":{"path":str(OUT/"native-selection.json"),"sha256":sha(OUT/"native-selection.json"),"static_expected_cases":selection["static_expected_cases"]},
    "contracts":[
        "Existing ContractVenue/VenueId/RiskBook/InstrumentKey/QuantityUnit and request/read enums retained by identity; no FAPI/DAPI duplicate enum.",
        "Frozen closed strict Decimal requests; explicit STP, price, TIF and None fields; detached identity/envelope; guard roles not core-mintable; no native params/header/endpoint escape.",
        "Native snapshots preserve string IDs, signed money, None unknowns, ownership and timestamps; native ApiTradingStatus and BracketTable are reused and detached, not replaced by symbol status or instrument-filter listings.",
        "Result keeps original ClassifiedOutcome ABI and frozen write subtype metadata. exch_code is readonly RiskCode|None, including NTC statuses; native integer stays outcome.exchange_code and native_code is separate strict consistent int|string metadata. No classifier duplication or ACCEPTED promotion.",
        "Exact18 read/7 token-first write protocols, explicit caller deadlines, no transport/clock/signing/runtime implementation. Native E0 scanner tests true dispatcher-only token construction.",
        "Capability defaults remain UNVERIFIED/UNPROVEN/False/None; no dead-man switch or evidence-free GTD/account readiness."
    ],
    "formal_acceptance_debt":["Actual native model/port cases pending ROOT immutable checkpoint.","Only VenueEvents.events()->AsyncIterator[UserEvent] remains explicitly absent until genuine E3 types; no Any/empty Protocol/forward import.","Final E1/integration authoritative gate remains required; no runtime/adaptor or full Phase5 completion claim."],
    "execution":{"project_imports":0,"pytest":0,"native":0,"providers":0,"Git_or_docs_edits":0},
    "freeze":"No further source edits pending ROOT review/native evidence."
}
(OUT/"source-ready.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
print(json.dumps({"source_ready":str(OUT/"source-ready.json"),"sha256":sha(OUT/"source-ready.json"),"owned_pins":pins,"static_expected_cases":selection["static_expected_cases"]},indent=2))
