from pathlib import Path
import ast
import json
import re
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
HEAD='dd36aa7c840664c53e135b49692234f25c907d0e'
Q=R/'.cache/async-dd3-k3-27'
SELECTORS=(
 'tests/unit/execution/test_async_dispatch_uncertainty.py',
 'tests/unit/execution/test_async_native_publication.py::test_clock_drift_during_native_claim_keeps_sent_without_handoff_or_o2',
 'tests/unit/execution/test_async_native_publication.py::test_system_clock_drift_after_owned_wait_preserves_created_or_sent_truth',
 'tests/unit/execution/test_async_slice_lifecycle.py::test_slice_only_clock_drift_after_publication_never_hands_off_that_slice',
 'tests/unit/execution/test_async_native_publication.py::test_postpublication_cutoff_or_k3_change_never_sends_and_uses_o2',
 'tests/unit/execution/test_engine.py::test_engine_commits_through_the_real_oms_and_native_publication_on_one_store',
 'tests/unit/execution/test_engine.py::test_native_claim_full_history_stays_off_loop_and_late_commit_never_hands_off',
 'tests/unit/execution/test_engine.py::test_whole_chain_stores_the_face_frame_and_the_real_face_sends_it_once',
 'tests/unit/execution/test_execution_tools.py::test_twap_sends_each_slice_once_and_protection_covers_after_each',
 'tests/unit/execution/test_async_native_publication.py::test_real_protection_path_awaits_system_tx1_then_tx2_before_one_stop',
 'tests/unit/execution/test_async_slice_lifecycle.py::test_public_engine_waits_for_slice_open_and_end_without_duplicate_send',
 'tests/unit/execution/test_async_native_publication.py::test_tx1_and_tx2_are_awaited_on_final_record_before_one_real_handoff',
)
assert not Q.exists()
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==HEAD
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
count=0;detail=[]
for selector in SELECTORS:
    name,*parts=selector.split('::'); tree=ast.parse((W/name).read_text(encoding='utf-8'))
    nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')]
    if parts:
        assert len(parts)==1; nodes=[n for n in nodes if n.name==parts[0]]; assert len(nodes)==1,selector
    ncases=0
    for node in nodes:
        cases=1
        for dec in node.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                names=ast.literal_eval(dec.args[0]); names=names.split(',') if isinstance(names,str) else names
                assert 'request' not in [n.strip() for n in names]
                values=dec.args[1]
                if isinstance(values,(ast.List,ast.Tuple)):cases*=len(values.elts)
                else:
                    assert selector=='tests/unit/execution/test_engine.py::test_engine_commits_through_the_real_oms_and_native_publication_on_one_store'
                    assert ast.dump(values)==ast.dump(ast.parse('sorted(NATIVE_CASES)',mode='eval').body)
                    defs=[n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='NATIVE_CASES']
                    assert len(defs)==1 and isinstance(defs[0].value,ast.Dict)
                    keys=tuple(ast.literal_eval(n) for n in defs[0].value.keys)
                    assert keys==('ack','rejected','never_sent'); cases*=3
        ncases+=cases
    detail.append({'selector':selector,'cases':ncases});count+=ncases
assert count==27,(count,detail)
Q.mkdir()
(Q/'SELECTORS.txt').write_text('\n'.join(SELECTORS)+'\n',encoding='utf-8')
(Q/'LITERAL_PREFLIGHT.json').write_text(json.dumps({'head':HEAD,'new15_and_actual_affected12':True,'expected_cases':count,'details':detail,'no_blanket35_replay':True},indent=2)+'\n',encoding='utf-8')
runner=(R/'.cache/async91d-first/runner.py').read_text(encoding='utf-8')
runner,n=re.subn(r'^    assert tuple\(selectors\) == .*$',lambda m:'    assert tuple(selectors) == '+repr(SELECTORS),runner,count=1,flags=re.M);assert n==1
assert runner.count("outcomes['passed']==36")==1
runner=runner.replace("outcomes['passed']==36","outcomes['passed']==27")
ast.parse(runner);(Q/'runner.py').write_text(runner,encoding='utf-8',newline='\n')
import hashlib
pin=hashlib.sha256((Q/'runner.py').read_bytes()).hexdigest()
caller=(R/'.cache/async91d-first/caller.py').read_text(encoding='utf-8')
for name,value in {'RUNNER_SHA':repr(pin),'HEAD':repr(HEAD),'LABEL':repr('P5-ASYNC-DD3-K3-NEW15-AFFECTED12-X86'),'SELECTORS':repr(SELECTORS),'EXPECTED_SELECTORS':repr(SELECTORS)}.items():
    caller,n=re.subn('^'+name+r'=.*$',lambda m,name=name,value=value:name+'='+value,caller,count=1,flags=re.M);assert n==1
caller=caller.replace("'literal_test_cases':36","'literal_test_cases':27").replace("report['outcomes']['passed']==36","report['outcomes']['passed']==27")
ast.parse(caller);(Q/'caller.py').write_text(caller,encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I','-B',str(Q/'runner.py'),'freeze',str(W),str(Q/'frozen-source')],cwd=R,check=True)
print(json.dumps({'head':HEAD,'cases':count,'caller':str(Q/'caller.py'),'state':'PREPARED_NATIVE_UNRUN'}))
