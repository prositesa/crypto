"""Static custody proofs only; neither proposal is imported/executed."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
N=Path(__file__).parent
D=N/'static-repair-v1'
W=R/'.claude/worktrees/run-si9-transport67-87f-a'
HEAD='87f50ba019a0009a2b7a22f5ccf69b3fd6954cc9'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
dump=lambda node:ast.dump(node,include_attributes=False)
def original(path):
    return subprocess.run(['git','show',HEAD+':'+path],cwd=R,capture_output=True,check=True).stdout
def definitions(raw):
    return {n.name:n for n in ast.parse(raw.decode('utf-8')).body if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef))}
def call(stmt,name):
    return isinstance(stmt,ast.Expr) and isinstance(stmt.value,ast.Call) and ast.unparse(stmt.value.func)==name
def save(path,doc):
    assert not path.exists()
    path.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
    return sha(path.read_bytes())

paths=['tests/unit/deploy/test_brain_helper_barrier.py','tests/unit/deploy/test_brain_image.py','tests/safebox/gate/test_web_pins_leaf.py']
rows=[]
old_defs={}; new_defs={}
for path in paths:
    raw=original(path); target=D/(path.replace('/','__')+'.txt'); proposed=target.read_bytes()
    assert (W/path).read_bytes()==raw
    old,new=definitions(raw),definitions(proposed)
    old_defs[path],new_defs[path]=old,new
    changed=[name for name in old if dump(old[name])!=dump(new[name])]
    rows.append({'path':path,'original_sha256':sha(raw),'proposed_sha256':sha(proposed),'changed_original_definitions':changed,'unchanged_original_definitions':len(old)-len(changed),'added_definitions':sorted(new.keys()-old.keys()),'physical_original_held':True})

p=paths[1]; name='test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe'
node=copy.deepcopy(new_defs[p][name]); assert len(node.decorator_list)==1
assert ast.unparse(node.decorator_list[0])=="pytest.mark.usefixtures('marker_diagnostic_output')"
node.decorator_list=[]; assert dump(node)==dump(old_defs[p][name])

p=paths[0]; name='_retire_fixture_children'
node=copy.deepcopy(new_defs[p][name]); emitted=[s for s in node.body if call(s,'_marker_emit')]
assert len(emitted)==2
node.body=[s for s in node.body if not call(s,'_marker_emit')]
assert dump(node)==dump(old_defs[p][name])

name='_acknowledge'; node=copy.deepcopy(new_defs[p][name]); old=old_defs[p][name]
assert len(node.body)==3 and isinstance(node.body[2],ast.Try)
trial=node.body[2]; assert len(trial.body)==3 and call(trial.body[1],'os.kill')
loop=trial.body[2]; assert isinstance(loop,ast.For)
assert ast.literal_eval(loop.iter.args[0])==3
select_assignment=loop.body[3]
assert isinstance(select_assignment,ast.Assign) and ast.unparse(select_assignment.targets[0])=='readable'
select_value=select_assignment.value
assert isinstance(select_value,ast.Subscript) and isinstance(select_value.value,ast.Call)
assert ast.unparse(select_value.value.func)=='select.select' and ast.literal_eval(select_value.value.args[3])==5
marker_assert=next(s for s in loop.body if isinstance(s,ast.Assert))
assert isinstance(marker_assert.test,ast.Name) and marker_assert.test.id=='readable'
marker_assert.test=select_value
tick=[s for s in loop.body if call(s,'owner._helper_tick')]
assert len(tick)==1
loop.target=ast.Name(id='_',ctx=ast.Store())
loop.body=[loop.body[0],loop.body[1],marker_assert,tick[0]]
node.body=[node.body[0],trial.body[1],loop]
assert dump(node)==dump(old)

p=paths[2]; name='test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load'
node=copy.deepcopy(new_defs[p][name]); old=old_defs[p][name]
assert [a.arg for a in node.args.args]==['monkeypatch','capsys']
node.args=copy.deepcopy(old.args)
node.body=[s for s in node.body if not (isinstance(s,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='observation' for t in s.targets))]
pause=next(s for s in node.body if isinstance(s,ast.FunctionDef) and s.name=='pause')
assert call(pause.body[-1],'observation.pause_ended'); pause.body.pop()
trial=next(s for s in node.body if isinstance(s,ast.Try))
assert len(trial.body)==1 and isinstance(trial.body[0],ast.With)
context=trial.body[0]; assert len(context.body)==2 and call(context.body[0],'observed.setattr')
assert call(context.body[1],'decoder.decode_array')
trial.body=[context.body[1]]
assert call(trial.finalbody[-1],'observation.report'); trial.finalbody.pop()
assert dump(node)==dump(old)

statics=json.loads((D/'statics-r2/RESULT.json').read_bytes())
assert len(statics['rows'])==7 and all(x['exit']==0 for x in statics['rows'])
for row in rows: assert statics['before'][row['path']]==statics['after'][row['path']]==row['proposed_sha256']

caller_info=json.loads((N/'CALLER_CUSTODY.json').read_bytes())
caller_original=Path(caller_info['original_path']).read_bytes()
assert sha(caller_original)==caller_info['original_sha256']
(N/'ORIGINAL_BOUNDED_CALLER.py.txt').write_bytes(caller_original)
caller=ast.parse((N/'FAILED2_CALLER_CANDIDATE.py.txt').read_text(encoding='utf-8'))
assert not any(isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='eval' for x in ast.walk(caller))

control=json.loads((N/'ORIGINAL_FAILED_SELECTORS.json').read_bytes())
observed=json.loads((N/'OBSERVATION_SELECTORS.json').read_bytes())
for selector in control+observed:
    path,name=selector.split('::'); name=name.split('[',1)[0]
    assert name in definitions(original(path))
    if path in paths: assert name in new_defs[path]
catalogue=json.loads(original('tests/hardening/h5/rows/gate.json'))
matched=[r for r in catalogue if r['id']=='GATE-SI5-21']
assert len(matched)==1 and matched[0]['kind']=='RUN' and matched[0]['killing']==[observed[0]]
for path in paths:
    for item in ast.walk(ast.parse((D/(path.replace('/','__')+'.txt')).read_text(encoding='utf-8'))):
        if isinstance(item,ast.Call) and isinstance(item.func,ast.Attribute) and item.func.attr=='parametrize' and item.args and isinstance(item.args[0],ast.Constant):
            assert 'request' not in str(item.args[0].value).split(',')

proof={'status':'SOURCE_STATIC_ONLY_UNAPPLIED_UNRUN','base':HEAD,'rows':rows,
       'original_listener_whole_function_AST_exact_after_removing_only_diagnostic_fixture_decorator':True,
       'original_cleanup_whole_function_AST_exact_after_removing_only_entry_and_return_observation':True,
       'original_ack_whole_function_AST_exact_after_removing_observation_and_inlining_same_select_result':True,
       'original_decoder_leaf_whole_function_AST_exact_after_removing_observer_and_same_operation_context':True,
       'original_protocol_wait_seconds':5,'original_protocol_iterations':3,
       'original_marker_child_program_unchanged_AST':dump(old_defs[paths[0]]['_fixture_child'])==dump(new_defs[paths[0]]['_fixture_child']),
       'raw_decode_forwarder':'Same captured original bound method called exactly once per decode; identical returned tuple object or original exception, with bounded observation in finally. No replacement decoder/clock/pause semantics.',
       'source_ownership':'No product/shared/worktree source file changed; cache proposals only.',
       'selectors':{'original_failed':control,'observation_only':observed,'literal_AST_and_original_catalogue_validated':True,'no_reserved_request':True},
       'statics_sha256':sha((D/'statics-r2/RESULT.json').read_bytes()),
       'patch_sha256':sha((D/'OBSERVATION_CANDIDATE.patch').read_bytes()),
       'initial_RED_statics_sha256':sha((N/'statics-r1/RESULT.json').read_bytes())}
proof_sha=save(D/'SOURCE_PROOF.json',proof)
packet={'status':'FROZEN_CACHE_CANDIDATE_STATIC_GREEN_RUNTIME_UNRUN','base':HEAD,
        'patch':str((D/'OBSERVATION_CANDIDATE.patch').relative_to(R)),'patch_sha256':proof['patch_sha256'],
        'source_proof_sha256':proof_sha,'static_result_sha256':proof['statics_sha256'],
        'source_rows':rows,'original_actual_result_sha256':'750d56705bd4113f057123fa78ff929caf68d3682cfc3128e8b248191c77afad',
        'diagnosis_sha256':sha((N/'DIAGNOSIS.json').read_bytes()),
        'caller_proposal_sha256':sha((N/'FAILED2_CALLER_CANDIDATE.py.txt').read_bytes()),
        'caller_inverse_proof_sha256':sha((N/'CALLER_CUSTODY.json').read_bytes()),
        'invocation_template_sha256':sha((N/'INVOCATION_TEMPLATE.json').read_bytes()),
        'current_observation_replaces_initial_only':True,
        'pending':['Root review of proposal and original H5 parameter caller','Root source lease/isolated integration/current pre-gate','Actual Linux-only bounded release; no native/image/RouterOS effects approved'],
        'limits':['Original full67 remains RED; no original pass promoted','Instrumented timings and scheduling are perturbed; diagnostic-only DATA','Current87f terminal CID absence not independently observed; original --rm/source/receipt not substituted for it','Root reported another baseline10.2ms on1b8; artifact not read here and no load/CPU cause inferred']}
packet_sha=save(N/'CURRENT_CANDIDATE.json',packet)
print(json.dumps({'packet_sha256':packet_sha,'source_proof_sha256':proof_sha,'patch_sha256':proof['patch_sha256'],'statics_sha256':proof['statics_sha256'],'rows':rows},indent=2))
