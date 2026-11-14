from pathlib import Path
import ast, difflib, hashlib, io, json, tokenize
R = Path(r"C:/Users/NSDAA/CRYPTO")
W = R/".claude/worktrees/wf_716d3a0b-6d1-1"
D = Path(__file__).parent
claim_path = R/".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_R14_NATIVE_DEFAULT_QUOTE_CONSUMER6_LEASE.json"
claim = json.loads(claim_path.read_text(encoding="utf-8"))
allowed = {
 "src/trader/risk/inputs.py": {"RiskCollector.__init__", "RiskCollector._instrument"},
 "src/trader/sys/service/runtime_inputs.py": {"RuntimeInputs.__init__", "RuntimeInputs.revoke", "RuntimeInputs._quiesce"},
 "src/trader/sys/service/paper_service.py": {"NativePaperService.__init__", "NativePaperService._start", "NativePaperService._close", "_complete_service_lifetime", "_complete_service_lifetime.original", "_complete_native_paper_service"},
 "tests/unit/risk/test_collector.py": {"_collector", "_reducing_collector"},
 "tests/unit/service/test_runtime_inputs.py": set(),
 "tests/unit/service/test_native_paper_service.py": {"test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph", "test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph.scenario"},
}
def tree_definitions(t):
 out = {}
 def walk(node, path):
  for child in ast.iter_child_nodes(node):
   if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
    name = path + child.name
    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
     out[name] = child
    walk(child, name + ".")
   else:
    walk(child, path)
 walk(t, "")
 return out

def raw_node(source, node):
 start = min([node.lineno, *[n.lineno for n in getattr(node, "decorator_list", ())]])
 return "".join(source.splitlines(keepends=True)[start-1:node.end_lineno])

def skeleton(node):
 # Function bodies are compared separately; only the intended old bodies differ.
 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
  return (type(node).__name__, node.name)
 if isinstance(node, ast.ClassDef):
  return ("ClassDef", node.name, [skeleton(x) for x in node.body if not(isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == "quote_inputs")])
 return ast.dump(node, include_attributes=False)

rows = []; patches = []; selectors = []; same = 0; nonmethod_same = 0; new_tests = 0
for logical, expected in claim["files"].items():
 op = D/"original"/logical; np = D/"candidate"/logical
 old, new, live = op.read_bytes(), np.read_bytes(), (W/logical).read_bytes()
 assert hashlib.sha256(old).hexdigest() == expected, (logical, "ORIGINAL_PIN")
 assert hashlib.sha256(live).hexdigest() == expected, (logical, "PHYSICAL_BASIS_CHANGED")
 os, ns = old.decode("utf-8"), new.decode("utf-8")
 ot, nt = ast.parse(os), ast.parse(ns)
 compile(nt, logical, "exec")  # Code object creation ONLY; never exec/import.
 od, nd = tree_definitions(ot), tree_definitions(nt)
 changed = []; unchanged = []
 for name, n in od.items():
  assert name in nd, (logical, name, "OLD_DEFINITION_REMOVED")
  a = nd[name]
  equal = ast.dump(n, include_attributes=False) == ast.dump(a, include_attributes=False)
  if not equal:
   assert name in allowed[logical], (logical, name, "UNLEASED_BODY_DELTA")
   changed.append(name)
  else:
   assert raw_node(os, n) == raw_node(ns, a), (logical, name, "OLD_RAW_DELTA")
   same += 1; unchanged.append(name)
 # Every old class non-method statement (docstring/decorator data/annotation) remains verbatim.
 old_classes = {n.name: n for n in ast.walk(ot) if isinstance(n, ast.ClassDef)}
 new_classes = {n.name: n for n in ast.walk(nt) if isinstance(n, ast.ClassDef)}
 for name, cls in old_classes.items():
  assert name in new_classes, (logical, name, "CLASS_REMOVED")
  destination = [x for x in new_classes[name].body if not isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
  offset = 0
  for n in cls.body:
   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): continue
   matches = [i for i in range(offset, len(destination)) if ast.dump(n, include_attributes=False) == ast.dump(destination[i], include_attributes=False)]
   assert matches, (logical, name, "OLD_CLASS_STATEMENT_CHANGED")
   actual = destination[matches[0]]; offset = matches[0] + 1
   assert raw_node(os, n) == raw_node(ns, actual), (logical, name, "OLD_CLASS_STATEMENT_RAW_CHANGED")
   nonmethod_same += 1
 # Import movement/additions are explicit. Every original imported name remains.
 def imported(t):
  return {(n.module, a.name, a.asname) for n in ast.walk(t) if isinstance(n, ast.ImportFrom) for a in n.names} | {(None,a.name,a.asname) for n in ast.walk(t) if isinstance(n,ast.Import) for a in n.names}
 assert imported(ot) <= imported(nt), (logical, "OLD_IMPORT_REMOVED")
 def noqas(s):
  return [t.string for t in tokenize.generate_tokens(io.StringIO(s).readline) if t.type == tokenize.COMMENT and "noqa" in t.string]
 assert noqas(os) == noqas(ns), (logical, "SUPPRESSION_DELTA")
 for n in nt.body:
  if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_") and (n.name not in od or n.name in changed):
   selectors.append(logical + "::" + n.name)
   new_tests += int(n.name not in od)
   for decorator in n.decorator_list:
    if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
     assert not(isinstance(decorator.args[0], ast.Constant) and "request" in [s.strip() for s in decorator.args[0].value.split(",")])
 rows.append({"logical":logical,"original_sha256":expected,"candidate_sha256":hashlib.sha256(new).hexdigest(),"old_unchanged_definitions_RAW_AST":unchanged,"explicit_changed_old_definitions":changed,"added_definitions":sorted(nd.keys()-od.keys()),"all_old_class_nonmethod_statements_RAW_AST":True,"old_imports_retained":True,"no_added_suppression":True,"compile_AST_only":True})
 patches.extend(difflib.unified_diff(os.splitlines(keepends=True),ns.splitlines(keepends=True),fromfile="a/"+logical,tofile="b/"+logical))
report={"status":"PASS_BOUNDED_SCOPE_BODY_RAW_AST_PROOF","old_definitions_exact_RAW_AST":same,"old_class_nonmethod_statements_exact_RAW_AST":nonmethod_same,"AST_compiled_modules":6,"new_test_functions":new_tests,"literal_test_selectors":selectors,"rows":rows,"honest_limit":"Explicit changed old definitions/imports/Service operation field are intended integration delta, not claimed old-byte-exact. No whole original changed method AST claim. Full phase, source review, typing and runtime remain OPEN.","dependencies":{"early_view_defining_metadata":"OPEN_ROOT_ASSIGNED_PRODUCER_OWNER","bootstrap_service_port_join":"ROOT_ONLY_OPEN"},"runtime":"UNRUN","mypy":"UNRUN_HOLD"}
(D/"BODY_AND_SCOPE_PROOF_FINAL.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
(D/"CONSUMER6_PRETYPE.patch").write_text("".join(patches),encoding="utf-8",newline="\n")
print(json.dumps({"status":report["status"],"olddefs":same,"class_nodes":nonmethod_same,"newtests":new_tests,"selectors":len(selectors)}))
