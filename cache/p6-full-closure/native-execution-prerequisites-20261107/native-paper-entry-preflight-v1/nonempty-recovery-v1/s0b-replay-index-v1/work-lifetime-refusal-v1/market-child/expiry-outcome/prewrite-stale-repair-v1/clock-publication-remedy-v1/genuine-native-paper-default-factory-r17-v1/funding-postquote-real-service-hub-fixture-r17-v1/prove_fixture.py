"""Bounded AST/byte proof; no product or test execution."""
from pathlib import Path
import ast, base64, copy, difflib, hashlib, json
R=Path(r"\\?\C:\Users\NSDAA\CRYPTO")
W=R/".claude/worktrees/wf_716d3a0b-6d1-1"
E=Path(__file__).parent
L="tests/unit/service/test_native_paper_inputs.py"
TEST="test_funding_code_donation_at_original_quote_return_refuses_before_funding_call"
def sha(b): return hashlib.sha256(b).hexdigest()
def dump(n): return ast.dump(n,include_attributes=False)
def save(name,obj):
 p=E/name;assert not p.exists(),str(p);p.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8");return {"path":str(p),"sha256":sha(p.read_bytes())}
old=(E/"original"/L).read_bytes();new=(E/"candidate"/L).read_bytes()
assert sha(old)=="e93bc2b5ae7d7d305e3ccefba747afbd5267663a7f0862775d567d0c7fc2655a"
assert (W/L).read_bytes()==old
st=json.loads((E/"STATIC1_RESULT.json").read_text(encoding="utf-8"));assert all(r["exit"]==0 and r["source_sha256"]==sha(new) for r in st["rows"])
a,b=ast.parse(old),ast.parse(new);reverted=copy.deepcopy(b)
af={n.name:n for n in a.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};bf={n.name:n for n in b.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
fixture=bf["_factory_case"]
assert fixture.args.kwarg is None and [x.arg for x in fixture.args.kwonlyargs]==["ready_quotes"] and dump(fixture.args.kw_defaults[0])==dump(ast.Constant(False))
assert sum(isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=="ready_quotes" for n in ast.walk(fixture))==1
branch=next(n for n in ast.walk(fixture) if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=="ready_quotes")
assert ast.unparse(branch.body[0])=="market = service.market_runtime"
assert ast.unparse(branch.body[1])=="assert market is not None"
assert ast.unparse(branch.body[2])=="await market.hub.start()"
assert ast.unparse(branch.body[3])=="deadline = rig.clock.monotonic_ns() + service_cases.FUNCTIONAL_NS"
public=(W/"tests/unit/service/test_native_paper_service.py").read_bytes();pa=ast.parse(public)
pub=next(n for n in pa.body if isinstance(n,ast.AsyncFunctionDef) and n.name=="_public")
block=next(n for n in ast.walk(pub) if isinstance(n,ast.AsyncWith) and any(isinstance(x,ast.Assign) and ast.unparse(x)=="deadline = rig.clock.monotonic_ns() + FUNCTIONAL_NS" for x in n.body))
idx=next(i for i,n in enumerate(block.body) if isinstance(n,ast.Assign) and ast.unparse(n)=="deadline = rig.clock.monotonic_ns() + FUNCTIONAL_NS")
origseq=block.body[idx-1:idx+7]
assert len(origseq)==8 and len(branch.body[2:])==8
class Template(ast.NodeTransformer):
 def visit_Attribute(self,n):
  if isinstance(n.value,ast.Name) and n.value.id=="public" and n.attr=="hub":return ast.Attribute(value=ast.Name(id="market",ctx=ast.Load()),attr="hub",ctx=ast.Load())
  return self.generic_visit(n)
 def visit_Name(self,n):
  if n.id in ("FUNCTIONAL_NS","BTC"):return ast.Attribute(value=ast.Name(id="service_cases",ctx=ast.Load()),attr=n.id,ctx=n.ctx)
  return n
assert [dump(Template().visit(copy.deepcopy(n))) for n in origseq]==[dump(n) for n in branch.body[2:]]
class Undo(ast.NodeTransformer):
 def __init__(self):self.fixture=0;self.branch=0;self.call=0
 def visit_AsyncFunctionDef(self,n):
  if n.name=="_factory_case":
   assert [x.arg for x in n.args.kwonlyargs]==["ready_quotes"];n.args.kwonlyargs=[];n.args.kw_defaults=[];self.fixture+=1
  return self.generic_visit(n)
 def visit_If(self,n):
  if isinstance(n.test,ast.Name) and n.test.id=="ready_quotes":self.branch+=1;return None
  return self.generic_visit(n)
 def visit_Call(self,n):
  if isinstance(n.func,ast.Name) and n.func.id=="_factory_case" and n.keywords:
   assert len(n.keywords)==1 and n.keywords[0].arg=="ready_quotes" and dump(n.keywords[0].value)==dump(ast.Constant(True));n.keywords=[];self.call+=1
  return self.generic_visit(n)
u=Undo();reverted=u.visit(reverted);assert (u.fixture,u.branch,u.call)==(1,1,1);assert dump(a)==dump(reverted)
changed=[name for name in af if dump(af[name])!=dump(bf[name])];assert changed==["_factory_case",TEST]
oldasserts=[dump(n) for n in ast.walk(a) if isinstance(n,ast.Assert)];newasserts=[dump(n) for n in ast.walk(reverted) if isinstance(n,ast.Assert)];assert oldasserts==newasserts
oldlines=old.splitlines(keepends=True);newlines=new.splitlines(keepends=True);edits=[]
for tag,i,j,k,l in difflib.SequenceMatcher(None,oldlines,newlines,autojunk=False).get_opcodes():
 if tag=="equal":continue
 oi,oj=sum(map(len,oldlines[:i])),sum(map(len,oldlines[:j]));nk,nl=sum(map(len,newlines[:k])),sum(map(len,newlines[:l]));edits.append({"old_span":[oi,oj],"new_span":[nk,nl],"old_b64":base64.b64encode(old[oi:oj]).decode(),"new_b64":base64.b64encode(new[nk:nl]).decode()})
back=new
for e in reversed(edits):
 k,l=e["new_span"];assert back[k:l]==base64.b64decode(e["new_b64"]);back=back[:k]+base64.b64decode(e["old_b64"])+back[l:]
assert back==old
for marker in (b"Any",b"cast(",b"noqa",b"type: ignore",b"fmt:"):assert old.count(marker)==new.count(marker)
compile(new,L,"exec",dont_inherit=True)
selected=[];allcases=0
for name,f in bf.items():
 if not name.startswith("test_"):continue
 size=1
 for dec in f.decorator_list:
  if not isinstance(dec,ast.Call) or not isinstance(dec.func,ast.Attribute) or dec.func.attr!="parametrize":continue
  names=ast.literal_eval(dec.args[0]);names=names.split(",") if isinstance(names,str) else names;assert "request" not in names
  values=ast.literal_eval(dec.args[1]);size*=len(values)
  if name==TEST:assert names==["target"] and values==["funding","core_guard","store_canonical"]
 allcases+=size
 if name==TEST:selected=[{"selector":L+"::"+name+"["+target+"]","target":target} for target in ("funding","core_guard","store_canonical")]
assert len(selected)==3
scope=save("WHOLE_SCOPE_AND_ORIGINAL_PUBLIC_PATTERN_PROOF.json",{"mode":"AST/compile-only, no product imports/test execution","old_sha256":sha(old),"new_sha256":sha(new),"whole_AST_inverse":True,"whole_RAW_inverse":True,"raw_edits":edits,"changed_functions":changed,"original_assert_nodes_retained":len(oldasserts),"original_errors_handlers_cleanup_donor_restore_AST_held":True,"original_public_template":{"path":str(W/"tests/unit/service/test_native_paper_service.py"),"sha256":sha(public),"exact_AST_template_after_only_owned_hub_and_import_qualification":True},"default_false_all_other_callers_unchanged":True,"one_ready_keyword_call":True,"requested_funding_cases":3,"all_file_literal_functions":len([n for n in bf if n.startswith("test_")]),"all_file_literal_cases":allcases,"reserved_request":0,"runtime":"UNRUN"})
selectors=save("SELECTORS_AST_PREFLIGHT.json",{"scope":"Requested changed funding test only; Root combines prior unrun4 separately","source_sha256":sha(new),"selectors":selected,"literal_param_names":["target"],"literal_cases":3,"reserved_request":0,"prior_file_literal_cases":allcases,"all_existing_decorators_unchanged":True,"collection":"UNRUN"})
p=E/"FIXTURE_READY_QUOTES_ONLY.patch";assert not p.exists();p.write_text("".join(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True),new.decode("utf-8").splitlines(keepends=True),fromfile="a/"+L,tofile="b/"+L)),encoding="utf-8",newline="\n")
d=E/"delivery"/L;d.parent.mkdir(parents=True,exist_ok=True);assert not d.exists();d.write_bytes(new)
assert (W/L).read_bytes()==old
freeze=save("SOURCE_FREEZE.json",{"status":"CACHE_ONLY_SOURCE_STATIC; ROOT_TYPE_RUNTIME_PENDING","lease":"58295ba1416c91a582ff59d53131e07c3c842e64e7404a272991a418d3dbc6cf","files":{L:{"path":str(d),"sha256":sha(new),"bytes":len(new),"before_sha256":sha(old)}},"physical_before_after_sha256":sha(old),"patch":{"path":str(p),"sha256":sha(p.read_bytes())},"proof":scope,"selectors":selectors,"static":{"path":str(E/"STATIC1_RESULT.json"),"sha256":sha((E/"STATIC1_RESULT.json").read_bytes())},"actual_original_failure":"fa4ce471f712f96ca0b41cd221737ddd5df51f1c3c22c0ed0da33bec1d9645dd preserved; previous selected16 9PASS1FAIL6UNRUN, no new runtime claim","remaining":"Root current strict1 typing then changed funding3 and prior unrun4; prior9PASS evidence scoped, no replay claim; Phase5 OPEN."})
print(json.dumps({"freeze":freeze,"source":sha(new),"patch":sha(p.read_bytes()),"proof":scope,"selectors":selectors},indent=2))
