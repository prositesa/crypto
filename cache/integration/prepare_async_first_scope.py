from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/async91d-first'
assert not Q.exists()
HEAD='91d17a5768ad3033c771d94dfdac354fb5924677'
SELECTORS=(
'tests/unit/execution/test_async_native_publication.py',
'tests/unit/execution/test_async_slice_lifecycle.py',
'tests/unit/execution/test_engine.py::test_whole_chain_stores_the_face_frame_and_the_real_face_sends_it_once',
'tests/unit/execution/test_engine.py::test_engine_commits_through_the_real_oms_and_native_publication_on_one_store',
'tests/unit/execution/test_engine.py::test_actual_engine_async_settlement_keeps_timer_live_and_commits_before_reporting',
'tests/unit/execution/test_engine.py::test_native_machine_submit_retains_actual_read_and_financial_work_until_physical_reap',
'tests/unit/execution/test_engine.py::test_native_claim_full_history_stays_off_loop_and_late_commit_never_hands_off',
'tests/unit/execution/test_engine.py::test_scoped_recovery_filter_precedes_original_primary_outcome_and_release',
'tests/unit/execution/test_execution_tools.py::test_slice_reservation_binds_every_slice_under_one_reservation_never_above_it',
'tests/unit/execution/test_execution_tools.py::test_twap_sends_each_slice_once_and_protection_covers_after_each',
'tests/unit/execution/test_execution_tools.py::test_twap_not_sent_slice_releases_its_share_and_the_rest_continue',
'tests/unit/execution/test_execution_tools.py::test_twap_never_sends_slice_zero_without_its_schedule_on_the_ledger',
'tests/unit/execution/test_execution_tools.py::test_twap_crash_at_cp_t_never_resends_or_reslices',
'tests/unit/execution/test_execution_tools.py::test_restart_replays_the_same_slice_ledger_and_ends_every_open_schedule',
'tests/unit/execution/test_crash_points.py::test_resume_is_refused_while_a_row_of_this_instance_is_in_flight',
'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[M5-04]',
'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[M5-04]',
'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[E14R-R12]',
'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[E14R-R12]',
)
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==HEAD
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
count=0
details=[]
for selector in SELECTORS:
    name,*parts=selector.split('::')
    tree=ast.parse((W/name).read_text(encoding='utf-8'))
    nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')]
    if parts:
        assert len(parts)==1
        nodes=[n for n in nodes if n.name==parts[0].split('[')[0]]
        assert len(nodes)==1,selector
    current=0
    for node in nodes:
        cases=1
        for dec in node.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                names=ast.literal_eval(dec.args[0]); names=names.split(',') if isinstance(names,str) else names
                assert 'request' not in [x.strip() for x in names]
                if not parts or '[' not in parts[0]:
                    values=dec.args[1]
                    if isinstance(values,(ast.List,ast.Tuple)):
                        cases*=len(values.elts)
                    else:
                        assert selector=='tests/unit/execution/test_engine.py::test_engine_commits_through_the_real_oms_and_native_publication_on_one_store'
                        assert ast.dump(values)==ast.dump(ast.parse('sorted(NATIVE_CASES)',mode='eval').body)
                        definitions=[n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='NATIVE_CASES']
                        assert len(definitions)==1 and isinstance(definitions[0].value,ast.Dict)
                        keys=tuple(ast.literal_eval(n) for n in definitions[0].value.keys)
                        assert keys==('ack','rejected','never_sent')
                        cases*=len(keys)
        current+=cases
    count+=current;details.append({'selector':selector,'cases':current})
assert count==36,(count,details)
Q.mkdir()
(Q/'SELECTORS.txt').write_text('\n'.join(SELECTORS)+'\n',encoding='utf-8')
(Q/'LITERAL_PREFLIGHT.json').write_text(json.dumps({'head':HEAD,'selectors':details,'new14_plus_affected22':True,'expected_cases':count,'prior_preparation':'First unknown sorted(NATIVE_CASES) AST refused before freeze/native. Exact original three-key dictionary and literal expression now qualified; no test/import/gate replay.'},indent=2)+'\n',encoding='utf-8')
runner=(R/'.cache/pr48-review2-af8/runner.py').read_text(encoding='utf-8')
runner,n=re.subn(r'^    assert tuple\(selectors\) == .*$',lambda m:'    assert tuple(selectors) == '+repr(SELECTORS),runner,count=1,flags=re.M);assert n==1
start=runner.index('            if selected:\n')
end=runner.index('            scope=matches[0].body\n',start)
extension='''            if selected:
                assert selector in (
                    'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[M5-04]',
                    'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[M5-04]',
                    'tests/hardening/h5/test_mutation_round.py::test_run_row_anchor_occurs_exactly_once_in_its_target[E14R-R12]',
                    'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[E14R-R12]',
                )
                assert selected[2] in ('M5-04','E14R-R12')
                rows=json.loads((source/'tests/hardening/h5/rows/exec.json').read_text(encoding='utf-8'))
                row=next(row for row in rows if row['id']==selected[2])
                assert row['kind']=='RUN'
                module=source/'src'/Path(*row['module'].split('.')).with_suffix('.py')
                text=module.read_text(encoding='utf-8')
                assert text.count(row['anchor'])==1
                compile(text.replace(row['anchor'],row['replacement'],1),str(module),'exec')
'''
runner=runner[:start]+extension+runner[end:]
assert runner.count("outcomes['passed']==2")==1
runner=runner.replace("outcomes['passed']==2",f"outcomes['passed']=={count}")
ast.parse(runner)
(Q/'runner.py').write_text(runner,encoding='utf-8',newline='\n')
runner_sha=hashlib.sha256((Q/'runner.py').read_bytes()).hexdigest()
caller=(R/'.cache/pr48-review2-af8/caller.py').read_text(encoding='utf-8')
values={'WORK':'Path('+repr(str(W))+')','RUNNER_SHA':repr(runner_sha),'HEAD':repr(HEAD),'LABEL':repr('P5-ASYNC-91D-NEW14-AFFECTED22-X86'),'SELECTORS':repr(SELECTORS),'EXPECTED_SELECTORS':repr(SELECTORS)}
for name,value in values.items():
    caller,n=re.subn('^'+name+r'=.*$',lambda m,name=name,value=value:name+'='+value,caller,count=1,flags=re.M);assert n==1,name
caller=caller.replace("'literal_test_cases':2",f"'literal_test_cases':{count}")
caller=caller.replace("report['outcomes']['passed']==2",f"report['outcomes']['passed']=={count}")
ast.parse(caller)
(Q/'caller.py').write_text(caller,encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(Q/'runner.py'),'freeze',str(W),str(Q/'frozen-source')],cwd=R,check=True)
print(json.dumps({'head':HEAD,'cases':count,'caller':str(Q/'caller.py'),'runner_sha256':runner_sha}))
