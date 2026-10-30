"""AST-only IR12 repair qualification; never imports production/tests or runs native code."""
import ast
import copy
import hashlib
import json
from pathlib import Path
WORK=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
CACHE=Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/installed-projection-v1/ir12-repair-30b08e17f")
PRE=CACHE/"preimage"
BASE=Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/installed-projection-v1/ir11-ir12-test-first/native-baseline/P6-IR12-CRASH-BASELINE-c82")
SOURCE={"deploy/router/brain_startup_coordinator.py":"82509a1738ae17ea1f45d9c9622cacf663e131fd3fbddacbb031db8b7fae029f","deploy/router/brain_runtime_policy.py":"965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59"}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(node):return ast.dump(node,include_attributes=False)
def defs(tree):
 result={}
 for node in tree.body:
  if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):result[node.name]=node
  elif isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name):result[node.target.id]=node
 return result
inputs=json.loads((PRE/"inputs.json").read_text(encoding="utf-8"))
for name,pin in inputs["source"].items():
 if name not in SOURCE:assert sha((WORK/name).read_bytes())==pin,name
assert sha((BASE/"raw.log").read_bytes())==inputs["baseline_log_sha256"]=="941ee5ca0d1a924235d4fd621df94a0ef226f5ca2b78e6322766e288c9b6641e"
assert sha((BASE/"result.json").read_bytes())==inputs["baseline_result_sha256"]
baseline=json.loads((BASE/"result.json").read_text(encoding="utf-8"))
assert baseline["state"]=="RED_WITH_QUALIFIED_CAUSAL_PROOF" and baseline["exit"]==1
assert baseline["causal_proof_qualified"] is True and baseline["qualified"] is False
assert len(baseline["reports"])==6
for report in baseline["reports"]:
 e=report["evidence"];t=e["after_kill_target"];alias=e["linked_temporary"]
 assert e["fault_event"]=="L" and e["kill_wait_status"]==9
 assert t["nlink"]==alias["nlink"]==2 and (t["dev"],t["ino"])==(alias["dev"],alias["ino"])
 assert t["bytes_hex"]==alias["bytes_hex"] and e["restart_pid"]!=e["killed_pid"]
 assert report["fixture_removed"] is True

changed={"deploy/router/brain_startup_coordinator.py":"_replace_entry","deploy/router/brain_runtime_policy.py":"_publish_absent"}
proof={}
for name,pin in SOURCE.items():
 raw=(WORK/name).read_bytes();assert sha(raw)==pin,name;assert b"\r" not in raw
 text=raw.decode("utf-8");oldtext=(PRE/Path(name).name).read_text(encoding="utf-8")
 current=ast.parse(text);old=ast.parse(oldtext);newdefs=defs(current);olddefs=defs(old)
 for key,node in olddefs.items():
  if key!=changed[name]:
   assert dump(node)==dump(newdefs[key]),(name,key)
   if isinstance(node,(ast.FunctionDef,ast.ClassDef)):
    assert ast.get_source_segment(oldtext,node)==ast.get_source_segment(text,newdefs[key]),(name,key,"bytes")
 assert set(newdefs)-set(olddefs)=={"_rename_new","_RENAME_NOREPLACE"}
 assert ast.literal_eval(newdefs["_RENAME_NOREPLACE"].value)==1
 helper=ast.unparse(newdefs["_rename_new"])
 assert "ctypes.CDLL(None, use_errno=True).renameat2" in helper
 assert "rename.restype = ctypes.c_int" in helper and "ctypes.c_uint" in helper
 assert "ctypes.get_errno() == errno.EEXIST" in helper and "raise FileExistsError" in helper
 assert all(token not in helper for token in ("os.replace(","os.link(","os.rename("))
 assert "rename(directory, name.encode('ascii'), directory, PUBLIC_PATH.name.encode('ascii'), _RENAME_NOREPLACE)" in helper
 if name.endswith("brain_startup_coordinator.py"):
  node=copy.deepcopy(newdefs["_replace_entry"])
  target=next(n for n in node.body if isinstance(n,ast.If) and ast.unparse(n.test)=="prior is None")
  previous=next(n for n in olddefs["_replace_entry"].body if isinstance(n,ast.If) and ast.unparse(n.test)=="prior is None")
  assert ast.unparse(target.body[0])=="_rename_new(directory, name)"
  assert isinstance(target.body[1],ast.Return) and ast.literal_eval(target.body[1].value)==""
  target.body=copy.deepcopy(previous.body)
  assert dump(node)==dump(olddefs["_replace_entry"])
 else:
  node=copy.deepcopy(newdefs["_publish_absent"])
  parent=next(n for n in node.body if isinstance(n,ast.Try));before=next(n for n in olddefs["_publish_absent"].body if isinstance(n,ast.Try))
  assert isinstance(parent.body[-1],ast.With)
  assert ast.unparse(parent.body[-1].body[0])=="_rename_new(directory, name)"
  assert ast.unparse(parent.body[-1].body[1])=="name = ''"
  assert isinstance(parent.finalbody[0].body[0],ast.If)
  assert ast.unparse(parent.finalbody[0].body[0].test)=="name"
  parent.body[-1]=copy.deepcopy(before.body[-1]);parent.finalbody=copy.deepcopy(before.finalbody)
  assert dump(node)==dump(olddefs["_publish_absent"])
 assert "os.link(" not in ast.unparse(newdefs[changed[name]])
 proof[name]={"only_old_function_changed":changed[name],"all_other_old_functions_classes_constants_byte_AST_held":True,"old_AST_restored_after_only_initial_publish_and_owned_temp_state_normalization":True}

static=json.loads((CACHE/"final-static.json").read_text(encoding="utf-8"));assert static["source"]==SOURCE
assert all(item["exit"]==0 for item in static["results"])
# Literal unchanged standalone selectors and cases; do not import/collect tests.
root_commands=["python -m tests.unit.deploy.test_brain_startup_coordinator --root-native-installation-crash <case>","python -m tests.unit.deploy.test_brain_runtime_policy --root-native-runtime-policy-crash <case>"]
for name in ("tests/unit/deploy/test_brain_startup_coordinator.py","tests/unit/deploy/test_brain_runtime_policy.py"):
 tree=ast.parse((WORK/name).read_text(encoding="utf-8"));names={n.name for n in tree.body if isinstance(n,ast.FunctionDef)}
 assert {"_crash_main","_crash_control","_crash_kill_publisher","_crash_restart"}<=names
 for n in tree.body:
  if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="_CRASH_CASES" for t in n.targets):
   assert ast.literal_eval(n.value)==("recover","unknown-alias","corrupt")
policy_tests=ast.parse((WORK/"tests/unit/deploy/test_brain_runtime_policy.py").read_text(encoding="utf-8"))
atomic=next(n for n in policy_tests.body if isinstance(n,ast.FunctionDef) and n.name=="_native_atomic")
assert 'scheduled.setattr(os, "link", insert_winner)' in ast.get_source_segment((WORK/"tests/unit/deploy/test_brain_runtime_policy.py").read_text(encoding="utf-8"),atomic)
receipt={
 "status":"SOURCE_STATIC_FROZEN_READY_NATIVE_REPAIR_UNRUN","claim":"30b08e17f","source":SOURCE,
 "baseline":{"result_sha256":inputs["baseline_result_sha256"],"raw_sha256":inputs["baseline_log_sha256"],"state":baseline["state"],"recover_failed":2,"unknown_corrupt_passed":4,"causal_proof_qualified":True,"qualified":False,"preserved":True},
 "unchanged_inputs":{name:pin for name,pin in inputs["source"].items() if name not in SOURCE},
 "proof":proof,"static":static["results"],
 "mechanism":"Fixed same-directory verified dirFD libc.renameat2(RENAME_NOREPLACE=1), matching existing IMAGE trader_release._rename_new pattern; no new dependency/capability, no initial overwrite fallback, no hard-link window",
 "failure_semantics":"Unavailable/refused native primitive HELD; EEXIST preserves target. Runtime own temporary cleaned only if still named/identity-matched and existing exact-data winner remains idempotent; different/unsafe existing target unchanged. Coordinator existing valid refresh os.replace guard unchanged.",
 "legacy_artifacts":"No broad alias cleanup/recovery added. Preexisting nlink2 artifacts remain HELD; fresh publication atomically avoids generating them.",
 "first_native_commands":root_commands,"first_native_cases":["recover","unknown-alias","corrupt"],"first_native_controls":6,
 "expected_repair_fault_event":"S after fully published/fsynced single-link target, then actual SIGKILL9; no linked temporary. Same frozen tests already implement this alternative.",
 "expected_pass_status":["ROOT_INSTALLATION_CRASH_PASS","ROOT_RUNTIME_POLICY_CRASH_PASS"],
 "fixture_cleanup_required":True,"production_release_accepted":False,"provider_executed":False,"P0_proven":False,"readonly_shared_mount_proven":False,
 "affected_old_root_commands_after_first6":[
  "python -m tests.unit.deploy.test_brain_startup_coordinator --root-native-installation publish-refresh",
  "python -m tests.unit.deploy.test_brain_startup_coordinator --root-native-installation mutation",
  "python -m tests.unit.deploy.test_brain_startup_coordinator --root-native-installation partial-write",
  "python -m tests.unit.deploy.test_brain_runtime_policy --root-native-runtime-policy publish"
 ],
 "old_race_fixture_dependency":"Unchanged policy _native_atomic injects concurrent winner by patching os.link; new renameat2 intentionally never calls it. ROOT must separately qualify/claim hook retarget to real _rename_new boundary before running that old case, preserving payloads/assertions. No dummy production os.link added.",
 "ordinary_scope":"Existing ordinary codec/ABI/composition spies do not exercise the changed atomic native path; no blanket old35/43 rerun requested. ROOT source/image-context/MANIFEST dependency qualification is separate.",
 "next":"ROOT adopt source2/MF, run frozen native6 repair first; then genuinely affected old publish/race controls and same integrated review. No phase acceptance implied.",
 "native_Git_docs_tests_MF_changes_by_worker":False,
}
out=CACHE/("source-"+SOURCE["deploy/router/brain_startup_coordinator.py"][:16]+"-"+SOURCE["deploy/router/brain_runtime_policy.py"][:16]);out.mkdir(exist_ok=True)
(out/"ready-static.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
(CACHE/"latest.json").write_text(json.dumps({"receipt":str(out/"ready-static.json"),"source":SOURCE},indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({"receipt":str(out/"ready-static.json"),"source":SOURCE},indent=2))
