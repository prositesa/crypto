"""Pure static R3 inverse; no test/product imports or execution."""
from pathlib import Path
import ast, base64, difflib, hashlib, json
R=Path(r"\\?\C:\Users\NSDAA\CRYPTO")
W=R/".claude/worktrees/wf_716d3a0b-6d1-1"
E=Path(__file__).parent
B=E.parent.parent
L="tests/unit/ctl/test_stage_a_wiring.py"
def sha(x):return hashlib.sha256(x).hexdigest()
def save(n,o):
 p=E/n;assert not p.exists();p.write_text(json.dumps(o,indent=2)+"\n",encoding="utf-8");return {"path":str(p),"sha256":sha(p.read_bytes())}
def dump(t):return ast.dump(t,include_attributes=False)
def inverse(a,b):
 aa=a.splitlines(keepends=True);bb=b.splitlines(keepends=True);edits=[]
 for tag,i,j,k,l in difflib.SequenceMatcher(None,aa,bb,autojunk=False).get_opcodes():
  if tag=="equal":continue
  x,y=sum(map(len,aa[:i])),sum(map(len,aa[:j]));u,v=sum(map(len,bb[:k])),sum(map(len,bb[:l]));edits.append({"old_span":[x,y],"new_span":[u,v],"old_b64":base64.b64encode(a[x:y]).decode(),"new_b64":base64.b64encode(b[u:v]).decode()})
 restored=b
 for e in reversed(edits):
  u,v=e["new_span"];assert restored[u:v]==base64.b64decode(e["new_b64"]);restored=restored[:u]+base64.b64decode(e["old_b64"])+restored[v:]
 assert restored==a
 return edits
old=(E/"original"/L).read_bytes();new=(E/"candidate"/L).read_bytes();physical=(W/L).read_bytes()
assert sha(old)=="69c71f804ad8707ae343723770cfe7cbdfdaa8d21e22e57ac3f3252dca300f59"
assert sha(new)=="24f5528f42e64967fa2f2acfefd8ecc728342b743bc71a754c75367934ddc89d"
assert sha(physical)=="fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9"
st=json.loads((E/"STATIC1_RESULT.json").read_text(encoding="utf-8"));assert all(x["exit"]==0 and x["sha256"]==sha(new) for x in st["rows"])
block="""    branch_names = ("BRANCH_LEFT", "BRANCH_RIGHT")
    branch_left: object = getattr(monitor.events, branch_names[0])
    branch_right: object = getattr(monitor.events, branch_names[1])
    integer = int
    assert type(branch_left) is integer
    assert type(branch_right) is integer
    branches = branch_left | branch_right
"""
s=new.decode("utf-8");assert s.count(block)==1
s=s.replace(block,"")
s=s.replace("    events = monitor.get_events(tool)\n", "    events = monitor.get_events(tool)\n    branches = monitor.events.BRANCH_LEFT | monitor.events.BRANCH_RIGHT\n", 1)
assert s.count("(branch_left, branched)")==1 and s.count("(branch_right, branched)")==1
s=s.replace("(branch_left, branched)","(monitor.events.BRANCH_LEFT, branched)").replace("(branch_right, branched)","(monitor.events.BRANCH_RIGHT, branched)")
assert s.encode("utf-8")==old
assert dump(ast.parse(s))==dump(ast.parse(old))
a=ast.parse(old);b=ast.parse(new)
af={n.name:n for n in a.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))};bf={n.name:n for n in b.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert [n for n in af if dump(af[n])!=dump(bf[n])]==["_original_history_raises"]
obs=bf["_original_history_raises"]
assert sum(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=="getattr" for n in ast.walk(obs))==2
assert not any(isinstance(n,ast.Attribute) and n.attr in {"BRANCH_LEFT","BRANCH_RIGHT"} for n in ast.walk(obs))
assert not any(isinstance(n,ast.Attribute) and n.attr in {"DISABLE","LINE","f_locals","f_globals"} for n in ast.walk(obs))
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in {"create_task","restart_events","sleep","monotonic_ns","now_utc_ns","read_bracket"} for n in ast.walk(obs))
text=ast.unparse(obs);assert "len(rows) < 32" in text and "len(local_events) < 8" in text
assert "monitor.set_events(tool, events | monitor.events.RAISE)" in text
assert "monitor.set_local_events(tool, code, local_events[code] | branches)" in text
assert "monitor.set_local_events(tool, code, original)" in text
assert "monitor.register_callback(tool, event, saved_callback)" in text
assert "monitor.free_tool_id(tool)" in text
for n in ast.walk(obs):
 if isinstance(n,ast.Return):assert isinstance(n.value,ast.Constant) and n.value.value is None
compile(new,L,"exec",dont_inherit=True)
selected="test_native_stage_a_retains_original_candle_time_across_a_genuine_clock_publication"
assert selected in bf and not bf[selected].decorator_list
functions=0;cases=0
for name,n in af.items():
 if not name.startswith("test_"):continue
 assert dump(n)==dump(bf[name]);functions+=1;count=1
 for d in n.decorator_list:
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":
   names=ast.literal_eval(d.args[0]);names=[s.strip() for s in names.split(",")] if isinstance(names,str) else names;assert "request" not in names;count*=len(ast.literal_eval(d.args[1]))
 cases+=count
for token in (b"Any",b"cast(",b"noqa",b"type: ignore",b"fmt:"):assert old.count(token)==new.count(token)
select=save("SELECTORS_AST_PREFLIGHT.json",{"source_sha256":sha(new),"selectors":[L+"::"+selected],"selected_function_count":1,"selected_literal_case_count":1,"reserved_request":0,"all_old_test_AST_exact":True,"all_StageA_literal_functions":functions,"all_StageA_literal_cases":cases,"runtime":"UNRUN"})
proof=save("R3_EVENT_LOOKUP_SCOPE_PROOF.json",{"status":"STATIC_SOURCE_ONLY","old_R2":sha(old),"new_R3":sha(new),"whole_RAW_and_AST_inverse_to_R2":True,"changed_function":"_original_history_raises","raw_inverse_R2":inverse(old,new),"raw_inverse_physical":inverse(physical,new),"R2_base_scope_proof":{"path":str(B/"R2_OBSERVER_SCOPE_PROOF.json"),"sha256":sha((B/"R2_OBSERVER_SCOPE_PROOF.json").read_bytes())},"event_values":"exact two original 3.14 names fetched once each into object-annotated locals; exact retained int kind asserted before OR/registration; reused locals at all four original sites","setup_lifetime":"new lookup/assertions occur before tool acquisition, so failure cannot leak tool", "event_names":"finite local tuple DATA for genuine capability-name lookup; B009 direct literal refusal retained; no new callback/helper/fallback/config waiver","old_assertions":"All old test assertions/awaits/payloads exact; two diagnostic-only native kind assertions added","monitoring":"global RAISE only; local branches after first qualifying actual Code, max8 codes/max32 rows, same masks/callbacks/tool restoration","runtime":"UNRUN","type":"R2 RED4 f0be retained; R3 no actual type run"})
for name,left in (("R3_EVENT_LOOKUP_ONLY.patch",old),("FULL_OBSERVER_TO_PHYSICAL.patch",physical)):
 p=E/name;assert not p.exists();p.write_text("".join(difflib.unified_diff(left.decode("utf-8").splitlines(keepends=True),new.decode("utf-8").splitlines(keepends=True),fromfile="a/"+L,tofile="b/"+L)),encoding="utf-8",newline="\n")
d=E/"delivery"/L;assert not d.exists();d.parent.mkdir(parents=True);d.write_bytes(new);assert (W/L).read_bytes()==physical
freeze=save("SOURCE_FREEZE.json",{"status":"CACHE_SOURCE_STATIC_ONLY_ROOT_REVIEW_TYPE_AND_ONE_PROBE_PENDING","lease":"2bd4d2ed7a4c673e3caa5435ae5a2f7ad7b9b259b42fd168507d4c6b79368ebd","Root_R3_authorization_checkpoint":"826c422e85c11863d992979c9dd71aab3766feb9","file":{"logical":L,"path":str(d),"sha256":sha(new),"physical_before":sha(physical)},"base_R2":{"source":sha(old),"freeze":"bfb73a9a4b44f219c74e087eac75672720526cbb4e629896d173f7f9b79be67d","actual_type_result":"f0be0febee7ccd13b172eeb16db8da426558aabfec373d4460f0bec04cedfa4e","actual":"RED4 attr-defined 3.14 names under configured 3.13; identity true"},"patch":{"path":str(E/"R3_EVENT_LOOKUP_ONLY.patch"),"sha256":sha((E/"R3_EVENT_LOOKUP_ONLY.patch").read_bytes())},"full_patch":{"path":str(E/"FULL_OBSERVER_TO_PHYSICAL.patch"),"sha256":sha((E/"FULL_OBSERVER_TO_PHYSICAL.patch").read_bytes())},"proof":proof,"selectors":select,"static":{"path":str(E/"STATIC1_RESULT.json"),"sha256":sha((E/"STATIC1_RESULT.json").read_bytes())},"preserved_failed_preparation":"parent STATIC1_RESULT.json + STATIC1_REJECTED_TEST.py; parent first draft retained","remaining":"Root review/type and one original healthy diagnostic; no product repair or runtime acceptance"})
print(json.dumps({"freeze":freeze,"source":sha(new),"proof":proof,"selectors":select},indent=2))
