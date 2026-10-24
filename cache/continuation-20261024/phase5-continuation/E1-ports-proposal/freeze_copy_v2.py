"""Preserve v1 and seal only the authorized typed-copy correction, no execution."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-p5-e1-vocabulary"
HERE=Path(__file__).resolve().parent
old_root=HERE/"final"
out=HERE/"final-v2"
out.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
previous=json.loads((old_root/"source-ready.json").read_text())
changed={"src/trader_domain/venue_models.py":"_copy_snapshot", "tests/unit/execution/test_venue_models.py":"test_order_and_algo_snapshots_preserve_native_string_ids_and_unknown_states"}
pins={}
delta={}
patch=[]
for rel,old_item in previous["owned_pins"].items():
    old=(old_root/"source"/rel).read_text(encoding="utf-8")
    new=(WT/rel).read_text(encoding="utf-8")
    target=out/"source"/rel
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes((WT/rel).read_bytes())
    pins[rel]={"sha256":sha(target),"bytes":target.stat().st_size}
    if rel not in changed:
        assert pins[rel]["sha256"]==old_item["sha256"]
        continue
    old_tree,new_tree=ast.parse(old),ast.parse(new)
    name=changed[rel]
    old_fn=next(n for n in old_tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    new_fn=next(n for n in new_tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    replaced=copy.deepcopy(new_tree)
    index=next(i for i,n in enumerate(replaced.body) if isinstance(n,ast.FunctionDef) and n.name==name)
    replaced.body[index]=copy.deepcopy(old_fn)
    assert ast.dump(replaced,include_attributes=False)==ast.dump(old_tree,include_attributes=False)
    old_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(old_tree) if isinstance(n,ast.Assert)]
    new_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(new_tree) if isinstance(n,ast.Assert)]
    assert old_asserts==new_asserts
    delta[rel]={"only_changed_function":name,"all_other_AST_exact":True,"all_assertion_ASTs_exact":True,"assertion_count":len(old_asserts),"before":old_item["sha256"],"after":pins[rel]["sha256"]}
    patch.extend(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile="a/"+rel,tofile="b/"+rel))
(out/"copy-boundary.patch").write_text("".join(patch),encoding="utf-8",newline="\n")
(out/"AST-delta.json").write_text(json.dumps(delta,indent=2,sort_keys=True)+"\n")
static_path=HERE/"static-r4-copy-boundary/receipt.json"
static=json.loads(static_path.read_text())
assert static["status"]=="STATIC_PASS"
assert all(static["after"][rel]==pins[rel]["sha256"] for rel in changed)
selection=json.loads((old_root/"native-selection.json").read_text())
assert selection["static_expected_cases"]==132
(out/"native-selection.json").write_text(json.dumps(selection,indent=2,sort_keys=True)+"\n")
receipt={
    "status":"FROZEN_V2_TYPED_COPY_STATIC_PASS_FIRST_NATIVE132_PENDING",
    "owner":"/root/kr4_review","root_authorization":"After static installed-library concern852d7d66, ROOT released only venue_models.py/test_venue_models.py for typed raw-field copy; no fake RED/native pre-check.",
    "owned_pins":pins,
    "original_freeze":{"path":str(old_root/"source-ready.json"),"sha256":sha(old_root/"source-ready.json"),"retained_unchanged":True},
    "static_concern":{"path":str(HERE/"snapshot-copy-static-concern.json"),"sha256":sha(HERE/"snapshot-copy-static-concern.json"),"not_runtime_RED":True},
    "patch":{"path":str(out/"copy-boundary.patch"),"sha256":sha(out/"copy-boundary.patch")},
    "AST_delta":{"path":str(out/"AST-delta.json"),"sha256":sha(out/"AST-delta.json"),"summary":delta},
    "static_changed2":{"path":str(static_path),"sha256":sha(static_path),"ruff":0,"format":0,"mypy":0},
    "retained_other2_static":{"path":str(HERE/"static-r2/receipt.json"),"sha256":sha(HERE/"static-r2/receipt.json"),"pins_byte_exact":True},
    "native_selection":{"path":str(out/"native-selection.json"),"sha256":sha(out/"native-selection.json"),"static_expected_cases":132,"assertions_preserved":True,"cases_added":0},
    "change":"Revalidate only declared raw snapshot field values, preserving native InstrumentKey input type before existing strict/detach validators; the intended quantity-negative test uses native typed fields too. No relaxed strict mode, key coercion, or assertion removal.",
    "retained_contracts":"All four public schemas, protocols, typed result semantics and original132 assertion bodies unchanged; only one copy helper and one test input construction differ. Prior MV peer0737 API review retained except this explicit narrow correction; ROOT peer/native proof pending.",
    "execution":{"production_or_pydantic_imports":0,"pytest":0,"native":0,"Git_or_docs_edits":0},
    "acceptance":False,"formal_debt":"First native132, explicit E3 UserEvent/Events member and final E1/integration gate remain."
}
(out/"source-ready.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
print(json.dumps({"receipt":str(out/"source-ready.json"),"sha256":sha(out/"source-ready.json"),"patch_sha256":sha(out/"copy-boundary.patch"),"owned_pins":pins},indent=2))
