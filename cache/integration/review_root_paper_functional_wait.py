from pathlib import Path
import ast
import copy
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/functional-wait-audit-v1'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base='a25c2e964cfd72ffe35e6917df61bd7ee4cbbf76';head='11c343cf2108ee5f8247c34feda08284500e0bc7';carrier='d528e1573fbeb4452ed9d3c73b72d9da8ffe377c';path='tests/unit/service/test_paper_runtime.py'
assert git('rev-parse','HEAD')==carrier and not git('status','--porcelain')
assert git('diff','--name-only',head,carrier).splitlines()==['docs/HANDOFF.md']
tree=ast.parse((W/path).read_text(encoding='utf-8'));old=ast.parse(git('show',base+':'+path))
tree.body=[n for n in tree.body if not isinstance(n,ast.FunctionDef) or n.name!='_functional_native_configuration_settings']
for node in tree.body:
    if isinstance(node,ast.ImportFrom) and node.module in ['trader.config.keys','trader.config.settings']:
        node.names=[a for a in node.names if a.name not in ['PHASE_5_JOURNAL_KEYS','build_settings']]
functional=['test_native_configuration_full_activation_and_same_task_source_read','test_native_configuration_fee_mismatch_rolls_back_and_keeps_initial_failure_fatal','test_closed_optional_configuration_source_preserves_actual_financial_read','test_foreign_registered_backend_refuses_actual_issued_configuration_before_full']
for fn in [n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in functional]:
    if fn.name==functional[0]:
        assert [a.arg for a in fn.args.kwonlyargs]==['_diagnostic_settings'];fn.args.kwonlyargs=[];fn.args.kw_defaults=[]
        assignment=fn.body[0];assert isinstance(assignment,ast.Assign) and isinstance(assignment.value,ast.IfExp)
        assignment.value=assignment.value.body
    for n in ast.walk(fn):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_functional_native_configuration_settings':n.func.id='settings_at'
observer=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_configuration_actual_full_survives_observer_loss_without_active_permission')
assert isinstance(observer.body[0],ast.Assign) and isinstance(observer.body[0].value,ast.IfExp)
observer.body[0].value=observer.body[0].value.orelse
waits=[n for n in ast.walk(observer) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='committed' and n.func.attr=='wait'];assert len(waits)==0
# The callable is passed to the existing asyncio.to_thread, rather than invoked directly.
waits=[n for n in ast.walk(observer) if isinstance(n,ast.Call) and n.args and isinstance(n.args[0],ast.Attribute) and isinstance(n.args[0].value,ast.Name) and n.args[0].value.id=='committed' and n.args[0].attr=='wait'];assert len(waits)==1
assert ast.unparse(waits[0].args[1])=='FUNCTIONAL_JOURNAL_WAIT_MS / 1000';waits[0].args[1]=ast.Constant(value=10)
diag=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_native_configuration_positive_diagnostic_profile')
calls=[n for n in ast.walk(diag) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id==functional[0]];assert len(calls)==1 and len(calls[0].keywords)==1
assert calls[0].keywords[0].arg=='_diagnostic_settings';calls[0].keywords=[]
assert ast.dump(tree)==ast.dump(old)
assert not git('diff',base,head,'--','src','scripts','deploy','deps','config')
review={'status':'CLOSED0_FUNCTIONAL_TEST_PREPARATION_ONLY','reviewer':'Root01a187fc nonauthor UIDfixture','source':head,'carrier':carrier,'independent_whole_test_module_inverse_exact':True,'all_product_inputs_byte_exact':True,'findings':[],'scope':'Registered30s onlynewfunctionalconfigurationcases; observercancel30s, expire500 exact. Original77 unaffected; samepositivebody/assertions withdiagnosticexplicitold500. No datatype, policy, factory or production deadline change.','historical':'Actualdefault500RED3/profile/foreign-tailRED preserved as independent unresolved product-default throughput evidence;30sfunctionalPASS cannot upgrade them.','native_after':'UNRUN current5functionalcases aftercurrentPG; diagnostic500/expire subject not silently broadened.'}
(Q/'INDEPENDENT_ROOT_FUNCTIONAL_WAIT_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))
