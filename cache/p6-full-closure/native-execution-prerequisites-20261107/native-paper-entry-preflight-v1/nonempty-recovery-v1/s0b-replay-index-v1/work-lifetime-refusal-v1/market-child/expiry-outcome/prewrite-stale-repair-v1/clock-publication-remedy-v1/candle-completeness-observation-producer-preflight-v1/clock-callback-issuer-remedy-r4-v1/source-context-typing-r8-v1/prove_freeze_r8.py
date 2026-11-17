"""R8 bounded source/compile proof; never import or execute product modules."""
from pathlib import Path
import ast
import base64
import copy
import difflib
import hashlib
import json
import types

R = Path(r"\\?\C:\Users\NSDAA\CRYPTO")
E = Path(__file__).parent
B = E.parent / "source-context-typing-r7-v1"
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
OWN = ("src/trader/marketdata/candle_store.py", "src/trader/admin/ctl/market_source.py")

def sha(b): return hashlib.sha256(b).hexdigest()
def dump(x): return ast.dump(x, include_attributes=False)
def write(name, obj):
    p = E / name
    assert not p.exists(), str(p)
    p.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    return {"path": str(p), "sha256": sha(p.read_bytes())}
def functions(node, prefix=""):
    out = {}
    for x in node.body:
        if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + x.name
            if not isinstance(x, ast.ClassDef): out[name] = x
            out.update(functions(x, name + "."))
    return out

class Inverse(ast.NodeTransformer):
    def __init__(self): self.counts = {"held_function": 0, "held_call": 0, "held_native_type": 0, "type_identity_rhs": 0}
    def visit_AnnAssign(self, n):
        if isinstance(n.target, ast.Name) and n.target.id == "original_operation":
            assert ast.unparse(n.annotation) == "FunctionType" and ast.unparse(n.value) == "operation"
            self.counts["held_function"] += 1
            return None
        if isinstance(n.target, ast.Name) and n.target.id == "native_tuple_kind":
            assert ast.unparse(n.annotation) == "object" and ast.unparse(n.value) == "().__class__"
            self.counts["held_native_type"] += 1
            return None
        return self.generic_visit(n)
    def visit_Call(self, n):
        if isinstance(n.func, ast.Name) and n.func.id == "original_operation":
            assert len(n.args) == 1 and ast.unparse(n.args[0]) == "sink" and not n.keywords
            n.func.id = "operation"; self.counts["held_call"] += 1
        return self.generic_visit(n)
    def visit_Compare(self, n):
        if ast.unparse(n) == "role_kind is not native_tuple_kind":
            n.comparators = [ast.parse("().__class__", mode="eval").body]
            self.counts["type_identity_rhs"] += 1
        return self.generic_visit(n)

old_freeze = B / "SOURCE_FREEZE_FAILED2_TYPED_R7.json"
assert sha(old_freeze.read_bytes()) == "37da5ffe73689079041259141e879752408c3cef54439a5dd6d8548df2d868ef"
m = json.loads(old_freeze.read_text(encoding="utf-8"))
receipt = R / ".cache/p5-candle-r7-failed2-type/RESULT.json"
assert sha(receipt.read_bytes()) == "366c723e32dd67d6706220479cf9768355ccc78ad8cba69c9e85b02ab204ec92"
red = json.loads(receipt.read_text(encoding="utf-8"))
assert red["process_exit"] == 1 and red["all_static2112_long_short_tools_metadata_identity"]
static = E / "STATIC1_RESULT.json"
st = json.loads(static.read_text(encoding="utf-8")); assert len(st["rows"]) == 4 and all(x["exit"] == 0 for x in st["rows"])
patch = []; inverse = {}; facts = {}; finals = {}; physical = {}
for logical, oldrow in m["files"].items():
    old = (E / "original" / logical).read_bytes(); new = (E / "candidate" / logical).read_bytes()
    assert sha(old) == oldrow["sha256"]
    if logical not in OWN: assert old == new
    else:
        assert all(r["sha256"] == sha(new) for r in st["rows"] if r["file"] == logical)
        old_ast, new_ast = ast.parse(old), ast.parse(new)
        undo = Inverse(); restored = undo.visit(copy.deepcopy(new_ast)); assert dump(old_ast) == dump(restored), (logical, undo.counts)
        expect = {"held_function": 1, "held_call": 1, "held_native_type": 0, "type_identity_rhs": 0} if logical == OWN[0] else {"held_function": 0, "held_call": 0, "held_native_type": 1, "type_identity_rhs": 1}
        assert undo.counts == expect
        fa, fb = functions(old_ast), functions(new_ast)
        changed = [n for n in fa if dump(fa[n]) != dump(fb[n])]
        for name in fa:
            assert [dump(x) for x in ast.walk(fa[name]) if isinstance(x, (ast.Raise, ast.Assert))] == [dump(x) for x in ast.walk(fb[name]) if isinstance(x, (ast.Raise, ast.Assert))]
        if logical == OWN[0]:
            fn = fb["_make_contract_candle_ports.source_context"]
            index = next(i for i, n in enumerate(fn.body) if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "original_operation")
            assert ast.unparse(fn.body[index-1].test) == "native_type(operation) is not function_kind or operation.__class__ is not function_kind"
            assert ast.unparse(fn.body[index].value) == "operation"
            assert ast.unparse(fn.body[-1].value) == "cast('_ContractSourceView | None', original_operation(sink))"
            assert not any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id in ("operation", "original_operation") for n in ast.walk(ast.Module(body=fn.body[index+1:], type_ignores=[])))
        else:
            fn = fb["_original_candle_store_seal"]
            ix = next(i for i,n in enumerate(fn.body) if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=="native_tuple_kind")
            assert ast.unparse(fn.body[ix+1].value) == "tuple"
            assert ast.unparse(fn.body[ix+2].test.values[0]) == "role_kind is not native_tuple_kind"
        for marker in (b"Any", b"cast(", b"noqa", b"type: ignore", b"fmt:"): assert old.count(marker) == new.count(marker)
        facts[logical] = {"old_sha256":sha(old),"new_sha256":sha(new),"whole_AST_inverse":True,"inverse_counts":undo.counts,"changed_functions":changed,"all_original_raise_assert_nodes_unchanged":True}
        al, bl = old.splitlines(keepends=True), new.splitlines(keepends=True); edits = []
        for tag,i,j,k,l in difflib.SequenceMatcher(None,al,bl,autojunk=False).get_opcodes():
            if tag == "equal": continue
            oi,oj = sum(map(len,al[:i])),sum(map(len,al[:j])); nk,nl = sum(map(len,bl[:k])),sum(map(len,bl[:l]))
            edits.append({"old_span":[oi,oj],"new_span":[nk,nl],"old_b64":base64.b64encode(old[oi:oj]).decode(),"new_b64":base64.b64encode(new[nk:nl]).decode()})
        restored_bytes = new
        for e in reversed(edits):
            k,l=e["new_span"]; assert restored_bytes[k:l] == base64.b64decode(e["new_b64"])
            restored_bytes=restored_bytes[:k]+base64.b64decode(e["old_b64"])+restored_bytes[l:]
        assert restored_bytes == old
        inverse[logical] = {"old_sha256":sha(old),"new_sha256":sha(new),"whole_RAW_inverse":True,"edits":edits}
        patch.extend(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True),new.decode("utf-8").splitlines(keepends=True),fromfile="a/"+logical,tofile="b/"+logical))
        p=W/logical; pb=p.read_bytes(); physical[logical]={"path":str(p),"sha256":sha(pb),"bytes":len(pb)}
    compile(new,logical,"exec",dont_inherit=True); finals[logical]=new

def code_children(co):
    for c in co.co_consts:
        if isinstance(c,types.CodeType): yield c; yield from code_children(c)
page={c.co_qualname:c.co_firstlineno for c in code_children(compile(finals[OWN[0]],OWN[0],"exec",dont_inherit=True)) if c.co_qualname in ("CandleStore._complete_source_series","CandleStore.add_history")}
assert page == {"CandleStore._complete_source_series":892,"CandleStore.add_history":1027}
proof=write("WHOLE_AST_GUARD_ORDER_PROOF_R8.json",{"scope":"PURE AST/compile source proof; no product imports/execution/Mypy/runtime","base_R7_freeze":sha(old_freeze.read_bytes()),"actual_RED4":sha(receipt.read_bytes()),"files":facts,"PAGE":page,"Domain_line_803":"UNCHANGED read-only prerequisite; no Domain edit","semantics":{"Store":"Same exact kind guard precedes local assignment; same original FunctionType object held before mutable-role IS comparisons and called once at old return site. No operation/original_operation assignment exists between capture and dispatch. All metadata predicates, errors and callback order held.","Source":"Fresh empty-tuple class is held as object before the existing role_kind assignment. Same exact native identity comparison is first; no new invocation or changed field access. All remaining guards and full8 return exact."},"all_other_three_RAW_held":True,"source_R6_review_reuse":"C01c949 source-only; no runtime acceptance"})
raw=write("WHOLE_RAW_INVERSE_R8.json",inverse)
p=E/"CANDLE_FAILED2_TYPING_ONLY_R8.patch"; assert not p.exists(); p.write_text("".join(patch),encoding="utf-8",newline="\n")
selectors=write("SELECTORS_HELD_R8.json",{"scope":"No test or selector change","prior_selector_path":str(B/"SELECTORS_HELD_R7.json"),"prior_selector_sha256":sha((B/"SELECTORS_HELD_R7.json").read_bytes()),"total_literal_cases":68,"literal_functions":32,"reserved_request":0,"test_bytes_held":{k:sha(v) for k,v in finals.items() if k not in OWN},"runtime":"UNRUN"})
delivery=E/"delivery-joined-r8"; assert not delivery.exists(); files={}
for logical,b in finals.items():
    p=delivery/logical;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);assert p.read_bytes()==b
    files[logical]={"path":str(p),"sha256":sha(b),"bytes":len(b),"changed_failed_target":logical in OWN}
for logical,row in physical.items(): assert sha((W/logical).read_bytes()) == row["sha256"]
freeze=write("SOURCE_FREEZE_FAILED2_TYPED_R8.json",{"status":"SOURCE_STATIC_ONLY_FAILED2_TYPE_RUNTIME_PENDING","lease":"90b381b7934cc78850ffb8d88a43a57a68f1b89874e7f6d53f8ec3ddacd67b01","base_R7_freeze":sha(old_freeze.read_bytes()),"preserved_actual_RED4":{"path":str(receipt),"sha256":sha(receipt.read_bytes()),"stdout_sha256":red["stdout_sha256"]},"files":files,"changed2":list(OWN),"held3":[k for k in files if k not in OWN],"delivery":str(delivery),"physical_before_after":physical,"patch":{"path":str(E/"CANDLE_FAILED2_TYPING_ONLY_R8.patch"),"sha256":sha((E/"CANDLE_FAILED2_TYPING_ONLY_R8.patch").read_bytes())},"scope_proof":proof,"byte_inverse":raw,"static":{"path":str(static),"sha256":sha(static.read_bytes())},"selectors":selectors,"remaining":"Root strict failed2 typing in exact current context, then actual 68 and all required Phase5 gates; no new Mypy/runtime or full phase claim."})
print(json.dumps({"freeze":freeze,"files":{k:v["sha256"] for k,v in files.items()},"proof":proof,"patch":sha((E/"CANDLE_FAILED2_TYPING_ONLY_R8.patch").read_bytes())},indent=2))
