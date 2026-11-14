from pathlib import Path
import ast,hashlib,json,sys,traceback
from datetime import datetime,UTC
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets")
E=Path(__file__).parent/sys.argv[1];E.mkdir(exist_ok=False)
paths=["src/trader_dash/app.py","src/trader_dash/security.py","tests/unit/dash/test_http_static.py","tests/architecture/test_tripwires.py"]
pins={p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths}
arch=ast.parse((W/paths[3]).read_text(encoding="utf-8"))
names=["_portal_core_class","_portal_core_function","_portal_core_statements","_portal_core_calls","_assert_portal_static_security","_assert_static_native_held_error","_assert_static_fixed_failure_sender","_assert_static_import_capture_order","_assert_definition_verifier_first_call"]
nodes=[node for node in arch.body if isinstance(node,ast.FunctionDef) and node.name in names]
assert sorted(node.name for node in nodes)==sorted(names)
module=ast.Module(body=[ast.ImportFrom(module="__future__",names=[ast.alias(name="annotations")],level=0),*nodes],type_ignores=[])
namespace={"ast":ast}
exec(compile(ast.fix_missing_locations(module),str(W/paths[3])+"::<original-selected-pure-AST>","exec"),namespace)
app_source=(W/paths[0]).read_text(encoding="utf-8");security_source=(W/paths[1]).read_text(encoding="utf-8")
results=[]
try:
    for form,app_text,security_text in [("original",app_source,security_source),("normalized",ast.unparse(ast.parse(app_source)),ast.unparse(ast.parse(security_source)))]:
        namespace["_assert_static_fixed_failure_sender"](app_text)
        namespace["_assert_static_native_held_error"](security_text)
        namespace["_assert_static_import_capture_order"](app_text,security_text)
        namespace["_assert_definition_verifier_first_call"](app_text,security_text)
        results.append({"kind":"positive","form":form,"guards":4,"status":"PASS"})
    original_test=next(node for node in arch.body if isinstance(node,ast.FunctionDef) and node.name=="test_static_capture_cycle_refuses_same_raw_order_and_importer_mutants")
    mutation=next(node for node in original_test.body if isinstance(node,ast.If) and ast.unparse(node.test)=="fault == 'factory-order'")
    mutation_code=compile(ast.fix_missing_locations(ast.Module(body=[mutation],type_ignores=[])),"<original-order-mutant-branch>","exec")
    for fault in ["factory-order","body-anchor","wrapper-exclusion","importer-origin"]:
        tree=ast.parse(app_source if fault=="importer-origin" else security_source)
        namespace.update(tree=tree,fault=fault)
        exec(mutation_code,namespace)
        changed=ast.unparse(ast.fix_missing_locations(tree))
        refused=False
        try:
            namespace["_assert_static_import_capture_order"](changed if fault=="importer-origin" else app_source,security_source if fault=="importer-origin" else changed)
        except AssertionError:
            refused=True
        assert refused,fault
        results.append({"kind":"original-causal-order-mutant","fault":fault,"status":"REFUSED"})
    verifier_test=next(node for node in arch.body if isinstance(node,ast.FunctionDef) and node.name=="test_selected_verifier_guard_refuses_same_raw_pre_dispatch_origin_mutants")
    setup=[node for node in verifier_test.body if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id in {"checker","guard"} for target in node.targets)]
    mutation=next(node for node in verifier_test.body if isinstance(node,ast.If) and ast.unparse(node.test)=="fault == 'late-guard'")
    mutation_code=compile(ast.fix_missing_locations(ast.Module(body=[*setup,mutation],type_ignores=[])),"<original-verifier-mutant-branch>","exec")
    for fault in ["late-guard","class-binding","verifier-code","verifier-closure","receiver-origin","native-fallback","declaring-origin"]:
        tree=ast.parse(security_source);namespace.update(tree=tree,fault=fault)
        exec(mutation_code,namespace)
        changed=ast.unparse(ast.fix_missing_locations(tree));refused=False
        try:
            namespace["_assert_definition_verifier_first_call"](app_source,changed)
        except AssertionError:
            refused=True
        assert refused,fault
        results.append({"kind":"original-causal-verifier-mutant","fault":fault,"status":"REFUSED"})
    status="PASS_ORIGINAL_PURE_SOURCE_AST_ONLY"
except BaseException as error:
    status="RED_ORIGINAL_PURE_SOURCE_AST_ONLY"
    results.append({"error_type":type(error).__name__,"traceback":traceback.format_exc()})
assert pins=={p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths}
result={"at":datetime.now(UTC).isoformat(),"status":status,"source4":pins,"original_helpers":names,"results":results,"qualification":"Selected original pure AST definitions and exact original mutation branch compiled/executed in isolated stdlib ast namespace; no test-module or product imports, scanner/grants not executed, no pytest/native/runtime credit. All103 runtime cases UNRUN."}
(E/"RESULT.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"sha256":hashlib.sha256((E/"RESULT.json").read_bytes()).hexdigest(),"status":status,"results":results},indent=2))
sys.exit(0 if status.startswith("PASS") else 1)
