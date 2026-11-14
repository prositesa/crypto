"""Metadata-only exact R4 proof/freeze. No product imports or execution."""
from pathlib import Path
import ast
import base64
import copy
import difflib
import hashlib
import json
import math
import subprocess
import types

R = Path(r"\\?\C:\Users\NSDAA\CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
P = C / "candle-completeness-observation-producer-preflight-v1"
E = P / "clock-callback-issuer-remedy-r4-v1"
FILES = (
    "src/trader/marketdata/candle_store.py",
    "src/trader/admin/ctl/market_source.py",
    "tests/unit/marketdata/test_candle_store_stream.py",
    "tests/unit/ctl/test_stage_a_wiring.py",
    "tests/unit/service/test_native_paper_order_records.py",
)
EXPECTED = (
    "d7bb488c4fe4e731b0d9669b85416b3baa00d8947eb09e744dee7d0b384aa2cf",
    "0e4e7c620dcd0d93f78530bb555802b6d4dacaa57be9a2118d72ca277dfc8751",
    "f58c29e9d33c4e0c1409bf234a126c94a473217d472926fcdca82532c2ef09b5",
    "c8034e93c6bfe6af45964de4527ba6f9bc3c82e283d7777c32fe4acb02854660",
    "389621347e101ee9539aae31a73f37485f8cdc4ddf0e92565fb17e4faff8ae53",
)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def write(name, obj):
    b = (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    path = E / name
    assert not path.exists(), str(path)
    path.write_bytes(b)
    return {"path": str(path), "sha256": sha(b)}

def definitions(node, prefix=""):
    result = {}
    for child in node.body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + child.name
            if not isinstance(child, ast.ClassDef):
                result[name] = child
            result.update(definitions(child, name + "."))
    return result

def dump(node):
    return ast.dump(node, include_attributes=False)

def codes(code):
    for item in code.co_consts:
        if isinstance(item, types.CodeType):
            yield item
            yield from codes(item)

def literal_cases(node):
    names, values, count = [], [], 1
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != "parametrize":
            continue
        raw = ast.literal_eval(decorator.args[0])
        current_names = [x.strip() for x in raw.split(",")] if isinstance(raw, str) else list(raw)
        current_values = ast.literal_eval(decorator.args[1])
        assert "request" not in current_names
        assert set(current_names) <= {a.arg for a in node.args.args}
        names.extend(current_names)
        values.append(current_values)
        count *= len(current_values)
    return {"literal_cases": count, "literal_parameter_names": names, "literal_values": values}

before = {}
for logical, expected in zip(FILES, EXPECTED, strict=True):
    b = (W / logical).read_bytes()
    assert sha(b) == expected, (logical, sha(b), expected)
    before[logical] = {"path": str(W / logical), "sha256": sha(b), "bytes": len(b)}

allowed_changed = {
    FILES[0]: {"CandleStore._observation_reading", "_series_function_image", "_series_function_current", "_series_clock_links", "_series_clock_origin", "_series_clock_current", "_make_contract_candle_ports"},
    FILES[1]: {"BinanceMarketSource._complete_observed_series", "_map_published_candle_observations", "_make_contract_source_context", "_make_contract_source_context.context"},
    FILES[2]: set(),
    FILES[3]: set(),
}
proof = {"scope": "AST_COMPILE_AND_BYTES_ONLY_NO_PRODUCT_IMPORT_OR_EXECUTION", "files": {}, "physical_before": before}
patches = []
inverse = {}
trees = {}
for logical in FILES:
    old = (E / "original-joined" / logical).read_bytes()
    new = (E / "candidate" / logical).read_bytes()
    a, b = ast.parse(old), ast.parse(new)
    compiled = compile(new, logical, "exec", dont_inherit=True)
    trees[logical] = b
    old_functions, new_functions = definitions(a), definitions(b)
    changed = {name for name, node in old_functions.items() if name not in new_functions or dump(node) != dump(new_functions[name])}
    if logical != FILES[4]:
        assert changed == allowed_changed[logical], (logical, changed)
    old_asserts = [dump(x) for n in old_functions.values() for x in ast.walk(n) if isinstance(x, ast.Assert)]
    restored_asserts = [dump(x) for name in old_functions for x in ast.walk(new_functions[name]) if isinstance(x, ast.Assert)]
    assert old_asserts == restored_asserts
    if logical == FILES[3]:
        assert new.startswith(old)
    if logical in FILES[2:4]:
        an = [dump(x) for x in a.body if not isinstance(x, (ast.Import, ast.ImportFrom))]
        bn = [dump(x) for x in b.body if not isinstance(x, (ast.Import, ast.ImportFrom))]
        assert bn[:len(an)] == an
        for name, node in old_functions.items():
            old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
            newer = new_functions[name]
            assert b"".join(old_lines[node.lineno-1:node.end_lineno]) == b"".join(new_lines[newer.lineno-1:newer.end_lineno])
    if logical == FILES[4]:
        corrected = new.decode("utf-8").replace(" != 892:", " != 872:").replace("                1027,", "                1007,")
        assert corrected.encode("utf-8") == old
        aa, bb = copy.deepcopy(a), copy.deepcopy(b)
        diffs = [(x.value, y.value) for x, y in zip(ast.walk(aa), ast.walk(bb), strict=True) if isinstance(x, ast.Constant) and isinstance(y, ast.Constant) and x.value != y.value]
        assert diffs == [(1007, 1027), (872, 892)], diffs
        proof["PAGE_only_literal_changes"] = diffs
    source = list(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True), new.decode("utf-8").splitlines(keepends=True), fromfile="a/"+logical, tofile="b/"+logical))
    patches.extend(source)
    # Reversible byte edit records are evidence, not a replacement for AST scope checks above.
    edits = []
    old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, oi, oj, nk, nl in matcher.get_opcodes():
        if tag != "equal":
            i,j = sum(map(len,old_lines[:oi])), sum(map(len,old_lines[:oj]))
            k,l = sum(map(len,new_lines[:nk])), sum(map(len,new_lines[:nl]))
            edits.append({"old_span": [i,j], "new_span": [k,l], "old_b64": base64.b64encode(old[i:j]).decode("ascii"), "new_b64": base64.b64encode(new[k:l]).decode("ascii")})
    restored = new
    for edit in reversed(edits):
        k,l = edit["new_span"]
        assert restored[k:l] == base64.b64decode(edit["new_b64"])
        restored = restored[:k] + base64.b64decode(edit["old_b64"]) + restored[l:]
    assert restored == old
    inverse[logical] = {"old_sha256": sha(old), "new_sha256": sha(new), "edits": edits}
    proof["files"][logical] = {"old_sha256": sha(old), "new_sha256": sha(new), "changed_original_functions": sorted(changed), "unchanged_original_function_count": len(old_functions)-len(changed), "all_old_asserts_exact": True, "old_assert_count_including_nested_walks": len(old_asserts), "compile_only": True}

# Record actual native first lines; never execute compiled product code.
store_code = compile((E/"candidate"/FILES[0]).read_bytes(), FILES[0], "exec", dont_inherit=True)
page = {x.co_qualname: x.co_firstlineno for x in codes(store_code) if x.co_qualname in ("CandleStore._complete_source_series", "CandleStore.add_history")}
assert page == {"CandleStore._complete_source_series": 892, "CandleStore.add_history": 1027}
domain_path = W / "src/trader_domain/market_source.py"
domain_bytes = domain_path.read_bytes()
domain_code = compile(domain_bytes, "src/trader_domain/market_source.py", "exec", dont_inherit=True)
domain_line = next(x.co_firstlineno for x in codes(domain_code) if x.co_qualname == "_SourceOperations._complete")
assert domain_line == 803
proof["PAGE_actual_compile_pins"] = {**page, "_SourceOperations._complete": domain_line, "domain_sha256": sha(domain_bytes)}

# Exact old target set is reused, with selectors resolved against final frozen AST.
j1=json.loads((P/"source-r1-v1/SELECTORS.json").read_text(encoding="utf-8"))
j2=json.loads((P/"source-r2-v1/SELECTORS.json").read_text(encoding="utf-8"))
j3=json.loads((P/"publication-predecessor-remedy-r3-v1/SELECTORS_CND01.json").read_text(encoding="utf-8"))
old_selectors=[x["selector"] for x in j1["new_functions"]]+[j1["affected_existing_positive"]]+[x["selector"] for x in j2["new_accessor_selectors"]]+[x["selector"] for x in j3["selectors"]]
new_selectors=[]
for logical in FILES[2:4]:
    old_names={n.name for n in ast.parse((E/"original-joined"/logical).read_bytes()).body if isinstance(n,ast.FunctionDef)}
    new_selectors.extend(logical+"::"+n.name for n in trees[logical].body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_") and n.name not in old_names)
selected=[]
for selector in old_selectors+new_selectors:
    logical,name=selector.split("::")
    node=next(n for n in trees[logical].body if isinstance(n,ast.FunctionDef) and n.name==name)
    selected.append({"selector":selector,"line":node.lineno,"sha256":sha((E/"candidate"/logical).read_bytes()),**literal_cases(node),"scope":"R4_NEW" if selector in new_selectors else "REUSED_OLD50_CHANGED_DEPENDENCY"})
assert len(set(x["selector"] for x in selected))==len(selected)
assert sum(x["literal_cases"] for x in selected if x["scope"]!="R4_NEW")==50
assert sum(x["literal_cases"] for x in selected if x["scope"]=="R4_NEW")==16
selectors=write("SELECTORS_R4.json",{"status":"AST_LITERAL_ONLY_RUNTIME_UNCOLLECTED","selectors":selected,"old_cases":50,"new_cases":16,"total_literal_cases":66,"reserved_request":0,"literal_function_count":len(selected),"PAGE_adds_tests":0})

statics=json.loads((E/"STATIC7_FINAL_RESULT.json").read_text(encoding="utf-8"))["rows"]
for row in statics:
    assert row["exit"]==0
    assert row["sha"]==sha((E/"candidate"/row["logical"]).read_bytes())
proof["static7_exact5_configured_Ruff_format_PASS"]=True
proof["construction_order"]={"original_context_class_row":"Code/G3 as actually implemented; no false classFn8 claim","sequence":["create bounded completed holder before three entry closures","install actual two new class functions and StageA function","original Context snapshots installed function Code/G and StageA full8","create original Context and original public Role3","one-shot seal appends originalContext full8 into SAME holder object","delete seal and both construction functions"],"no_captured_cell_value_rebinding":True,"scope":"AST dataflow and actual compile names, not runtime acceptance","direct_entry_boundary":"Original defining entry Code and defining-completion retention; arbitrary coherent rewriting of entry closures/Code is not an added direct-DATA sandbox guarantee","actual_global_pair_donation":"Refuses against retained defining Context before live Role3 unpack/callback","holder_graph":"Collectible metadata-only function/closure cycle; holder stores no Runtime/Task/intent/financial debt instance and has no weakref GC callback"}
proof["original_business_scope"]="All pre-existing joined function/assert AST exact except enumerated NEW producer/metadata guards; prior R1/R2/R3 exact before/inverse proofs remain required composition provenance. No old financial math/body policy changed."
proof["private_ABI_exceptions"]=["NEW construction factory parameter carries genuine defining maker once before deletion", "NEW bounded Context full8 holder is construction metadata, public ContextRole3 and callback3/terminal2/OwnedSeries ABI unchanged"]
inverse_record=write("WHOLE_BYTE_INVERSE_R4.json",inverse)
scope_record=write("WHOLE_SCOPE_AND_PUBLICATION_PROOF_R4.json",proof)
patch_path=E/"CND02_CND03_AND_CONTEXT_ONLY_R4.patch"
assert not patch_path.exists()
patch_path.write_text("".join(patches),encoding="utf-8",newline="\n")
delivery=E/"delivery-joined-r4"
assert not delivery.exists()
filemap={}
for logical in FILES:
    src=E/"candidate"/logical; target=delivery/logical
    target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(src.read_bytes())
    assert target.read_bytes()==src.read_bytes()
    filemap[logical]={"path":str(target),"sha256":sha(target.read_bytes()),"bytes":len(target.read_bytes()),"physical_before":before[logical]}
for logical in FILES:
    assert sha((W/logical).read_bytes())==before[logical]["sha256"]
freeze=write("SOURCE_FREEZE_JOINED_CND_R4.json",{"status":"IMMUTABLE_SOURCE_STATIC_ONLY_TYPE_RUNTIME_UNRUN_PHASE_OPEN","files":filemap,"delivery":str(delivery),"lease":"e69f42c0bf7a97d6c6a5172917bdadf016d2e638a2383cbd7aa60d4f6dc8074c","accessor_addendum":"1ba58f625053f3ce55cfb1127e219fcd444a527981a6987646220ffafe991d05","original_joined_inputs_sha256":sha((P/"publication-predecessor-remedy-r3-v1/JOINED_CANDLE5_INPUT_PINS.json").read_bytes()),"inverse":inverse_record,"scope_proof":scope_record,"patch":{"path":str(patch_path),"sha256":sha(patch_path.read_bytes())},"selectors":selectors,"configured_static7_sha256":sha((E/"STATIC7_FINAL_RESULT.json").read_bytes()),"PAGE_actual_compile_pins":proof["PAGE_actual_compile_pins"],"qualification":"Root types all current changed5 then meaningful actual66/affected scope; old StorePASSd0e2/stream priorclean and original RED7 remain bounded historical, not current joint acceptance.","remaining":["Root finite source review and exact current configured typing5","Actual native causal/positive/affected checks, no product imports or tests run by author","Default factory completeness consumer join remains other owner's scope","No whole-phase/gate/merge acceptance claimed"]})
print(json.dumps({"freeze":freeze,"delivery":str(delivery),"files":{k:v["sha256"] for k,v in filemap.items()},"scope_proof":scope_record,"patch_sha256":sha(patch_path.read_bytes()),"selectors":selectors},indent=2))
