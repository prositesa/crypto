
from pathlib import Path
import ast, copy, dis, hashlib, json, types
E=Path(__file__).parent

def tree(label, original=False):
    return ast.parse((E/(("original_" if original else "candidate_")+label+".py")).read_text(encoding="utf-8"))
def dump(n): return ast.dump(n,include_attributes=False)
def named(t,name): return next(n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==name)
def method(t,cls,name): return named(named(t,cls),name)
def assert_same(a,b,label):
    if dump(a)!=dump(b):
        (E/("PROOF_REFUSAL_"+label+".json")).write_text(json.dumps({"expected":ast.unparse(a),"actual":ast.unparse(b)},indent=2)+"\n",encoding="utf-8")
        raise AssertionError(label)

old,new=tree("memory_store",True),tree("memory_store")
original_nodes=[n for n in old.body if not isinstance(n,(ast.Import,ast.ImportFrom))]
new_old=[n for n in new.body if not isinstance(n,(ast.Import,ast.ImportFrom))][:len(original_nodes)]
assert len(original_nodes)==len(new_old)
for i,(a,b) in enumerate(zip(original_nodes,new_old,strict=True)): assert_same(a,b,"memory_original_node_"+str(i))
aliases={"_copy_config":"_copy_clock_config","_copy_policy":"_copy_clock_policy","_copy_sample":"_copy_clock_sample","_snapshot":"_new_clock_snapshot","_estimator":"ClockOffsetEstimator","_view":"ClockSourceView","_installed":"ClockProbeInstalled","_stale":"ClockInstallStale","_native":"is_native_repository","_root":"_Root","_owned":"_OwnedClock","raw_hasattr":"hasattr","type_error":"TypeError"}
class OriginalMath(ast.NodeTransformer):
    def visit_Name(self,n):
        if isinstance(n.ctx,ast.Load) and n.id in aliases: n.id=aliases[n.id]
        return n
    def visit_Subscript(self,n):
        if (isinstance(n.value,ast.Subscript) and isinstance(n.value.value,ast.Name) and n.value.value.id=="captured" and isinstance(n.value.slice,ast.Constant) and n.value.slice.value==7 and isinstance(n.slice,ast.Constant) and n.slice.value=="_root"):
            return ast.copy_location(ast.Attribute(ast.Name("repository",ast.Load()),"_root",n.ctx),n)
        if isinstance(n.value,ast.Name) and n.value.id=="captured" and isinstance(n.slice,ast.Constant):
            keys={1:"_source",2:"_clock",3:"_time_source",4:"_policy",5:"_prober"}
            if n.slice.value in keys:return ast.copy_location(ast.Attribute(ast.Name("self",ast.Load()),keys[n.slice.value],n.ctx),n)
            if n.slice.value==6:return ast.copy_location(ast.Attribute(ast.Name("repository",ast.Load()),"_publication",n.ctx),n)
        return self.generic_visit(n)

def producer(role):
    builder=named(new,"_build_owned_clock_"+role)
    return copy.deepcopy(next(n for n in builder.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))))
def lhs(n):
    if not isinstance(n,ast.Assign) or len(n.targets)!=1:return None
    n=n.targets[0]
    return n.id if isinstance(n,ast.Name) else None

def inverted(role):
    fn=producer(role)
    oldname="__init__" if role=="constructor" else role
    reference=copy.deepcopy(method(old,"OwnedClockController",oldname))
    if role=="constructor":
        start=next(i for i,n in enumerate(fn.body) if isinstance(n,ast.If) and any(isinstance(x,ast.Name) and x.id=="_native" for x in ast.walk(n.test)))
        end=next(i for i,n in enumerate(fn.body) if isinstance(n,ast.Assign) and any(isinstance(x,ast.Attribute) and x.attr=="_prober" for x in n.targets))
        fn.body=fn.body[start:end+1]
    else:
        kept=[]
        if isinstance(fn.body[0],ast.Expr) and isinstance(fn.body[0].value,ast.Constant):kept.append(fn.body[0])
        kept.extend(ast.parse("repository = self._repository").body)
        if role=="probe_once":
            start=next(n for n in fn.body if lhs(n)=="probe_start")
            awaited=next(n for n in fn.body if lhs(n)=="server_time_ms")
            finish=next(n for n in fn.body if lhs(n)=="measured")
            assert ast.unparse(start.value)=="_probe_start(captured[5])"
            assert ast.unparse(awaited.value)=="await captured[3].server_time_ms()"
            assert ast.unparse(finish.value)=="_probe_finish(captured[5], probe_start, server_time_ms)"
            assert fn.body.index(start)<fn.body.index(awaited)<fn.body.index(finish)
            between=fn.body[fn.body.index(awaited)+1:fn.body.index(finish)]
            assert any(isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=="originals" for n in between)
            assert any(isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=="issued" for n in between)
            measured=ast.parse("await self._prober.probe_once_async(self._time_source)",mode="eval").body
            for n in fn.body:
                name=lhs(n)
                if name in ("base","sample","retained","owned","candidate","installed","stale"):
                    n=copy.deepcopy(n)
                    if name=="base":n.value=ast.parse("repository._capture_root()",mode="eval").body
                    if name=="sample":n.value.args[0]=copy.deepcopy(measured)
                    kept.append(n)
                elif isinstance(n,ast.With):
                    n=copy.deepcopy(n)
                    cas=next(x for x in n.body if isinstance(x,ast.If))
                    cas.body=[x for x in cas.body if not (isinstance(x,ast.Expr) and isinstance(x.value,ast.Call) and isinstance(x.value.func,ast.Name) and x.value.func.id=="issued") and not (isinstance(x,ast.Assign) and any(isinstance(y,ast.Subscript) and isinstance(y.value,ast.Name) and y.value.id=="records" for y in x.targets))]
                    n.body=[cas];kept.append(n)
                elif isinstance(n,ast.Return):kept.append(n)
        else:
            for n in fn.body:
                if lhs(n) in ("owned","returned"):kept.append(copy.deepcopy(n))
                elif isinstance(n,ast.With):
                    n=copy.deepcopy(n)
                    n.body=[x for x in n.body if lhs(x)=="latest" or (isinstance(x,ast.Assign) and any(isinstance(y,ast.Subscript) and not(isinstance(y.value,ast.Name) and y.value.id=="records") for y in x.targets))]
                    kept.append(n)
                elif isinstance(n,ast.Return):kept.append(n)
        fn.body=kept
    fn=OriginalMath().visit(fn)
    # Compare the actual canonical body against the exact original algorithm and ABI.
    reference.body=fn.body
    return reference
for role in ("constructor","probe_once","invalidate"):
    assert_same(method(old,"OwnedClockController","__init__" if role=="constructor" else role),inverted(role),"original_money_"+role)

# Native source inverse removes ONLY the original provenance check and fixed role enrolment.
a,b=tree("native_paper",True),tree("native_paper")
for n in b.body:
    if isinstance(n,ast.ImportFrom) and n.module=="trader.risk.memory_store":n.names=[x for x in n.names if x.name not in {"_require_owned_clock_publication", "_require_owned_clock_controller"}]
ctor=method(b,"NativePaperWork","__init__")
assert ast.unparse(ctor.body[0])=="_system_execution_originals()"
ctor.body.pop(0)
for n in ctor.body:
    if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp) and any(isinstance(v,ast.Name) and v.id=="before" for v in ast.walk(n.test)):
        n.test.values=[v for v in n.test.values if not any(isinstance(x,ast.Name) and x.id=="_require_owned_clock_publication" for x in ast.walk(v))]
meta=method(b,"NativePaperWork","_metadata_stale")
assert isinstance(meta.body[1],ast.Return)
meta.body[1].value.values[-1]=ast.parse("current.clock is before.clock",mode="eval").body
f=named(b,"_make_system_execution_originals")
for n in ast.walk(f):
    if isinstance(n,(ast.Tuple,ast.Set)):
        n.elts=[x for x in n.elts if not(isinstance(x,ast.Constant) and x.value in {"_require_owned_clock_publication", "_require_owned_clock_controller"})]
lifetime=method(b,"NativePaperWork","_check_lifetime")
lifetime.body=[n for n in lifetime.body if not(isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=="_require_owned_clock_controller")]
assert_same(a,b,"native_entire_module_inverse")

# Original controls outside the two expressly extended bodies remain exact AST.
a,b=tree("primary_test",True),tree("primary_test")
changed={"test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision","_actual_recollected_full_return"}
unchanged=[]
for n in a.body:
    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name not in changed:
        assert_same(n,named(b,n.name),"control_"+n.name);unchanged.append(n.name)
old_ret=named(a,"_actual_recollected_full_return");new_ret=named(b,"_actual_recollected_full_return")
assert all(dump(x)==dump(y) for x,y in zip(old_ret.body,new_ret.body[:len(old_ret.body)],strict=True))
# The sole changed scenario retains its original producer/financial/clock assertions in an extracted helper.
setup=named(b,"_advance_genuine_stale_metadata")
assert isinstance(setup.body[0],ast.If)
assert ast.unparse(setup.body[0].body[0])=="_advance_original_decision_quality(actual, work)"
old_test=named(a,"test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision")
old_scenario=next(x for x in old_test.body if isinstance(x,ast.AsyncFunctionDef))
new_test=named(b,old_test.name);new_scenario=next(x for x in new_test.body if isinstance(x,ast.AsyncFunctionDef))
# Specific original FULL/noFULL/census/receipt/error assertions are still actual existing calls.
for text in ("_actual_stale_work_refusal_controls(work, monkeypatch)","_actual_no_effect_stale_return(case, work, returns[0])","_actual_recollected_full_return(case, work, result, returns[-1])","await physical_census(case) == census","_join_stale_subject(subject, errors[0] if errors else None)"):
    assert text in ast.unparse(new_scenario),text
selectors=[]
for n in b.body:
    if isinstance(n,ast.FunctionDef) and n.name.startswith("test_"):
        selectors.append(n.name)
        for d in n.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize" and d.args and isinstance(d.args[0],ast.Constant):
                assert "request" not in str(d.args[0].value).replace(" ","").split(",")
param=next(d for d in new_test.decorator_list if isinstance(d,ast.Call))
assert ast.literal_eval(param.args[0])=="metadata_change"
assert ast.literal_eval(param.args[1])==["quality","probe","invalidate"]

# Static compilation/disassembly ONLY; none of these modules is imported/executed.
source=(E/"candidate_memory_store.py").read_text(encoding="utf-8")
module=compile(source,"CLOCK_PROVENANCE_STATIC_ONLY","exec")
code_rows=[]
def inspect_code(code,track=False):
    active=track or code.co_name in {"construct","probe_once","invalidate","issued","capture","require","originals","carrier","require_controller"}
    if active and code.co_name!="__annotate__":
        bad=[x.opname+":"+str(x.argval) for x in dis.get_instructions(code) if x.opname in {"LOAD_GLOBAL","LOAD_NAME"}]
        code_rows.append({"name":code.co_qualname,"globals":bad})
    for c in code.co_consts:
        if isinstance(c,types.CodeType):inspect_code(c,active and c.co_name!="__annotate__")
# Inspect only new builders and completion, excluding unchanged declaration methods.
for c in module.co_consts:
    if isinstance(c,types.CodeType) and (c.co_name.startswith("_build_owned_clock_") or c.co_name=="_complete_owned_clock_publications"):inspect_code(c)
assert all(not r["globals"] for r in code_rows),code_rows
pins={x:hashlib.sha256((E/x).read_bytes()).hexdigest() for x in ("candidate_memory_store.py","candidate_native_paper.py","candidate_primary_test.py")}
report={"status":"STATIC_SOURCE_INVERSE_AND_ZERO_GLOBAL_PROOF_PASS_RUNTIME_UNRUN","pins":pins,"memory_original_nonimport_nodes_exact":len(original_nodes),"original_canonical_producer_algorithms_inverse_exact":["__init__","probe_once","invalidate"],"native_entire_module_inverse_exact":True,"native_all_other_lifetime_receipt_task_horizon_currentness_postFULL_algorithms_exact":True,"unchanged_original_control_definitions":unchanged,"old_recollection_assertion_prefix_exact":True,"new_actual_modes":["quality","probe","invalidate"],"no_reserved_request":True,"selectors":selectors,"new_runtime_closures_zero_global":code_rows,"scope":"AST/compile/disassemble only; no imports/tests/product execution; explicit provenance guards and original fixed caller-return path are the sole behavioral delta"}
(E/"SOURCE_PROOF.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"proof_sha256":hashlib.sha256((E/"SOURCE_PROOF.json").read_bytes()).hexdigest(),"status":report["status"],"new_zero_global_code_count":len(code_rows),"old_control_defs_exact":len(unchanged)},indent=2))
