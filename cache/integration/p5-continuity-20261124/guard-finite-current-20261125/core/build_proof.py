from pathlib import Path
import ast,copy,hashlib,json
P=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
old=ast.parse((P/'fill.before.py').read_text());new=ast.parse((P/'fill.candidate.v3.py').read_text())
names=['_wrong_money_request','_assert_durable_reducing_bindings','_assert_normal_cover','test_delayed_fill_reaches_durable_cover_or_flat']
for name in names:
 a=next(n for n in old.body if isinstance(n,ast.FunctionDef)and n.name==name);b=next(n for n in new.body if isinstance(n,ast.FunctionDef)and n.name==name);assert dump(a)==dump(b)
a=next(n for n in old.body if isinstance(n,ast.FunctionDef)and n.name=='protection_cause');b=next(n for n in new.body if isinstance(n,ast.FunctionDef)and n.name=='protection_cause')
for name in ['captured_plan','captured_submit']:
 x=next(n for n in a.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))and n.name==name);y=next(n for n in b.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))and n.name==name);assert dump(x)==dump(y)
keep=[]
for n in b.body:
 if isinstance(n,ast.Expr)and isinstance(n.value,ast.Constant)and isinstance(n.value.value,str):keep.append(n)
 elif isinstance(n,ast.AnnAssign)and isinstance(n.target,ast.Name)and n.target.id=='rows':keep.append(n)
 elif isinstance(n,ast.Assign)and isinstance(n.targets[0],ast.Name)and n.targets[0].id in ['plan','submit']:keep.append(n)
 elif isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))and n.name in ['captured_plan','captured_submit']:keep.append(n)
 elif isinstance(n,ast.Expr)and isinstance(n.value,ast.Call)and isinstance(n.value.func,ast.Attribute)and n.value.func.attr=='setattr'and len(n.value.args)>1 and isinstance(n.value.args[1],ast.Constant)and n.value.args[1].value in ['plan_protection','submit_protection']:keep.append(n)
keep.append(ast.Return(value=ast.Name(id='rows',ctx=ast.Load())))
assert dump(ast.Module(body=keep,type_ignores=[]))==dump(ast.Module(body=a.body,type_ignores=[]))
inverse=copy.deepcopy(new);addon={'_FiniteThread','_FiniteGuardMonitor','_guard_phase_codes','_FiniteDiagnostic'}
inverse.body=[n for n in inverse.body if not(isinstance(n,(ast.FunctionDef,ast.ClassDef))and n.name in addon)]
imports=[n for n in old.body if isinstance(n,(ast.Import,ast.ImportFrom))]
def aliases(nodes):return {(n.module if isinstance(n,ast.ImportFrom)else'',x.name,x.asname)for n in nodes for x in n.names}
assert aliases(imports)<=aliases([n for n in new.body if isinstance(n,(ast.Import,ast.ImportFrom))])
rebuilt=[];done=False
for n in inverse.body:
 if isinstance(n,(ast.Import,ast.ImportFrom)):
  if not done:rebuilt+=copy.deepcopy(imports);done=True
 elif isinstance(n,ast.If)and isinstance(n.test,ast.Name)and n.test.id=='TYPE_CHECKING':rebuilt.append(copy.deepcopy(next(x for x in old.body if isinstance(x,ast.If)and isinstance(x.test,ast.Name)and x.test.id=='TYPE_CHECKING')))
 elif isinstance(n,ast.FunctionDef)and n.name=='protection_cause':n.args=copy.deepcopy(a.args);n.returns=copy.deepcopy(a.returns);n.body=keep;rebuilt.append(n)
 else:rebuilt.append(n)
inverse.body=rebuilt;assert dump(inverse)==dump(old)
(P/'whole-module.inverse-ast.txt').write_text(dump(inverse)+'\n')
cls=next(n for n in new.body if isinstance(n,ast.ClassDef)and n.name=='_FiniteDiagnostic')
for name in ['sample_native','_economic_callers','_engine_result']:
 x=ast.parse((P/(name+'.legacy.txt')).read_text()).body[0];y=next(n for n in cls.body if isinstance(n,ast.FunctionDef)and n.name==name);assert dump(x)==dump(y)
phase=next(n for n in new.body if isinstance(n,ast.FunctionDef)and n.name=='_guard_phase_codes');targets=next(n.value for n in phase.body if isinstance(n,ast.Return));assert isinstance(targets,ast.Dict)and len(targets.keys)==16
for forbidden in ['cProfile','ThreadPoolExecutor','getprofile','setprofile','set_events']:
 assert not any((isinstance(n,ast.Name)and n.id==forbidden)or(isinstance(n,ast.Attribute)and n.attr==forbidden)for n in ast.walk(new)),forbidden
unit=ast.parse((P/'unit.candidate.py').read_text());tests=[n.name for n in unit.body if isinstance(n,ast.FunctionDef)and n.name.startswith('test_')];assert len(tests)==1
proof={
 'base':'8b5fde8cabbc0b6d086f7b3a01d29a2e659b8fe8','mode':'DIAGNOSTIC_ONLY_NEVER_ACCEPTANCE_MERGE',
 'whole_module_inverse_exact':True,'permanent_original_helper_and_subject_asts_held':names,
 'original_plan_submit_nested_delegates_and_registration_order_held':True,
 'legacy_safe_scalar_method_asts_exact':['sample_native','_economic_callers','_engine_result'],
 'legacy_reference':'752ca78836f9b648b33beb37575df144816e53b3 only these nonprofile methods; its profiler cost remains invalid/UNKNOWN',
 'targets':[ast.unparse(k)+': '+str(v.value)for k,v in zip(targets.keys,targets.values,strict=True)],
 'caps':{'codes':16,'threads':4,'callback_events':1024,'stack_depth_per_code_thread':16,'result_rows':12,'native_proc_samples':2},
 'timing':'Only START/RESUME -> RETURN/YIELD active segments. Timer endpoints are on the same actual callback thread via TLS stack and unique observer thread sequence. Await gaps excluded; nested phases inclusive/nonadditive. Other Tasks using same codes possible; no Task attribution. Unmatched/exceptional/late tails remain UNKNOWN, never completed cost. No queue/JSON CPU inference.',
 'lifetime':'Atomic free-ID use_tool_id acquisition; invalid/busy never register or replace. Disable only own local events, free only own name/id. On3.14 free clears own callbacks/events. Closure is rechecked under the collection lock before mutation, so late callbacks cannot recreate cleared stacks. Separate getter preserves actual cross-thread read despite mypy single-thread field narrowing. No global events/restart_events/getprofile inference.',
 'original_calls':'Guard/engine/economic forwarders original exactly once, same args/result/error; no TPE/worker/Future wrapper, new Task, context manipulation, query, product clock/deadline or outcome change. Monitor captures no args/results/locals/messages; inherited first economic caller uses only bounded original names/enums and releases temporary frame.',
 'unit':{'name':tests[0],'status':'STATIC_ONLY_NOT_RUN','coverage':'two actual bounded Threads/target CPU calls, original returns/error, same-thread nonnegative bounded times; busy/invalid slot cannot replace foreign tool; foreign callback survives own cap and cleanup; unknown unwind tail explicit'},
 'invalid_old_cost':'Guard752 profiler costs discarded. The two fixed proc snapshots remain valid metadata only, no peak/load/speed attribution.',
 'overhead':'NOT_ISOLATED','runtime':'ROOT_UNIT_FIRST_THEN_ONE_CHANGED_NATIVE','phase':'OPEN'}
(P/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
api={'sources':['https://raw.githubusercontent.com/python/cpython/v3.14.8/Modules/_lsprof.c','https://docs.python.org/3.14/library/sys.monitoring.html'],'verified_contract':'CPython3.14 cProfile owns sys.monitoring events, not a getprofile identity. This candidate has no cProfile. use_tool_id atomically refuses busy IDs. START/RESUME/RETURN/YIELD are local events; UNWIND/THROW are not, so they are deliberately unobserved and tails UNKNOWN. free_tool_id clears own events/callbacks in3.14. No global set_events or foreign callback replacement.'}
(P/'api-contract.json').write_text(json.dumps(api,indent=2)+'\n')
print('proof',sha((P/'source-proof.json').read_bytes()),'inverse_exact',True,'targets',len(targets.keys))
