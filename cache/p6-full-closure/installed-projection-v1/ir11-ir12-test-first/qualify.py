"""IR11/12 test-only AST proof. Never imports tests or executes native code."""
import ast
import hashlib
import json
import re
from pathlib import Path
WORK=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
CACHE=Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/installed-projection-v1/ir11-ir12-test-first")
PRE=CACHE/"preimage-37c19c6ed"
SOURCE={
 "tests/unit/service/test_brain_installation.py":"7c1684330d1c66d80cab682f2779cf12159df642817c47b28dff2cc3579fdd90",
 "tests/unit/deploy/test_brain_startup_coordinator.py":"bd01e3acf6b58dfc8de1003440d291e448f824dbddf7ca9a280f8a8ae7f55e9d",
 "tests/unit/deploy/test_brain_runtime_policy.py":"a802cc40093db9646730877e709290b07d3861a6941e9daab42fbf89301ec405",
}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(node):return ast.dump(node,include_attributes=False)
def defs(tree):
 result={}
 for node in tree.body:
  if isinstance(node,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef)):result[node.name]=node
 return result

def literals(tree):
 result={}
 for node in tree.body:
  if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name):result[node.target.id]=node
  elif isinstance(node,ast.Assign):
   for target in node.targets:
    if isinstance(target,ast.Name):result[target.id]=node
 return result

def literal(node):
 if isinstance(node,ast.BinOp):
  left,right=literal(node.left),literal(node.right)
  if isinstance(node.op,ast.Add):return left+right
  if isinstance(node.op,ast.Mult):return left*right
 return ast.literal_eval(node)

inputs=json.loads((PRE/"inputs.json").read_text(encoding="utf-8"))["source"]
for name,pin in inputs.items():
 if name not in SOURCE:assert sha((WORK/name).read_bytes())==pin,name
old_counts={}
new_selectors=[]
count=0
for name,pin in SOURCE.items():
 raw=(WORK/name).read_bytes()
 assert sha(raw)==pin,name
 assert b"\r" not in raw,name
 old_text=(PRE/Path(name).name).read_text(encoding="utf-8")
 text=raw.decode("utf-8")
 old=ast.parse(old_text);current=ast.parse(text)
 olddefs,newdefs=defs(old),defs(current)
 old_counts[name]=len(olddefs)
 for function,node in olddefs.items():
  assert dump(node)==dump(newdefs[function]),(name,function)
  assert ast.get_source_segment(old_text,node)==ast.get_source_segment(text,newdefs[function]),(name,function,"old bytes")
 for key,node in literals(old).items():assert dump(node)==dump(literals(current)[key]),(name,key)
 for function,node in newdefs.items():
  if function in olddefs or not function.startswith("test_"):continue
  new_selectors.append(name+"::"+function)
  size=1
  for decorator in node.decorator_list:
   if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=="parametrize":
    names=ast.literal_eval(decorator.args[0]);names=names.split(",") if isinstance(names,str) else names
    assert all(n.strip()!="request" for n in names)
    assert isinstance(decorator.args[1],(ast.List,ast.Tuple))
    size*=len(decorator.args[1].elts)
  count+=size
 if "deploy/" in name:
  oldmain=old.body[-1];newmain=current.body[-1]
  assert isinstance(oldmain,ast.If) and isinstance(newmain,ast.If)
  assert dump(oldmain.test)==dump(newmain.test)
  branch=newmain.body[0]
  assert isinstance(branch,ast.If)
  assert [dump(node) for node in branch.orelse]==[dump(node) for node in oldmain.body]
  assert ast.literal_eval(literals(current)["_CRASH_CASES"].value)==("recover","unknown-alias","corrupt")
  child=ast.unparse(newdefs["_crash_child_publish"])
  killer=ast.unparse(newdefs["_crash_kill_publisher"])
  assert "real_link = os.link" in child and "real_link(src, dst, **kwargs)" in child
  assert "os.fsync(directory)" in child and "os.read(gate_read, 1)" in child
  assert "os.kill(pid, signal.SIGKILL)" in killer
  assert "os.WIFSIGNALED(status)" in killer and "os.WTERMSIG(status) == int(signal.SIGKILL)" in killer
  assert "os.waitpid(pid, os.WNOHANG)" in ast.unparse(newdefs["_crash_wait"])
  assert "pid = os.fork()" in ast.unparse(newdefs["_crash_restart"])
assert count==9 and len(new_selectors)==2

loader=ast.parse((WORK/"deploy/router/brain_release.py").read_text(encoding="utf-8"))
reader=ast.parse((WORK/"src/trader/sys/service/brain_installation.py").read_text(encoding="utf-8"))
producer_grammar=ast.literal_eval(literals(loader)["_VERSION"].value.args[0])
consumer_grammar=ast.literal_eval(literals(reader)["_VERSION"].value.args[0])
assert producer_grammar==r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
codec=ast.parse((WORK/"tests/unit/service/test_brain_installation.py").read_text(encoding="utf-8"))
positive=defs(codec)["test_core_accepts_actual_release_producer_slot_grammar"]
negative=defs(codec)["test_core_rejects_slots_refused_by_actual_release_producer"]
slots=[literal(node) for node in positive.decorator_list[0].args[1].elts]
bad_slots=[literal(node) for node in negative.decorator_list[0].args[1].elts]
assert slots==["offline-fixture-1","sv-1","s"*64,"1"+"v"*63]
assert bad_slots==["../sv-1","sv/1","sv\\1","/sv-1","1"+"v"*64]
assert all(re.fullmatch(producer_grammar,slot) for slot in slots)
assert not any(re.fullmatch(producer_grammar,slot) for slot in bad_slots)
assert "release_producer._statement(statement)" in ast.unparse(positive)
assert "release_producer._statement(statement)" in ast.unparse(negative)
static=json.loads((CACHE/"final-static.json").read_text(encoding="utf-8"))
assert static["source"]==SOURCE
assert all(item["exit"]==0 for item in static["results"])
coordinator=ast.parse((WORK/"deploy/router/brain_startup_coordinator.py").read_text(encoding="utf-8"))
policy=ast.parse((WORK/"deploy/router/brain_runtime_policy.py").read_text(encoding="utf-8"))
assert "os.link(" in ast.unparse(defs(coordinator)["_replace_entry"])
assert "os.link(" in ast.unparse(defs(policy)["_publish_absent"])
receipt={
 "status":"TEST_ONLY_STATIC_FROZEN_READY_NATIVE_BASELINE_UNRUN","claim":"37c19c6ed","source":SOURCE,
 "production_and_inputs_readonly":{name:pin for name,pin in inputs.items() if name not in SOURCE},
 "preimages":"preimage-37c19c6ed (Root-current UTF8 BOOT_ID sources, not old worker preimages)",
 "old_function_counts_preserved_byte_and_AST_exact":old_counts,
 "all_old_constants_assertions_helpers_root_cases_held":True,
 "old_standalone_main_preserved_as_exact_fallback_AST":True,
 "new_ordinary_selectors":new_selectors,"new_ordinary_literal_cases":count,"reserved_request_names":[],
 "ir11":{"actual_producer_grammar":producer_grammar,"current_consumer_grammar":consumer_grammar,"positive_slots":slots,"invalid_slots":bad_slots,"static_expected_current_RED":4,"not_a_native_result":True,"IMAGE_dependency":"supervisor_image._RELEASE_VERSION also guards program version; ROOT owns separate _SAFEBOX_SLOT repair only BrainRelease.sv after actual baseline"},
 "ir12":{
  "commands":[
   "python -m tests.unit.deploy.test_brain_startup_coordinator --root-native-installation-crash <case>",
   "python -m tests.unit.deploy.test_brain_runtime_policy --root-native-runtime-policy-crash <case>"],
  "cases":["recover","unknown-alias","corrupt"],"expected_control_count_per_case":1,
  "expected_pass_status":["ROOT_INSTALLATION_CRASH_PASS","ROOT_RUNTIME_POLICY_CRASH_PASS"],
  "expected_first_current_fault_event":"L; actual os.link syscall, fsync, blocked child, actual parent SIGKILL, raw waitpid signal9",
  "required_before_facts":"target and generated temporary same actual dev/ino, root0:0/0444, both nlink2; actual synthetic bytes/sha captured",
  "restart":"distinct forked PID after killed publisher reaped; parent os.link never patched; real publish plus actual protected load",
  "oracles":"recover must succeed with nlink1/no owned temporary; unknown third alias/corrupt shared inode must stay HELD and all bytes/custody/names unchanged",
  "future_atomic_safe_event":"S only after publish completed; target nlink1/no temporary before actual SIGKILL; current pinned hardlink baseline must be L",
  "fixture_prefixes":["/run/brain-installation-crash-fixture-","/run/brain-runtime-policy-crash-fixture-"],
  "fixture_removed_required":True,"static_expected_recover_RED":2,"native_baseline_unrun":True,
  "production_release_accepted":False,"provider_executed":False,"readonly_shared_mount_proven":False,"P0_proven":False,
 },
 "static":static["results"],"native_or_Git_or_production_mutation_by_worker":False,
 "next":"ROOT actual first new9codec +6newcrash controls on frozen source. Preserve original failures, then explicit production repair release and affected scope only."
}
out=CACHE/("source-"+SOURCE["tests/unit/service/test_brain_installation.py"][:16]+"-"+SOURCE["tests/unit/deploy/test_brain_startup_coordinator.py"][:16])
out.mkdir(exist_ok=True)
(out/"ready-static.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
(CACHE/"latest.json").write_text(json.dumps({"receipt":str(out/"ready-static.json"),"source":SOURCE},indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({"receipt":str(out/"ready-static.json"),"source":SOURCE,"ordinary_selectors":new_selectors,"ordinary_count":count,"old_function_counts":old_counts},indent=2))
