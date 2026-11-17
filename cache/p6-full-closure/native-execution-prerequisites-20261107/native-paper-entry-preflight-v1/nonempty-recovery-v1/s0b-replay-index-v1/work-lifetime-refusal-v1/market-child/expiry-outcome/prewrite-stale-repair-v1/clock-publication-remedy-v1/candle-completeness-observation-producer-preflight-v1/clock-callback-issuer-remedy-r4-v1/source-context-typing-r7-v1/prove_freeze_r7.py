"""Pure source/byte proof for the two failed Candle type targets, no product execution."""
from pathlib import Path
import ast
import base64
import copy
import difflib
import hashlib
import json
import types

R=Path(r"\\?\C:\Users\NSDAA\CRYPTO")
W=R/".claude/worktrees/wf_716d3a0b-6d1-1"
C=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
P=C/"candle-completeness-observation-producer-preflight-v1/clock-callback-issuer-remedy-r4-v1"
BASE=P/"source-context-seal-r6-v1"
E=P/"source-context-typing-r7-v1"
OWN=("src/trader/marketdata/candle_store.py","src/trader/admin/ctl/market_source.py")
HELD=("tests/unit/ctl/test_stage_a_wiring.py","tests/unit/marketdata/test_candle_store_stream.py","tests/unit/service/test_native_paper_order_records.py")

def sha(b):return hashlib.sha256(b).hexdigest()
def dump(n):return ast.dump(n,include_attributes=False)
def save(name,obj):
    p=E/name;assert not p.exists(),str(p)
    p.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8")
    return {"path":str(p),"sha256":sha(p.read_bytes())}
def functions(n,prefix=""):
    out={}
    for x in n.body:
        if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            name=prefix+x.name
            if not isinstance(x,ast.ClassDef):out[name]=x
            out.update(functions(x,name+"."))
    return out

class Undo(ast.NodeTransformer):
    def __init__(self):self.counts={"list_annotation":0,"role_rhs":0,"literal_type_identity":0,"opaque_fn_type":0,"role_narrowing":0}
    def visit_AnnAssign(self,n):
        if isinstance(n.target,ast.Name) and n.target.id=="list_kind":
            assert ast.unparse(n.annotation)=="type[list[object]]"
            self.counts["list_annotation"]+=1
            return ast.Assign(targets=[n.target],value=n.value)
        if isinstance(n.target,ast.Name) and n.target.id=="role_kind":
            assert ast.unparse(n.annotation)=="type[_CandleContextRole]" and ast.unparse(n.value)=="tuple"
            n.value=ast.parse("().__class__",mode="eval").body;self.counts["role_rhs"]+=1
        return self.generic_visit(n)
    def visit_BoolOp(self,n):
        n=self.generic_visit(n)
        texts=[ast.unparse(x) for x in n.values]
        if "role_kind is not ().__class__" in texts:
            n.values=[x for x in n.values if ast.unparse(x)!="role_kind is not ().__class__"]
            self.counts["literal_type_identity"]+=1
        if "role is None" in texts and "role.__class__ is not tuple_kind" in texts:
            n.values=[x for x in n.values if ast.unparse(x) not in ("role is None","role.__class__ is not tuple_kind")]
            self.counts["role_narrowing"]+=1
        return n
    def visit_FunctionDef(self,n):
        prior=getattr(self,"inside_source_helper",False)
        self.inside_source_helper=n.name == "_original_candle_store_seal"
        result=self.generic_visit(n)
        self.inside_source_helper=prior
        return result
    def visit_Call(self,n):
        if getattr(self,"inside_source_helper",False) and isinstance(n.func,ast.Name) and n.func.id=="raw_type" and len(n.args)==1 and isinstance(n.args[0],ast.Name) and n.args[0].id=="operation":
            n.func.id="type";self.counts["opaque_fn_type"]+=1
        return self.generic_visit(n)

base=json.loads((BASE/"SOURCE_FREEZE_SOURCE_CONTEXT_R6.json").read_text(encoding="utf-8"))
assert sha((BASE/"SOURCE_FREEZE_SOURCE_CONTEXT_R6.json").read_bytes())=="c4067918b5192be05d705d5e900f19de14b2185a1ec0f05a2c84ee5fb2524f4c"
receipt=R/".cache/p5-candle-r6-first-type3/RESULT.json"
assert sha(receipt.read_bytes())=="816373de0be4d49c6c957a1a0e975776a9ea1f7ebe55a07942afd397cf344d74"
static=json.loads((E/"STATIC1_RESULT.json").read_text(encoding="utf-8"));assert all(x["exit"]==0 for x in static["rows"])
proof={"scope":"READ_AST_AND_COMPILE_ONLY_NO_PRODUCT_IMPORT_OR_EXECUTION","failed_type_receipt_sha256":sha(receipt.read_bytes()),"files":{},"new_runtime_guard_calls":0,"no_claim_of_new_typepass":True}
patch=[];inverse={};finals={};physical={}
for logical in OWN:
    old=(E/"original"/logical).read_bytes();new=(E/"candidate"/logical).read_bytes();assert sha(old)==base["files"][logical]["sha256"]
    assert all(x["sha256"]==sha(new) for x in static["rows"] if x["file"]==logical)
    a,b=ast.parse(old),ast.parse(new);inv=Undo();restored=inv.visit(copy.deepcopy(b));assert dump(a)==dump(restored),(logical,inv.counts)
    expected={"list_annotation":1,"role_rhs":0,"literal_type_identity":0,"opaque_fn_type":0,"role_narrowing":1} if logical==OWN[0] else {"list_annotation":0,"role_rhs":1,"literal_type_identity":1,"opaque_fn_type":1,"role_narrowing":0}
    assert inv.counts==expected
    af,bf=functions(a),functions(b);changed=[name for name in af if dump(af[name])!=dump(bf[name])]
    for name in af:
        aa=[dump(n) for n in ast.walk(af[name]) if isinstance(n,(ast.Assert,ast.Raise,ast.Return))]
        bb=[dump(n) for n in ast.walk(bf[name]) if isinstance(n,(ast.Assert,ast.Raise,ast.Return))]
        assert aa==bb
    for token in (b"Any",b"cast(",b"noqa",b"type: ignore",b"fmt:"):assert old.count(token)==new.count(token)
    compile(new,logical,"exec",dont_inherit=True)
    al,bl=old.splitlines(keepends=True),new.splitlines(keepends=True);edits=[]
    for tag,i,j,k,l in difflib.SequenceMatcher(None,al,bl,autojunk=False).get_opcodes():
        if tag=="equal":continue
        oi,oj=sum(map(len,al[:i])),sum(map(len,al[:j]));nk,nl=sum(map(len,bl[:k])),sum(map(len,bl[:l]))
        edits.append({"old_span":[oi,oj],"new_span":[nk,nl],"old_b64":base64.b64encode(old[oi:oj]).decode(),"new_b64":base64.b64encode(new[nk:nl]).decode()})
    rb=new
    for item in reversed(edits):
        k,l=item["new_span"];assert rb[k:l]==base64.b64decode(item["new_b64"]);rb=rb[:k]+base64.b64decode(item["old_b64"])+rb[l:]
    assert rb==old
    inverse[logical]={"old":sha(old),"new":sha(new),"edits":edits,"whole_RAW_inverse":True}
    proof["files"][logical]={"old":sha(old),"new":sha(new),"whole_AST_inverse":True,"precise_inverse_counts":inv.counts,"changed_original_functions":changed,"all_existing_raises_returns_asserts_exact":True}
    patch.extend(difflib.unified_diff(old.decode().splitlines(keepends=True),new.decode().splitlines(keepends=True),fromfile="a/"+logical,tofile="b/"+logical))
    finals[logical]=new
    wb=(W/logical).read_bytes();physical[logical]={"path":str(W/logical),"sha256":sha(wb),"bytes":len(wb)}
    assert physical[logical]["sha256"]=={"src/trader/marketdata/candle_store.py":"d7bb488c4fe4e731b0d9669b85416b3baa00d8947eb09e744dee7d0b384aa2cf","src/trader/admin/ctl/market_source.py":"0e4e7c620dcd0d93f78530bb555802b6d4dacaa57be9a2118d72ca277dfc8751"}[logical]
for logical in HELD:
    path=Path(base["files"][logical]["path"]);b=path.read_bytes();assert sha(b)==base["files"][logical]["sha256"];finals[logical]=b
proof["guard_equivalence"]={"Store":"Original exact native_type(role) guard remains first; None and __class__ are only examined after it accepted actual native tuple, before original size/subscript. list_kind annotation preserves identical literal runtime object. No seal/holder/Source callbacks/order changed.","Source":"Retains same typed full8 native tuple class via builtin tuple, checks actual object IS fresh literal native tuple class BEFORE any use. A donated global tuple object refuses before metadata attributes. Existing raw_type is the literal native type local captured at original function entry; using it for the existing FunctionType test preserves exact check without compiler's redundant typed-first-field inference.","unchanged":"Same Source keeper/full8/cell/default/kwitems/seal identity and post-init append, producer/abort/mapping/clock/financial behavior, original errors and return objects unchanged."}
source_stmts=ast.parse(finals[OWN[1]])
fn=next(x for x in source_stmts.body if isinstance(x,ast.FunctionDef) and x.name=="_original_candle_store_seal")
roleidx=next(i for i,n in enumerate(fn.body) if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=="role_kind")
guard=fn.body[roleidx+1];assert isinstance(guard,ast.If) and ast.unparse(guard.test.values[0])=="role_kind is not ().__class__"
proof["literal_identity_before_native_class_use"]=True
def walk(co):
    for x in co.co_consts:
        if isinstance(x,types.CodeType):yield x;yield from walk(x)
page={x.co_qualname:x.co_firstlineno for x in walk(compile(finals[OWN[0]],OWN[0],"exec",dont_inherit=True)) if x.co_qualname in ("CandleStore._complete_source_series","CandleStore.add_history")}
assert page=={"CandleStore._complete_source_series":892,"CandleStore.add_history":1027};proof["PAGE_unchanged"]=page
sp=save("WHOLE_AST_NATIVE_GUARD_INVERSE_R7.json",proof);ip=save("WHOLE_RAW_INVERSE_R7.json",inverse)
pp=E/"CANDLE_FAILED2_TYPING_ONLY_R7.patch";assert not pp.exists();pp.write_text("".join(patch),encoding="utf-8",newline="\n")
delivery=E/"delivery-joined-r7";assert not delivery.exists();files={}
for logical,b in finals.items():
    p=delivery/logical;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);assert p.read_bytes()==b;files[logical]={"path":str(p),"sha256":sha(b),"bytes":len(b),"changed_failed_target":logical in OWN}
for logical,row in physical.items():assert sha((W/logical).read_bytes())==row["sha256"]
selectors=json.loads((BASE/"SELECTORS_R6.json").read_text(encoding="utf-8"));selector_record=save("SELECTORS_HELD_R7.json",{"scope":"All original68 literal cases unchanged; failed2 product type-only delta","prior_selector_sha256":sha((BASE/"SELECTORS_R6.json").read_bytes()),"total_literal_cases":68,"literal_functions":32,"request":0,"test_sources":[files[x] for x in HELD],"no_runtime":True})
fr=save("SOURCE_FREEZE_FAILED2_TYPED_R7.json",{"status":"SOURCE_STATIC_ONLY_FAILED2_TYPE_RUNTIME_PENDING","base_R6_freeze_sha256":sha((BASE/"SOURCE_FREEZE_SOURCE_CONTEXT_R6.json").read_bytes()),"actual_RED7_receipt_sha256":sha(receipt.read_bytes()),"reused_source_review":"Root C01c949 source-only; prior R5bf640/donor trace preserved","files":files,"changed2":list(OWN),"held3":list(HELD),"delivery":str(delivery),"physical_before_after":physical,"patch":{"path":str(pp),"sha256":sha(pp.read_bytes())},"scope_proof":sp,"byte_inverse":ip,"static1_sha256":sha((E/"STATIC1_RESULT.json").read_bytes()),"selectors":selector_record,"remaining":"Root actual strict failed2 with all5/currentService1 context, then native/affected68/fullPhase5 qualification. StageAfd2c2 prioractualtypeclean remains exact, no rerun/wholeGREEN inference."})
print(json.dumps({"freeze":fr,"files":{k:v["sha256"] for k,v in files.items()},"patch":sha(pp.read_bytes()),"proof":sp},indent=2))
