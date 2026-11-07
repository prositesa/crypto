import ast,copy,hashlib,json,os,pathlib,subprocess
q=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/codec-event-checkpoint");q.mkdir(parents=True,exist_ok=True)
paths=["src/trader_domain/paper_config.py","src/trader/store/repos/paper.py","src/trader/store/repos/paper_risk.py","tests/unit/service/test_paper_configuration.py"]
class Strip(ast.NodeTransformer):
 def visit_AnnAssign(self,n):
  if isinstance(n.target,ast.Attribute) and n.target.attr=="_configuration_publication":return None
  return self.generic_visit(n)
 def visit_Assign(self,n):
  if any(isinstance(t,ast.Attribute) and t.attr=="_configuration_publication" for t in n.targets):return None
  return self.generic_visit(n)
 def visit_If(self,n):
  if isinstance(n.test,ast.Compare) and any(isinstance(c,ast.Name) and c.id=="PAPER_CONFIGURATION_EVENT_KIND" for c in n.test.comparators):return []
  return self.generic_visit(n)
def funcs(tree):
 out={}
 def walk(nodes,prefix=""):
  for n in nodes:
   if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):out[prefix+n.name]=ast.dump(n,include_attributes=False)
   elif isinstance(n,ast.ClassDef):walk(n.body,prefix+n.name+".")
 walk(tree.body);return out
proof={}
for p in paths[:3]:
 old=funcs(ast.parse(subprocess.check_output(["git","show","d553d543dfbbf2125e6c2a3f06ab043cc2f2378c:"+p]).decode("utf-8")))
 new=funcs(Strip().visit(ast.parse(pathlib.Path(p).read_text(encoding="utf-8"))))
 changed=[n for n,v in old.items() if new.get(n)!=v];assert not changed,(p,changed)
 proof[p]={"old_function_nodes":len(old),"all_old_nodes_exact_after_explicit_only_new_field_and_event_branch_inverse":True}
tree=ast.parse(pathlib.Path(paths[3]).read_text(encoding="utf-8"));count=0;selectors=[]
for node in tree.body:
 if isinstance(node,ast.FunctionDef) and node.name.startswith("test_"):
  cases=1
  for deco in node.decorator_list:
   if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=="parametrize":
    names=ast.literal_eval(deco.args[0]);assert "request" not in names.replace(" ","").split(",")
    cases*=len(ast.literal_eval(deco.args[1]))
  count+=cases;selectors.append(node.name)
assert count==13
env=os.environ.copy();env["PYTHONPATH"]=str(pathlib.Path("src").resolve());v=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.venv/Scripts")
checks=[]
for name,cmd in [("ruff",[str(v/"ruff.exe"),"check",*paths]),("format",[str(v/"ruff.exe"),"format","--check",*paths]),("mypy",[str(v/"mypy.exe"),"--strict",*paths]),("imports",[str(v/"lint-imports.exe")])]:
 r=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT);(q/(name+".log")).write_bytes(r.stdout);checks.append({"name":name,"exit_code":r.returncode})
 if r.returncode:break
proof.update({"checks":checks,"new_literal_cases_UNRUN":count,"selectors":selectors,"input_sha256":{p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest() for p in paths},"native_run":False,"status":"PARTIAL_SOURCE_WIP_NO_ACTIVE_OWNER_OR_ISSUED_PUBLICATION_YET","retained_author_failures":["initial new formatting/magic64 constants","test composite assertion","SQL genesis event scalar typing","new event branch complexity; new-only helper authored, no old function moved"]})
(q/"SOURCE_PROOF.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"checks":checks,"new_cases":count}))
if checks[-1]["exit_code"]:raise SystemExit(1)
p=pathlib.Path("docs/HANDOFF.md");hf=p.read_text(encoding="utf-8");hf=hf.replace("## Now\n\n","## Now\n\nUID native ACTIVE configuration/fees is now PARTIAL SOURCE_WIP after main c75b/branch730 claims and explicit owner releases. Distinct native activation/origin/view canonical DATA +closed separate configuration event are authored; same paper outbox replay/pending kernel verifies original current risk/economic/policy/GENESIS and every profile fee. Old eighteen-field risk/economic math/events are unchanged; Domain/Risk old functions exact, Paper old constructor/reset/consume exact after ONLY new field/event-branch inverse. New13 declared-DATA controls UNRUN; source4 Ruff/format/mypy and actual import32 PASS. Original f1d reviewed/first77 remains frozen/UNRUN; no ACTIVE owner/current view/issued configuration publication exists yet. Next: concrete original compiler/native config-generation issuance, same Runtime worker/physical receipt and actual Collector/StageA/native publication consumption. Runtime-to-Store original paper construction linkage is being resolved without another pool or private Store bypass. TRAIN7 Docker0; all native/default/full acceptance OPEN. Evidence native-active-configuration-v1/codec-event-checkpoint/SOURCE_PROOF.json.\n\n",1)
old=next(x for x in hf.splitlines() if x.startswith("| P5 native PAPER V3 issuer |"));hf=hf.replace(old,"| P5 native PAPER V3 issuer | UID / uid_peer_causal_repair / win-naji; Draft PR149 | RUNNING configuration/fees PARTIAL SOURCE_WIP under c75b/730. Native DATA/distinct closed event+same outbox original-origin/fees replay kernel authored; inverse old algorithms/events exact,4 statics/import32 PASS. New13 DATA cases UNRUN, original first77 frozen/UNRUN. Actual issued activation/physical receipt/compiler/native generation/Collector+StageA consumer next; no ACTIVE/factory claim. TRAIN7 Docker0; S9/guard/prepared/default/full OPEN. |",1)
summary=next(x for x in hf.splitlines() if x.startswith("UID PAPER149 current:"));hf=hf.replace(summary,"UID PAPER149 current: config/fee DATA+distinct event/replay kernel partial source authored and static-qualified; actual owned activation/issued FULL/Collector+StageA consumption remains unfinished. New13 +original77 UNRUN under TRAIN7. Original backend f1d source review remains bounded CLOSED0; no native/default/phase acceptance.",1)
p.write_text(hf,encoding="utf-8",newline="\n")
subprocess.run(["git","diff","--check"],check=True);subprocess.run(["git","add","docs/HANDOFF.md",*paths],check=True);subprocess.run(["git","commit","-m","Add native PAPER configuration DATA and original outbox replay kernel"],check=True);subprocess.run(["git","push","origin","HEAD"],check=True)

