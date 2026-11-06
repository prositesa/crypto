from pathlib import Path
import ast,copy,hashlib,json,tomllib,difflib
b=Path(__file__).parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tree(p):return ast.parse(p.read_text(encoding="utf-8"))
def dump(n):return ast.dump(n,include_attributes=False)
def named(t):return {n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def assertions(t):return [dump(n) for n in ast.walk(t) if isinstance(n,ast.Assert)]
safe="tests/safebox/test_unrestored_root_runtime.py";script="scripts/linux_uid_peer_fixture.py";mf="src/trader_safebox/data/MANIFEST.toml";new="tests/unit/scaffold/test_uid_peer_filesystem_target.py"
o=tree(b/"originals"/safe);n=tree(b/"files"/safe);old=named(o);cur=named(n);changed="test_native_root_and_unlisted_uid_never_reach_caller_handler_or_init_ack"
assert all(assertions(v)==assertions(cur[k]) for k,v in old.items())
assert all(dump(v)==dump(cur[k]) for k,v in old.items() if k!=changed)
f=copy.deepcopy(cur[changed]);f.args=copy.deepcopy(old[changed].args)
for node in ast.walk(f):
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="target" for t in node.targets):node.value=copy.deepcopy(next(x.value for x in ast.walk(old[changed]) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="target" for t in x.targets)))
assert dump(f)==dump(old[changed])
os=tree(b/"originals"/script);ns=tree(b/"files"/script);a=named(os);c=named(ns);allowed={"validate_plan","_sender","_start_child"}
assert all(dump(v)==dump(c[k]) for k,v in a.items() if k not in allowed)
f=copy.deepcopy(c["_sender"]);f.args=copy.deepcopy(a["_sender"].args)
class SenderInverse(ast.NodeTransformer):
 def visit_Expr(self,node):
  if isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name):
   name=node.value.func.id
   if name=="_sender_check":return None
   if name=="_sender_fds":return ast.parse("_close_inherited(control.fileno())").body[0]
   if name=="_sender_connect":return ast.parse("peer.connect(plan.address)").body[0]
  return self.generic_visit(node)
f=SenderInverse().visit(f);assert dump(f)==dump(a["_sender"])
f=copy.deepcopy(c["validate_plan"])
class PlanInverse(ast.NodeTransformer):
 def visit_BoolOp(self,node):
  if isinstance(node.op,ast.Or) and any(isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and isinstance(x.func.value,ast.Name) and x.func.value.id=="_TARGET" for x in ast.walk(node)):
   return ast.parse("_TARGET.fullmatch(address) is not None",mode="eval").body
  return self.generic_visit(node)
f=PlanInverse().visit(f);assert dump(f)==dump(a["validate_plan"])
f=copy.deepcopy(c["_start_child"])
f.body.pop(0)
trial=f.body[0]
assert isinstance(trial,ast.Try)
trial.body.pop()
wrapped=trial.orelse[0]
assert isinstance(wrapped,ast.Try)
trial.orelse=wrapped.body
for x in ast.walk(trial):
 if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=="_sender":x.args.pop()
assert dump(f)==dump(a["_start_child"])
assert assertions(os)==assertions(ns)
for rel in [safe,script,new]:
 for call in [x for x in ast.walk(tree(b/"files"/rel)) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=="parametrize"]:
  names=ast.literal_eval(call.args[0]);names=names.split(",") if isinstance(names,str) else names
  assert "request" not in [x.strip() for x in names]
origmf=(b/"originals"/mf).read_bytes();oldsha=sha(b/"originals"/safe);newsha=sha(b/"files"/safe);assert origmf.count(oldsha.encode())==1
(b/"files"/mf).write_bytes(origmf.replace(oldsha.encode(),newsha.encode()))
a1=tomllib.loads(origmf.decode());a2=tomllib.loads((b/"files"/mf).read_text(encoding="utf-8"))
for row in a2["file"]:
 if row["path"]==safe:row["sha256"]=oldsha
assert a1==a2
proof={"status":"STATIC_PRESERVATION_PASS_NATIVE_UNRUN","basis_head":"05f6609dceebe0879195c8bcaded268b803ddaa7","old_safe_asserts":len(assertions(o)),"all_old_safe_named_nodes_exact_except_target_lifetime":True,"five_function_exact_after_arg_target_inverse":True,"broker_old_named_nodes_exact_except":sorted(allowed),"abstract_sender_exact_after_private_dispatch_inverse":True,"plan_exact_after_closed_fs_predicate_inverse":True,"broker_old_assertions_exact":True,"start_child_exact_after_private_open_and_finally_inverse":True,"manifest_only_test_sha_changed":True,"manifest_rows":len(a1["file"]),"reserved_request_absent":True}
(b/"PRESERVATION.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
patch=""
for rel in [script,safe,mf,new]:
 old=(b/"originals"/rel).read_text(encoding="utf-8") if (b/"originals"/rel).exists() else ""
 txt=(b/"files"/rel).read_text(encoding="utf-8");patch+="".join(difflib.unified_diff(old.splitlines(True),txt.splitlines(True),fromfile="a/"+rel,tofile="b/"+rel))
(b/"candidate.patch").write_text(patch,encoding="utf-8");print(json.dumps(proof,indent=2))
