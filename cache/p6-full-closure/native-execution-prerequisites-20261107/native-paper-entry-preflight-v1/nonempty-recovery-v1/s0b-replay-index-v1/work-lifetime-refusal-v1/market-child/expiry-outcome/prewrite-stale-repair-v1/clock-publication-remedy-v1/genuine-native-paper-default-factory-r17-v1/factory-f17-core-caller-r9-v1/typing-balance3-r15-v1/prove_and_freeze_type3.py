"""Pure metadata proof/freeze for the three-file type balancing lease."""
from pathlib import Path
import ast
import base64
import copy
import difflib
import hashlib
import json

R = Path(r"\\?\C:\Users\NSDAA\CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
F = C / "genuine-native-paper-default-factory-r17-v1/factory-f17-core-caller-r9-v1"
E = F / "typing-balance3-r15-v1"
BASE = F / "source-freeze-r9-14-v1"
FILES = (
    "src/trader/sys/service/paper_inputs.py",
    "src/trader/sys/service/paper_service.py",
    "tests/unit/service/test_native_paper_inputs.py",
)
LEASE = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_F17_TYPING_BALANCE3_CACHE_LEASE.json"

def sha(b):
    return hashlib.sha256(b).hexdigest()

def dump(n):
    return ast.dump(n, include_attributes=False)

def save(name, obj):
    p=E/name
    assert not p.exists(), str(p)
    p.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8")
    return {"path":str(p),"sha256":sha(p.read_bytes())}

def functions(n, prefix=""):
    result={}
    for x in n.body:
        if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            key=prefix+x.name
            if not isinstance(x,ast.ClassDef): result[key]=x
            result.update(functions(x,key+"."))
    return result

class Inverse(ast.NodeTransformer):
    def __init__(self, logical, original):
        self.logical=logical
        self.original=original
        self.annotations=0
        self.expected_kinds=0
        self.rows=0
        self.new_rows_kind=0
        self.items=0
        self.test_cache=0
        self.test_module=0
        self.aliases=0

    def visit_AnnAssign(self,n):
        if not isinstance(n.target,ast.Name): return self.generic_visit(n)
        name=n.target.id
        if name in ("native_type","custody_native_type"):
            assert ast.unparse(n.value)=="().__class__.__class__"
            assert ast.unparse(n.annotation)=="Callable[[object], type[object]]"
            self.annotations+=1
            return ast.Assign(targets=[n.target],value=n.value)
        if name in ("native_metaclass","custody_native_metaclass"):
            assert ast.unparse(n.value)=="().__class__.__class__"
            assert ast.unparse(n.annotation)=="object"
            self.expected_kinds+=1
            return None
        if name=="native_rows":
            assert ast.unparse(n.value)=="().__class__"
            assert ast.unparse(n.annotation)=="type[_InputBridgeRows]"
            self.new_rows_kind+=1
            return None
        if name=="native_items":
            assert ast.unparse(n.value)=="().__class__"
            assert ast.unparse(n.annotation)=="type[tuple[tuple[object, _NativeInputOriginRow], ...]]"
            self.items+=1
            return None
        return self.generic_visit(n)

    def visit_If(self,n):
        if ast.unparse(n.test)=="native_type(rows) is not native_tuple or rows.__class__ is not native_rows":
            assert len(n.body)==1 and not n.orelse
            assert ast.unparse(n.body[0])=="raise CollectorUnavailable('PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED')"
            self.rows+=1
            return None
        return self.generic_visit(n)

    def visit_Name(self,n):
        if n.id=="native_metaclass": return ast.Name(id="native_type",ctx=n.ctx)
        if n.id=="custody_native_metaclass": return ast.Name(id="custody_native_type",ctx=n.ctx)
        return n

    def visit_TypeAlias(self,n):
        if n.name.id=="_InputBridgeRows":
            assert ast.unparse(n.value)=="tuple[tuple[str, tuple[FunctionType, object, object, object, object, object, object, object]], ...]"
            self.aliases+=1
            return None
        if n.name.id=="_NativeInputOriginRow":
            old=next(x for x in self.original.body if isinstance(x,ast.TypeAlias) and x.name.id=="_NativeInputOriginTable")
            assert dump(n.value)==dump(old.value.slice.elts[1])
            self.aliases+=1
            return None
        if n.name.id=="_NativeInputOriginTable":
            old=next(x for x in self.original.body if isinstance(x,ast.TypeAlias) and x.name.id=="_NativeInputOriginTable")
            assert ast.unparse(n.value)=="weakref.WeakKeyDictionary[object, _NativeInputOriginRow]"
            return copy.deepcopy(old)
        return self.generic_visit(n)

    def visit_For(self,n):
        if isinstance(n.iter,ast.Call) and isinstance(n.iter.func,ast.Name) and n.iter.func.id=="native_items":
            assert ast.unparse(n.iter.args[0])=="origins.items()"
            n.iter.func=ast.Attribute(value=ast.Tuple(elts=[],ctx=ast.Load()),attr="__class__",ctx=ast.Load())
        return self.generic_visit(n)

    def visit_Assert(self,n):
        if ast.unparse(n.test)=="service_cases.BTC.symbol in preview.parts.quotes._cache":
            assert self.logical==FILES[2]
            n.test.left=n.test.left.value
            self.test_cache+=1
        return self.generic_visit(n)

    def visit_Attribute(self,n):
        if n.attr=="_COLLECTOR_STORE_ORIGIN" and isinstance(n.value,ast.Name) and n.value.id=="paper_runtime":
            assert self.logical==FILES[2]
            n.value=ast.Attribute(value=ast.Name(id="paper_inputs",ctx=ast.Load()),attr="paper_runtime",ctx=ast.Load())
            self.test_module+=1
        return self.generic_visit(n)

    def visit_ImportFrom(self,n):
        if self.logical==FILES[2] and n.module=="trader.sys.service":
            n.names=[x for x in n.names if x.name!="paper_runtime"]
        return n

lease=json.loads(LEASE.read_text(encoding="utf-8"))
assert sha(LEASE.read_bytes())=="fe4d7c887b5eda71e9ba323ae01788493ad0724d0de3d226ab5ed8d0787effdd"
static=json.loads((E/"STATIC1_RESULT.json").read_text(encoding="utf-8"))
assert all(x["exit"]==0 for x in static["rows"])
proof={"status":"WHOLE_AST_AND_BYTES_INVERSE_PASS_SOURCE_ONLY","files":{},"fixed_runtime_ABIs":"Original native service metadata7/operations2/helpers2/role8; origin row4 and existing weak lifetime unchanged. New aliases are static ascriptions, not runtime records/issuers.","no_runtime_or_mypy":True}
inverse={}
patch=[]
physical={}
for logical in FILES:
    old=(E/"original"/logical).read_bytes()
    new=(E/"candidate"/logical).read_bytes()
    assert old==(BASE/"source"/logical).read_bytes()
    original=ast.parse(old)
    actual=ast.parse(new)
    inv=Inverse(logical,original)
    reverted=inv.visit(copy.deepcopy(actual))
    assert dump(reverted)==dump(original),logical
    compile(new,logical,"exec",dont_inherit=True)
    assert all(x["sha256"]==sha(new) for x in static["rows"] if x["file"]==logical)
    assert new.count(b"Any")==old.count(b"Any")
    for forbidden in (b"cast(",b"noqa",b"type: ignore",b"fmt:"):
        assert new.count(forbidden)==old.count(forbidden),(logical,forbidden)
    before=(W/logical).read_bytes()
    physical[logical]={"path":str(W/logical),"sha256":sha(before),"bytes":len(before)}
    expected=lease["physical_before_sha256"][logical]
    assert sha(before)==expected,(logical,sha(before),expected)
    stats={k:v for k,v in vars(inv).items() if k not in ("logical","original")}
    if logical==FILES[0]:
        assert (inv.annotations,inv.expected_kinds,inv.rows,inv.new_rows_kind,inv.aliases)==(17,17,17,17,1)
        # Each added kind refinement follows the SAME original canonical call and field5 read.
        count=0
        for n in ast.walk(actual):
            if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)): continue
            for i,item in enumerate(n.body):
                if isinstance(item,ast.If) and ast.unparse(item.test)=="native_type(rows) is not native_tuple or rows.__class__ is not native_rows":
                    assert ast.unparse(n.body[i-3])=="canonical(declaration)"
                    assert ast.unparse(n.body[i-2])=="rows = native_tuple.__getitem__(declaration, 5)"
                    assert ast.unparse(n.body[i+1]).startswith("require_bridge = (role[0] for name, role in rows")
                    count+=1
        assert count==17
    if logical==FILES[1]: assert (inv.annotations,inv.expected_kinds,inv.items,inv.aliases)==(1,1,1,1)
    if logical==FILES[2]:
        assert (inv.test_cache,inv.test_module)==(1,1)
        oldf=functions(ast.parse(before));newf=functions(actual)
        for name,node in oldf.items():
            assert dump(node)==dump(newf[name])
            a=before.splitlines(keepends=True);b=new.splitlines(keepends=True);nn=newf[name]
            assert b"".join(a[node.lineno-1:node.end_lineno])==b"".join(b[nn.lineno-1:nn.end_lineno])
        proof["original_test_functions_RAW_AST_exact"]=len(oldf)
        proof["original_test_asserts_exact"]=sum(isinstance(x,ast.Assert) for n in oldf.values() for x in ast.walk(n))
    proof["files"][logical]={"original_sha256":sha(old),"final_sha256":sha(new),"whole_AST_inverse":True,"delta_counts":stats,"no_Any_cast_ignore_waiver_added":True,"compile_only":True}
    aa,bb=old.splitlines(keepends=True),new.splitlines(keepends=True)
    patch.extend(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True),new.decode("utf-8").splitlines(keepends=True),fromfile="a/"+logical,tofile="b/"+logical))
    edits=[]
    for tag,i,j,k,l in difflib.SequenceMatcher(None,aa,bb,autojunk=False).get_opcodes():
        if tag=="equal":continue
        oi,oj=sum(map(len,aa[:i])),sum(map(len,aa[:j]));nk,nl=sum(map(len,bb[:k])),sum(map(len,bb[:l]))
        edits.append({"old_span":[oi,oj],"new_span":[nk,nl],"old_b64":base64.b64encode(old[oi:oj]).decode("ascii"),"new_b64":base64.b64encode(new[nk:nl]).decode("ascii")})
    restored=new
    for edit in reversed(edits):
        i,j=edit["new_span"];assert restored[i:j]==base64.b64decode(edit["new_b64"])
        restored=restored[:i]+base64.b64decode(edit["old_b64"])+restored[j:]
    assert restored==old
    inverse[logical]={"old_sha256":sha(old),"new_sha256":sha(new),"whole_RAW_inverse":True,"edits":edits}

newtests=ast.parse((E/"candidate"/FILES[2]).read_bytes())
basefreeze=json.loads((BASE/"SOURCE_FREEZE.json").read_text(encoding="utf-8"))
selectors=[]
for row in basefreeze["new_literal_selectors_request0"]:
    if not row["selector"].startswith(FILES[2]+"::"):continue
    name=row["selector"].split("::")[1]
    node=next(n for n in newtests.body if isinstance(n,ast.FunctionDef) and n.name==name)
    count=1;parameters=[]
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":
            names=ast.literal_eval(d.args[0]);values=ast.literal_eval(d.args[1]);ns=[x.strip() for x in names.split(",")] if isinstance(names,str) else list(names)
            assert "request" not in ns
            parameters.append({"names":names,"values":values});count*=len(values)
    assert json.loads(json.dumps(parameters))==row["parameters"]
    selectors.append({"selector":row["selector"],"line":node.lineno,"literal_cases":count,"parameters":parameters})
assert sum(x["literal_cases"] for x in selectors)==18
selector_record=save("SELECTOR_AST_PREFLIGHT_TYPE3_R15.json",{"selectors":selectors,"same_original_case_values":True,"literal_cases":18,"request":0,"runtime":"UNRUN","test_runtime_setup_repairs":["Correct actual string cache-key assertion; original populated-cache oracle retained","Direct defining paper_runtime module/SAME _COLLECTOR_STORE_ORIGIN; no reexport"]})
proof["native_callable_equivalence"]="All eighteen locals retain the SAME fresh literal native type object; only callable annotation and separate object-typed SAME literal expected metaclass are added. No mutable global type callback replaces the intrinsic; expected-kind RHS no longer narrows the callable."
proof["row_refinement"]="Seventeen exact native tuple kind checks short-circuit before __class__ read, after actual canonical(declaration). Static row alias names the EXISTING2/8 shape; no new record, callback, map, issuer or before-canonical iteration."
proof["tuple_snapshot_equivalence"]="Service native_items is SAME literal tuple class; original origins.items() snapshot remains exactly one same-order constructor call. The existing row4 annotation is merely factored, with exactly unchanged Any count."
scope_record=save("WHOLE_AST_SCOPE_AND_GUARD_ORDER_PROOF.json",proof)
inverse_record=save("WHOLE_RAW_INVERSE.json",inverse)
patch_path=E/"FACTORY_TYPE3_ONLY_R15.patch";assert not patch_path.exists();patch_path.write_text("".join(patch),encoding="utf-8",newline="\n")
delivery=E/"delivery-type3-r15";assert not delivery.exists();files={}
for logical in FILES:
    src=E/"candidate"/logical;out=delivery/logical;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(src.read_bytes());assert out.read_bytes()==src.read_bytes()
    assert sha((W/logical).read_bytes())==physical[logical]["sha256"]
    files[logical]={"path":str(out),"sha256":sha(out.read_bytes()),"bytes":len(out.read_bytes()),"physical_before":physical[logical]}
record=save("SOURCE_FREEZE_TYPE3_R15.json",{"status":"SOURCE_STATIC_ONLY_TYPE_RUNTIME_UNRUN","lease_sha256":sha(LEASE.read_bytes()),"base_freeze_sha256":sha((BASE/"SOURCE_FREEZE.json").read_bytes()),"files":files,"delivery":str(delivery),"scope_proof":scope_record,"inverse":inverse_record,"patch":{"path":str(patch_path),"sha256":sha(patch_path.read_bytes())},"static1_sha256":sha((E/"STATIC1_RESULT.json").read_bytes()),"selector_ast_preflight":selector_record,"whole_AST_inverse":True,"original_test_functions_RAW_AST_exact":proof["original_test_functions_RAW_AST_exact"],"no_new_Any_cast_ignore_waiver":True,"remaining":"Root joint actual failed8 type qualification with otherauthor5; Kernel previousclean not replayed. No Mypy/test/runtime/scanner/import/physical/Git by this author; no type-clean or Phase5 acceptance claimed."})
print(json.dumps({"freeze":record,"files":{k:v["sha256"] for k,v in files.items()},"scope":scope_record,"patch_sha256":sha(patch_path.read_bytes())},indent=2))
