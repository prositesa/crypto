from pathlib import Path
from types import CodeType
from datetime import datetime,UTC
import ast,hashlib,json,sys,traceback
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets");E=Path(__file__).parent
sha=lambda raw:hashlib.sha256(raw).hexdigest()
paths=["src/trader_dash/app.py","tests/architecture/test_tripwires.py"];pins={p:sha((W/p).read_bytes()) for p in paths}
arch=ast.parse((W/paths[1]).read_text(encoding="utf-8"));source=(W/paths[0]).read_text(encoding="utf-8")
names={"_portal_core_function","_http_compiled_names","_http_module_binding_lines","_http_operation_nodes","_http_operation_capture_graph"}
functions=[node for node in arch.body if isinstance(node,ast.FunctionDef) and node.name in names];assert {n.name for n in functions}==names
catalog=next(node for node in arch.body if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="_HTTP_OPERATION_CAPSULES" for t in node.targets))
module=ast.Module(body=[ast.ImportFrom(module="__future__",names=[ast.alias(name="annotations")],level=0),catalog,*functions],type_ignores=[]);ns={"ast":ast,"CodeType":CodeType};exec(compile(ast.fix_missing_locations(module),"<original-pure-capture-AST>","exec"),ns)
results=[];status="PASS_ORIGINAL_PURE_CAPTURE_GRAPH_ONLY"
try:
    original=ns["_http_operation_capture_graph"](source);normalized=ns["_http_operation_capture_graph"](ast.unparse(ast.parse(source)));assert original==normalized
    results.append({"kind":"positive-original+normalized","status":"PASS","capsules":22,"local_capsules":len(original),"graph":original})
    old=E/"original"/paths[0];root_diagnosis=E.parent/"arabic-http-first1-source-order-diagnosis-v1/RESULT.json";diag=json.loads(root_diagnosis.read_text(encoding="utf-8"));assert sha(root_diagnosis.read_bytes())=="28692885717a2dd7bc9b542e4ae39f3e32aa4f69cbb485609305174588384512";assert sha(old.read_bytes())==diag["source_app_sha256"]
    test=next(node for node in arch.body if isinstance(node,ast.FunctionDef) and node.name=="test_http_operation_graph_refuses_same_raw_forward_capture_mutants")
    mutation=[]
    for node in test.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in {"capsules","provider"} for t in node.targets):mutation.append(node)
        if isinstance(node,ast.Expr) and isinstance(node.value,ast.Call) and ast.unparse(node.value.func) in {"tree.body.remove","tree.body.insert"}:mutation.append(node)
    assert len(mutation)==4
    mutation_code=compile(ast.fix_missing_locations(ast.Module(body=mutation,type_ignores=[])),"<original-forward-order-mutation>","exec")
    pairs=[("_HTTP_REQUEST_REFUSED","_HTTP_PUBLIC_REFUSED"),("_HTTP_REQUEST_FAILED","_HTTP_PUBLIC_FAILED"),("_HTTP_ADMIT","_HTTP_STATIC_METADATA"),("_HTTP_STATIC_CHECK","_ASSET_CHECK"),("_HTTP_STATIC_SELECT","_ASSET_SELECT")]
    for consumer,dependency in pairs:
        tree=ast.parse(source);ns.update(tree=tree,consumer=consumer,dependency=dependency);exec(mutation_code,ns);changed=ast.unparse(ast.fix_missing_locations(tree));ns["_http_operation_nodes"](ast.parse(changed));refused=False
        try:ns["_http_operation_capture_graph"](changed)
        except AssertionError as error:
            assert dependency in str(error);refused=True
        assert refused,(consumer,dependency);results.append({"kind":"original-causal-forward-mutant","consumer":consumer,"dependency":dependency,"same22capsulecatalog":True,"status":"REFUSED"})
except BaseException as error:
    status="RED_ORIGINAL_PURE_CAPTURE_GRAPH_ONLY";results.append({"error_type":type(error).__name__,"traceback":traceback.format_exc()})
assert pins=={p:sha((W/p).read_bytes()) for p in paths}
result={"at":datetime.now(UTC).isoformat(),"status":status,"source2":pins,"results":results,"prior_five_forward_diagnosis":"Unchanged original130c/Root2869 reused with exactSHA; no duplicate product run","limits":"Only original selected AST definitions/catalog and original mutation branch executed in stdlib namespace; whole product source compiled toCodeType but never exec/import. Scanner/grants/pytest not run; newARCH6 UNRUN, failed1 priorRED/remaining102UNRUN."};p=E/sys.argv[1];assert not p.exists();p.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps({"sha256":sha(p.read_bytes()),"status":status,"results":results},indent=2));sys.exit(0 if status.startswith("PASS") else 1)
