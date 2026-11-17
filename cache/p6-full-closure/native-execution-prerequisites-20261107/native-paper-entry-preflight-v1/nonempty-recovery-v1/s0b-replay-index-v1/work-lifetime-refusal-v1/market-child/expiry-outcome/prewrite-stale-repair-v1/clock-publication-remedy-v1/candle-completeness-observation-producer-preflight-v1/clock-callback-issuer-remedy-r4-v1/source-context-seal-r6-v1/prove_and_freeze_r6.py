"""Source-only exact R6 joined-five proof; never imports or executes product code."""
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
E=P/"source-context-seal-r6-v1"
LEASE=R/".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_CANDLE_EXISTING_SEAL_CONTEXT3_CACHE_LEASE_20261117.json"
OWN=("src/trader/marketdata/candle_store.py","src/trader/admin/ctl/market_source.py","tests/unit/ctl/test_stage_a_wiring.py")
HELD=("tests/unit/marketdata/test_candle_store_stream.py","tests/unit/service/test_native_paper_order_records.py")
ALL=OWN+HELD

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
def walkcode(co):
    for x in co.co_consts:
        if isinstance(x,types.CodeType):yield x;yield from walkcode(x)
def flatten_del(n):
    for x in ast.walk(n):
        if isinstance(x,ast.Delete) and len(x.targets)==1 and isinstance(x.targets[0],ast.Tuple):x.targets=x.targets[0].elts
    return n

lease=json.loads(LEASE.read_text(encoding="utf-8"));assert sha(LEASE.read_bytes())=="90b381b7934cc78850ffb8d88a43a57a68f1b89874e7f6d53f8ec3ddacd67b01"
stat=json.loads((E/"STATIC4_RESULT.json").read_text(encoding="utf-8"));assert all(x["exit"]==0 for x in stat["rows"])
originals={};finals={};pins={};physical={};patch=[];inverse={};proof={"status":"SOURCE_AST_COMPILE_BYTE_PROOF_ONLY_TYPE_RUNTIME_UNRUN","owned_files":3,"joined_files":5,"files":{}}
for logical in OWN:
    a=(E/"original"/logical).read_bytes();b=(E/"candidate"/logical).read_bytes();assert sha(a)==lease["base_files"][logical]["after_sha256"]
    originals[logical]=a;finals[logical]=b
    assert all(x["sha"]==sha(b) for x in stat["rows"] if x["file"]==logical)
    physical[logical]={"path":str(W/logical),"sha256":sha((W/logical).read_bytes())}
    assert physical[logical]["sha256"]==lease["base_files"][logical]["before_sha256"]
for logical in HELD:
    b=(P/"delivery-joined-r4"/logical).read_bytes();originals[logical]=finals[logical]=b
    expected={HELD[0]:"0a6571c851ab8a8e3c15576f91677af52f599f3710d2576abad8b0e92638c61d",HELD[1]:"504991413c2778b9dc0d46ca3990d9dc8717b4cf1914851421c2010a1e0db295"}[logical];assert sha(b)==expected
for logical in ALL:
    old,new=originals[logical],finals[logical];a,b=ast.parse(old),ast.parse(new);af,bf=functions(a),functions(b)
    changed={n for n in af if n not in bf or dump(af[n])!=dump(bf[n])}
    if logical==OWN[0]:
        assert changed=={"_make_contract_candle_ports","_make_contract_candle_ports.seal_observation_methods","_make_contract_candle_ports.source_context"},changed
        assert b"".join(old.splitlines(keepends=True)[:1916])==b"".join(new.splitlines(keepends=True)[:1916])
        projected=copy.deepcopy(b);basefactory=next(n for n in a.body if isinstance(n,ast.FunctionDef) and n.name=="_make_contract_candle_ports")
        projected.body=[copy.deepcopy(basefactory) if isinstance(n,ast.FunctionDef) and n.name==basefactory.name else n for n in projected.body]
        for n in projected.body:
            if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=="_SERIES_OBSERVATION_SEAL":assert len(n.value.args)==1 and isinstance(n.value.args[0],ast.Constant) and n.value.args[0].value is None;n.value.args=[]
        projected.body.append(copy.deepcopy(a.body[-1]));assert isinstance(a.body[-1],ast.Delete)
        assert dump(projected)==dump(a)
        factory=next(n for n in b.body if isinstance(n,ast.FunctionDef) and n.name=="_make_contract_candle_ports")
        returns=[n for n in factory.body if isinstance(n,ast.Return)];assert len(returns)==1 and len(returns[0].value.elts)==4
        proof["Store_original_prefix_through1916_RAW_exact"]=True
        proof["private_return4_and_public3_ports"]=True
    elif logical==OWN[1]:
        assert changed=={"_make_candle_original_context","_make_candle_original_context.seal"},changed
        original_factory=next(n for n in a.body if isinstance(n,ast.FunctionDef) and n.name=="_make_candle_original_context")
        original_delete=next(n for n in a.body if isinstance(n,ast.Delete) and "_CANDLE_DATA_ENTRIES_SEAL" in ast.unparse(n))
        projected=copy.deepcopy(b);body=[]
        for n in projected.body:
            if isinstance(n,ast.FunctionDef) and n.name=="_original_candle_store_seal":continue
            if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=="_CANDLE_STORE_COMPLETION" for x in n.targets):continue
            if isinstance(n,ast.FunctionDef) and n.name=="_make_candle_original_context":n=copy.deepcopy(original_factory)
            if isinstance(n,ast.Delete) and "_CANDLE_DATA_ENTRIES_SEAL" in ast.unparse(n):n=copy.deepcopy(original_delete)
            body.append(n)
        projected.body=body;assert dump(projected)==dump(a)
    elif logical==OWN[2]:
        assert not changed,changed
        aa=[dump(x) for x in a.body if not isinstance(x,(ast.Import,ast.ImportFrom))];bb=[dump(x) for x in b.body if not isinstance(x,(ast.Import,ast.ImportFrom))]
        assert bb[:len(aa)]==aa
    else:assert old==new
    unchanged=0
    for name,n in af.items():
        if name in changed:continue
        m=bf[name];assert dump(n)==dump(m)
        assert b"".join(old.splitlines(keepends=True)[n.lineno-1:n.end_lineno])==b"".join(new.splitlines(keepends=True)[m.lineno-1:m.end_lineno])
        unchanged+=1
    if logical==OWN[2]:
        oldassert=[dump(x) for n in af.values() for x in ast.walk(n) if isinstance(x,ast.Assert)];newassert=[dump(x) for name in af for x in ast.walk(bf[name]) if isinstance(x,ast.Assert)];assert oldassert==newassert
        script=next(n.value.value for n in b.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=="_COLD_CANDLE_COMPLETION" for x in n.targets));ast.parse(script);compile(script,"COLD_CANDLE_COMPLETION","exec",dont_inherit=True)
        proof["old_R5_test_functions_RAW_AST_exact"]=len(af);proof["old_test_asserts_exact"]=True;proof["cold_script_compile_only"]=True
    for token in (b"Any",b"cast(",b"noqa",b"type: ignore",b"fmt:"):assert new.count(token)==old.count(token),(logical,token)
    compile(new,logical,"exec",dont_inherit=True)
    aa,bb=old.splitlines(keepends=True),new.splitlines(keepends=True);edits=[]
    for tag,i,j,k,l in difflib.SequenceMatcher(None,aa,bb,autojunk=False).get_opcodes():
        if tag=="equal":continue
        oi,oj=sum(map(len,aa[:i])),sum(map(len,aa[:j]));nk,nl=sum(map(len,bb[:k])),sum(map(len,bb[:l]))
        edits.append({"old_span":[oi,oj],"new_span":[nk,nl],"old_b64":base64.b64encode(old[oi:oj]).decode("ascii"),"new_b64":base64.b64encode(new[nk:nl]).decode("ascii")})
    restored=new
    for x in reversed(edits):
        i,j=x["new_span"];assert restored[i:j]==base64.b64decode(x["new_b64"]);restored=restored[:i]+base64.b64decode(x["old_b64"])+restored[j:]
    assert restored==old
    inverse[logical]={"old":sha(old),"new":sha(new),"whole_RAW_inverse":True,"edits":edits}
    proof["files"][logical]={"old":sha(old),"new":sha(new),"changed_original_functions":sorted(changed),"unchanged_original_functions_RAW_AST":unchanged,"whole_AST_inverse_or_held":True,"whole_RAW_inverse":True}
    if old!=new:patch.extend(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True),new.decode("utf-8").splitlines(keepends=True),fromfile="a/"+logical,tofile="b/"+logical))

co=compile(finals[OWN[0]],OWN[0],"exec",dont_inherit=True);page={x.co_qualname:x.co_firstlineno for x in walkcode(co) if x.co_qualname in ("CandleStore._complete_source_series","CandleStore.add_history")};assert page=={"CandleStore._complete_source_series":892,"CandleStore.add_history":1027}
domain=W/"src/trader_domain/market_source.py";db=domain.read_bytes();assert sha(db)=="3615980f5150700ae6901a24f98e317d175a1446c43b4c84868c416ef17c381e";line=next(x.co_firstlineno for x in walkcode(compile(db,str(domain),"exec",dont_inherit=True)) if x.co_qualname=="_SourceOperations._complete");assert line==803;proof["PAGE_actual_compile_pins"]={**page,"Domain._SourceOperations._complete":line}
oldselectors=json.loads((P/"independent-root-type2-source-review-r5-v1/REMAINING_RUNTIME66_SELECTORS_R5.json").read_text(encoding="utf-8"));selectors=[]
testfile=OWN[2];tree=ast.parse(finals[testfile]);oldtests=functions(ast.parse(originals[testfile]));newtests=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_") and n.name not in oldtests];assert len(newtests)==2
for row in oldselectors["selectors"]:
    logical,name=row["selector"].split("::");n=functions(ast.parse(finals[logical]))[name];selectors.append({**row,"line":n.lineno,"sha256":sha(finals[logical]),"source_path":None})
for n in newtests:
    assert not n.decorator_list;selectors.append({"selector":testfile+"::"+n.name,"line":n.lineno,"literal_cases":1,"literal_parameter_names":[],"literal_values":[],"scope":"R6_NEW_CAUSAL","sha256":sha(finals[testfile])})
assert sum(x["literal_cases"] for x in selectors)==68 and len(selectors)==32
selector_record=save("SELECTORS_R6.json",{"status":"AST_ONLY_RUNTIME_UNCOLLECTED","selectors":selectors,"prior_required_cases":66,"new_cases":2,"total_literal_cases":68,"literal_functions":32,"request":0,"new_cold_cases":"One original subprocess control checks absent AND incomplete refusal, original Source import, completed second-call refusal, then genuine World history/completeness positive. No author subprocess or product execution."})
proof["defining_order"]=["Store constructs same3 operational ports+existing fourth seal with shared keeper object","StoreEOF explicitly seal(None): original observation_methods/flag set and original seal full8 captured, before any Source census","Source's immediate defining helper borrows original seal from earlier read/current/source_context keeper, not mutable sealalias; native metadata checks before attrs","Used immutable Source data default retains seal full8 before Source function/Context census","Source original keeper validates held seal full8, appends ITS own completed Context full8, invokes original Store seal with that SAME row","Store reads actual installed Source keeper metadata only, requires original completed[0] IS supplied row; native4 is NOT invoked/needed atEOF","Store appends Source row in same holder, no None/flag/tuple closure-cell rebind after Source census","Source removes consumed Store sealalias and deletes its used constructors/default alias; saved seal refuses second completion"]
proof["trust_boundary"]="Original defining Source/Store EOF and earlier private-definition retention; absent/incomplete cold foreign preseed and late live-global-pair donation are addressed. Arbitrary fully coherent private-closure/module rewriting before original Source import is not claimed as a new sandbox. Runtime actors/Roots/Tasks/debt are not retained in the metadata holder; collectible function/closure cycle is reported, no weakref callbacks or registry."
proof["private_ABI_exception"]="Same returned port count4; fourth callback accepts optional source_role data. Original Store method phase is now explicit seal(None), same prior point/order. Public3 operational ports/OwnedSeries11/terminal2/callback3 unchanged; no extra port/DTO/map/Root."
proof["no_clock_or_financial_producer_change"]="All old class producer/getter/math/error/abort bodies RAW exact. Original Context callback now held before actual history/stream dispatch; no new Clock/HTTP/StageA call, restamp, favorable coverage, financial actor/write or limit change."
proof_record=save("WHOLE_JOINED5_SCOPE_AND_HANDOFF_PROOF.json",proof);inverse_record=save("WHOLE_JOINED5_BYTE_INVERSE.json",inverse)
pp=E/"SOURCE_CONTEXT_SEAL_ONLY_R6.patch";assert not pp.exists();pp.write_text("".join(patch),encoding="utf-8",newline="\n")
delivery=E/"delivery-joined-r6";assert not delivery.exists();files={}
for logical in ALL:
    p=delivery/logical;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(finals[logical]);assert p.read_bytes()==finals[logical];files[logical]={"path":str(p),"sha256":sha(p.read_bytes()),"bytes":len(p.read_bytes()),"owned_changed":logical in OWN}
    if logical in OWN:assert sha((W/logical).read_bytes())==physical[logical]["sha256"]
freeze=save("SOURCE_FREEZE_SOURCE_CONTEXT_R6.json",{"status":"IMMUTABLE_SOURCE_STATIC_ONLY_TYPE_RUNTIME_REVIEW_PENDING","lease_sha256":sha(LEASE.read_bytes()),"base_R5_freeze":"94d008759b91877956c084aa42192289b48c35a6530d8fa886f97efaf4c7d358","base_R4_held_context":"248d068e7ca0d9a8e028ff8560d59c4fae63e23d00d82d70159f5932ed3eb953","files":files,"owned3":list(OWN),"held2":list(HELD),"physical_before_after":physical,"delivery":str(delivery),"scope_proof":proof_record,"inverse":inverse_record,"patch":{"path":str(pp),"sha256":sha(pp.read_bytes())},"static4_sha256":sha((E/"STATIC4_RESULT.json").read_bytes()),"selectors":selector_record,"PAGE":proof["PAGE_actual_compile_pins"],"remaining":"Root finite source review +actual changed3 strict typing with held2 context, native68/new causal/affected acceptance. Original CND-R5-PRODUCER-01 OPEN evidence preserved; authored repair is not independent closure/runtime pass. No author product imports/Mypy/tests/scanner/Docker/SSH/physical/Git. Phase5OPEN."})
print(json.dumps({"freeze":freeze,"files":{k:v["sha256"] for k,v in files.items()},"proof":proof_record,"patch_sha256":sha(pp.read_bytes()),"selectors":selector_record},indent=2))
