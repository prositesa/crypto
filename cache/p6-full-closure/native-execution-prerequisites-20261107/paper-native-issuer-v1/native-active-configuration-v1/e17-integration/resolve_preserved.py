import ast,hashlib,json,pathlib,subprocess
q=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/e17-integration")
paths=["src/trader/store/runtime.py","src/trader/sys/service/admin_composition.py"]
def funcs(raw):
 tree=ast.parse(raw.decode("utf-8"))
 out={}
 def walk(nodes,prefix=""):
  for n in nodes:
   if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):out[prefix+n.name]=ast.dump(n,include_attributes=False)
   elif isinstance(n,ast.ClassDef):walk(n.body,prefix+n.name+".")
 walk(tree.body); return out
proof={}
for p in paths:
 ours=funcs(subprocess.check_output(["git","show",":2:"+p])); theirs=funcs(subprocess.check_output(["git","show",":3:"+p])); current=funcs(pathlib.Path(p).read_bytes())
 changed=[n for n,v in ours.items() if current.get(n)!=v]
 allowed=["compose_admin"] if p.endswith("admin_composition.py") else ["ExecutionStoreRuntime.__init__","ExecutionStoreRuntime._make_store","ExecutionStoreRuntime.open_writer","ExecutionStoreRuntime.open_paper","ExecutionStoreRuntime.close"]
 assert set(changed)<=set(allowed),(p,changed)
 if p.endswith("runtime.py"):
  for name in ["ExecutionStoreRuntime.startup_call","ExecutionStoreRuntime.configuration_generation","ExecutionStoreRuntime.observe_configuration","ExecutionStoreRuntime.open_paper_repository"]:
   assert current[name]==theirs[name],name
 proof[p]={"changed_ours_functions":changed,"all_other_ours_nodes_exact":True}
hf=subprocess.check_output(["git","show",":2:docs/HANDOFF.md"]).decode("utf-8")
line="UID ordinary DEVELOPMENT integration0957 producer is preserved: conflict stages for HANDOFF/runtime/admin saved under native-active-configuration-v1/e17-integration. Actual Store merged runtime is byte-exact to prior b626 consumer union; all original current Store/Admin functions except intentional compose_admin dependency delta remain exact, and public startup/config-generation/paper-repository methods match delivered0957 exactly. No direct Claude Store edit or copied runtime twin. Actual paired source-current/input/import checks remain required; component3779/3070 receipts do not establish native PAPER/default readiness. Current config source claim still requires explicit node writer releases before edits; TRAIN7 native0.\n\n"
hf=hf.replace("## Now\n\n","## Now\n\n"+line,1)
pathlib.Path("docs/HANDOFF.md").write_text(hf,encoding="utf-8",newline="\n")
(q/"SOURCE_FUNCTION_INVERSE.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
subprocess.run(["git","add","docs/HANDOFF.md",*paths],check=True)
subprocess.run(["git","diff","--check","--cached"],check=True)
print(json.dumps(proof,indent=2))

