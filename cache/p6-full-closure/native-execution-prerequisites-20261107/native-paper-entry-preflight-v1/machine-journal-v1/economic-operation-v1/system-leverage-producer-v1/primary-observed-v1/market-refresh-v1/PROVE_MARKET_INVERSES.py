import ast, copy, hashlib, json, subprocess
from pathlib import Path
Q=Path(__file__).parent
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-paper-system-journal")
D=lambda n: ast.dump(n,include_attributes=False)
def functions(t):
    result={}
    def walk(n,path=()):
        for child in ast.iter_child_nodes(n):
            if isinstance(child,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                here=(*path,child.name)
                if isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    if not any(isinstance(d,ast.Name) and d.id=="overload" for d in child.decorator_list):result[".".join(here)]=child
                walk(child,here)
            else:walk(child,path)
    walk(t);return result
class Calls(ast.NodeTransformer):
    def visit_Name(self,n):
        if n.id=="_physical_operation_current":n.id="_economic_operation_current"
        return n
    def visit_Call(self,n):
        self.generic_visit(n)
        if isinstance(n.func,ast.Name) and n.func.id=="cast" and len(n.args)==2 and isinstance(n.args[0],ast.Constant) and n.args[0].value=="_EconomicOperation":return n.args[1]
        return n
allowed={"_economic_task_operation","_economic_transition_operation","_economic_issued","_economic_worker_current","NativePaperFinancialSource.latest","NativePaperFinancialSource.economic_in_task","NativePaperFinancialSource.check_economic_lock","NativePaperFinancialSource._economic_contract_price","NativePaperFinancialSource.economic_operation","NativePaperFinancialSource.economic_installed","NativePaperFinancialSource.enroll_economic","NativePaperFinancialSource.economic_commit_operation","NativePaperFinancialSource._prepare_economic_commit","NativePaperFinancialSource.capture","NativePaperFinancialSource.close","NativePaperFinancialSource.quiesce_economic"}
results={}
for relative,original in [("src/trader/sys/service/paper_financial_source.py","paper_financial_source.original"),("src/trader/adapters/paper/venue.py","venue.original")]:
    before=(Q/original).read_text(encoding="utf-8");after=(W/relative).read_text(encoding="utf-8")
    oldtree,newtree=ast.parse(before),ast.parse(after);old,new=functions(oldtree),functions(newtree)
    changed=[]
    for key,original_node in old.items():
        assert key in new,key
        current=copy.deepcopy(new[key])
        if D(current)==D(original_node):continue
        changed.append(key)
        if relative.endswith("venue.py"):
            assert key in {"PaperVenue._clock","PaperVenue.refresh"},key
            if key.endswith("._clock"):
                assert ast.unparse(current.body[-1])=="return self.market.capture_clock()"
                assert ast.unparse(current.body[0]).startswith("source, methods = _economic_access(self.store)")
                current.body=current.body[-1:]
            else:
                current.body[1].items[0].context_expr=copy.deepcopy(original_node.body[1].items[0].context_expr)
            assert D(current)==D(original_node),key
            continue
        assert key in allowed,key
        current=Calls().visit(current)
        # Changes in annotations are only the explicit distinct operation union.
        current.returns=copy.deepcopy(original_node.returns)
        for a,b in zip(current.args.args,original_node.args.args,strict=True):a.annotation=copy.deepcopy(b.annotation)
        if key=="_economic_task_operation":
            assert ast.unparse(current.body[-1]).endswith("else None")
            assert isinstance(current.body[-2],ast.Assign) and current.body[-2].targets[0].id=="actual"
            current.body[-2:]=[copy.deepcopy(original_node.body[-1])]
        elif key=="_economic_issued":
            current.body=[n for n in current.body if not(isinstance(n,ast.If) and ast.unparse(n.test)=="type(operation) is _MarketOperation")]
        elif key=="_economic_worker_current":
            current.body=[n for n in current.body if not(isinstance(n,ast.If) and ast.unparse(n.test) in {"type(operation) is _MarketOperation","not isinstance(operation, _EconomicOperation)"})]
        elif key.endswith(".economic_in_task"):
            boolean=current.body[-1].value
            boolean.values=[n for n in boolean.values if ast.unparse(n)!="type(economic.operations[task]) is _EconomicOperation"]
        elif key.endswith(".economic_installed"):
            for i,n in enumerate(current.body):
                if isinstance(n,ast.If) and ast.unparse(n.test)=="type(actual) not in {_EconomicOperation, _MarketOperation}":
                    n.test=copy.deepcopy(next(x.test for x in original_node.body if isinstance(x,ast.If) and ast.unparse(x.test)=="type(actual) is not _EconomicOperation"))
                elif isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="actual" and isinstance(n.value,ast.Call) and ast.unparse(n.value.func)=="_economic_issued":current.body[i]=ast.Expr(n.value)
        elif key.endswith(".enroll_economic"):
            assert ast.unparse(current.body[0]).startswith("market = _market_task_operation")
            assert ast.unparse(current.body[1].test)=="market is not None"
            current.body=current.body[2:]
        elif key.endswith("._prepare_economic_commit"):
            assert ast.unparse(current.body[0].test)=="type(operation) is _MarketOperation"
            assert ast.unparse(current.body[1].test)=="not isinstance(operation, _EconomicOperation)"
            current.body=current.body[2:]
        elif key.endswith(".quiesce_economic"):
            for i,n in enumerate(current.body):
                if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=="tasks" for x in n.targets):
                    assert "economic.market_pending" in ast.unparse(n.value)
                    n.value=copy.deepcopy(next(x.value for x in original_node.body if isinstance(x,ast.Assign) and any(isinstance(v,ast.Name) and v.id=="tasks" for v in x.targets)))
            test=current.body[-1].test
            assert isinstance(test,ast.BoolOp)
            test.values=[v for v in test.values if ast.unparse(v)!="economic.market_pending"]
        elif key.endswith(".close"):
            for n in ast.walk(current):
                if isinstance(n,ast.If):
                    n.body=[v for v in n.body if not(isinstance(v,ast.For) and ast.unparse(v.iter)=="economic.market_pending.values()")]
                if isinstance(n,ast.BoolOp):n.values=[v for v in n.values if ast.unparse(v)!="economic.market_pending"]
        elif key.endswith(".latest"):
            assert "_market_task_operation" in ast.unparse(current.body[0].test)
            current.body[0].test=copy.deepcopy(original_node.body[0].test)
        assert D(current)==D(original_node),key
    if relative.endswith("paper_financial_source.py"):assert set(changed)==allowed,(set(changed)^allowed)
    results[relative]={"old_function_count":len(old),"unchanged_functions":len(old)-len(changed),"declared_inverse_exact":changed,"new_functions":sorted(set(new)-set(old)),"sha256":hashlib.sha256((W/relative).read_bytes()).hexdigest()}
# Every old src/test blob outside the two leased source files remains exact.
allold=subprocess.check_output(["git","ls-tree","-r","--name-only","9f8af898f51acc1bdbb8d0ff0765d6b813e4a5a1","src","tests"],cwd=W,text=True,encoding="utf-8").splitlines()
changed_old=subprocess.check_output(["git","diff","--name-only","9f8af898f51acc1bdbb8d0ff0765d6b813e4a5a1","--","src","tests"],cwd=W,text=True,encoding="utf-8").splitlines()
assert set(changed_old)==set(results)|{"src/trader/adapters/paper/state.py"},changed_old
state=(W/"src/trader/adapters/paper/state.py").read_bytes();oldstate=(Q/"state.original").read_bytes();assert state.startswith(oldstate)
results["src/trader/adapters/paper/state.py"]={"whole_original_byte_prefix_exact":True,"sha256":hashlib.sha256(state).hexdigest()}
p=W/"tests/unit/service/test_native_paper_market_refresh.py";tree=ast.parse(p.read_text(encoding="utf-8"));selectors=[];count=0
for node in tree.body:
    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith("test_"):
        selectors.append("tests/unit/service/test_native_paper_market_refresh.py::"+node.name);cases=1
        for dec in node.decorator_list:
            if isinstance(dec,ast.Call) and ast.unparse(dec.func)=="pytest.mark.parametrize":
                names=ast.literal_eval(dec.args[0]);assert "request" not in [x.strip() for x in names.split(",")]
                cases*=len(ast.literal_eval(dec.args[1]))
        count+=cases
assert count==17,count
result={"status":"SOURCE_INVERSE_ONLY_NO_IMPORT_PG_OR_NATIVE","base":"9f8af898f51acc1bdbb8d0ff0765d6b813e4a5a1","modules":results,"all_other_old_src_test_blobs_exact":len(allold)-3,"literal_selectors":selectors,"expected_cases":count,"new_test_sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
(Q/"SOURCE_INVERSES.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result,indent=2))
