from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/functional-wait-audit-v1/same-core-rows-remedy'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base='0a1ae7fcbee36d19c315fcaa9aefa0d9a58cb80f';head='15430a826628243b51ad9b0c3c4d496ba52e90ef';current=git('rev-parse','HEAD');path='tests/unit/service/test_paper_runtime.py'
assert current==head or git('diff','--name-only',head,current).splitlines()==['docs/HANDOFF.md']
assert not git('status','--porcelain') and not git('diff',base,head,'--','src','scripts','deploy','deps','config')
old=ast.parse(git('show',base+':'+path));new=ast.parse((W/path).read_text(encoding='utf-8'))
oldby={n.name:n for n in old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};newby={n.name:n for n in new.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
allowed={'_functional_native_configuration_settings','_existing_financial_store','test_configuration_actual_full_survives_observer_loss_without_active_permission','test_native_configuration_full_activation_and_same_task_source_read','test_native_configuration_fee_mismatch_rolls_back_and_keeps_initial_failure_fatal','test_closed_optional_configuration_source_preserves_actual_financial_read','test_foreign_registered_backend_refuses_actual_issued_configuration_before_full'}
assert oldby.keys()==newby.keys()
for name,node in oldby.items():
    if name not in allowed:assert ast.dump(node)==ast.dump(newby[name]),name
fixture=newby['_existing_financial_store'];assert isinstance(fixture,ast.FunctionDef)
assert fixture.args.kwonlyargs[-1].arg=='configuration_rows' and ast.unparse(fixture.args.kw_defaults[-1])=='()'
fixture.args.kwonlyargs.pop();fixture.args.kw_defaults.pop()
target=[]
for n in ast.walk(fixture):
    for _,items in ast.iter_fields(n):
        if isinstance(items,list):
            for i,item in enumerate(items):
                if isinstance(item,ast.If) and ast.unparse(item.test)=='configuration_rows':target.append((items,i,item))
assert len(target)==1;items,index,branch=target[0]
assert 'prior.startup_call(seed_configuration)' in ast.unparse(branch)
assert '_seed_data(writer, document, clock)' in ast.unparse(branch)
items.pop(index);assert ast.dump(fixture)==ast.dump(oldby['_existing_financial_store'])
helper=ast.unparse(newby['_functional_native_configuration_settings']);assert 'return (build_settings(base.bootstrap, rows), rows)' in helper
for name in allowed-{'_functional_native_configuration_settings','_existing_financial_store'}:
    def nested(fn):return {n.name:ast.dump(n) for n in ast.walk(fn) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n is not fn}
    assert nested(oldby[name])==nested(newby[name]),name
review={'status':'CLOSED0_SAME_CORE_CONFIG_ROW_FIXTURE_DELTA','reviewer':'Root01a187fc nonauthor UIDfixture','source':head,'carrier':current,'findings':[],'independent_checks':['Every other top-level node exact','Whole original financial fixture inverse exact after optional defaultempty typedrows+only originalaudited seed branch removal','All nested scenario/observer/assertion functions in5affected testnodes exact','Product/scripts/deploy/config/dependency bytes exact','Same concrete ConfigRowtuple goes to original build_settings and original _seed_data inside same priorCore actual startup loan before originalGENESIS; defaultempty oldpaths retained'],'limits':'Original d528 ORIGINAL_LOAD_CHANGED pre-subject RED retained. Native functional5 UNRUN; default500 production/profile RED remains independently OPEN, no gate/phase acceptance.'}
(Q/'INDEPENDENT_ROOT_SAME_CORE_ROWS_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))
