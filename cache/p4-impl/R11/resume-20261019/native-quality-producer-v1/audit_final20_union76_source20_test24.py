"""Audit completed disjoint20 and source/ID reuse56; never relabel the old RED."""
from collections import Counter
from pathlib import Path
import ast
import hashlib
import json
import re
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
RUN=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-FINAL20/run-0001'
OLD=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-MATRIX76/run-0001'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
bundle_path=HERE/'candidate-bundle-source20-test24-pinned.json'
assert sha(bundle_path)=='f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e'
bundle=json.loads(bundle_path.read_bytes())
old_bundle=json.loads((HERE/'candidate-bundle-source20-test21-pinned.json').read_bytes())
freeze_path=HERE/'quality-runtime76-fresh-root-v21.json'
assert sha(freeze_path)=='eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
freeze=json.loads(freeze_path.read_bytes())
old_audit_path=HERE/'matrix76-source20-test21-completed-RED-audit.json'
assert sha(old_audit_path)=='b263cf8861096f468caaa1aadcc61f49c0e0d58464e77e833c19d8ad552db734'
old_audit=json.loads(old_audit_path.read_bytes())
assert sha(OLD/'run.log')==old_audit['raw_sha256']
raw=(RUN/'run.log').read_text(encoding='utf-8')
markers=[json.loads(line.split(' ',1)[1]) for line in raw.splitlines() if line.startswith('QUALITY-FINAL20-RESULT ')]
assert len(markers)==1
inner=markers[0]['receipt']
assert hashlib.sha256((json.dumps(inner,indent=2)+'\n').encode()).hexdigest()==markers[0]['sha256']
report=inner['pytest_report']
assert inner['expected_cases']==20 and inner['pytest_exit']==0
assert report['exit_status']==0 and report['outcomes']=={'passed':20}
assert report['deselected']==0 and report['failures']==[] and report['skips']=={}
assert all(inner['source_stable'].values())
assert inner['bundle_sha256']==sha(bundle_path) and inner['freeze_sha256']==sha(freeze_path)
repaired=re.findall(r'^(tests/[^\n]+?) PASSED\s*$',raw,flags=re.MULTILINE)
assert len(repaired)==len(set(repaired))==20 and set(repaired)==set(old_audit['unique_fail_ids'])
passed56=old_audit['unique_pass_ids']
assert len(passed56)==len(set(passed56))==56 and not set(passed56)&set(repaired)
all76=sorted(set(passed56)|set(repaired))
assert len(all76)==76 and 'collected 20 items' in raw and '20 passed' in raw
old_tree=ast.parse((HERE/'candidates-v21/tests/unit/ctl/test_native_quality_producer.py').read_bytes())
tree=ast.parse((HERE/'candidates-v24/tests/unit/ctl/test_native_quality_producer.py').read_bytes())
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate')
body=[]
for n in fn.body:
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='mutated':
        n=ast.Assign(targets=[n.target],value=n.value)
    elif isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='copied':
        continue
    elif isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='original_copy' for t in n.targets):
        continue
    elif isinstance(n,ast.Assert) and any(ast.dump(n.test)==ast.dump(ast.parse(v,mode='eval').body) for v in ('copied == [True]','original_copy is _copy_native_history')):
        continue
    body.append(n)
fn.body=body
block=next(n for n in fn.body if isinstance(n,ast.With))
block.body=[n for n in block.body if not (isinstance(n,ast.FunctionDef) and n.name=='copied_history')
            and not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and len(n.value.args)>1 and isinstance(n.value.args[1],ast.Constant) and n.value.args[1].value=='_copy_native_history')]
hook=next(n for n in block.body if isinstance(n,ast.FunctionDef) and n.name=='changed')
guards=[n for n in hook.body if isinstance(n,ast.If) and any(ast.dump(n.test)==ast.dump(ast.parse(v,mode='eval').body) for v in ('slot.pending is None','not copied or mutated'))]
assert len(guards)==2
for guard in guards:
    hook.body.remove(guard)
assert ast.dump(tree,include_attributes=False)==ast.dump(old_tree,include_attributes=False)
for name,row in bundle['paths'].items():
    assert sha(HERE/'candidates-v24'/name)==row['candidate_sha256']
    if name!='tests/unit/ctl/test_native_quality_producer.py':
        assert row['candidate_sha256']==old_bundle['paths'][name]['candidate_sha256']
start_path=HERE/'final20-host-start-source20-test24.json'
host_path=HERE/'final20-host-result-source20-test24.json'
start,host=json.loads(start_path.read_bytes()),json.loads(host_path.read_bytes())
assert host['exit']==0 and host['actual969_same2_inventory970_exact_after'] is True
assert host['start_receipt_sha256']==sha(start_path)
assert start['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba' and start['network'] is False
assert start['bundle_sha256']==sha(bundle_path) and start['freeze_sha256']==sha(freeze_path)
assert start['host_helper_sha256']==sha(HERE/'run_final20_host_source20_test22.py')
assert start['inner_helper_sha256']==sha(HERE/'run_final20_linux_source20_test22.py')
summary=json.loads((RUN/'summary.json').read_bytes())
assert summary['verdict']=='GREEN' and summary['head']==freeze['head']
assert summary['steps']['snapshot']['files']==970 and summary['steps']['run']['exit']==0
meta=runpy.run_path(str(HERE.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='source_metadata_only')
assert len(freeze['pins'])==969 and all(sha(ROOT/p)==h for p,h in freeze['pins'].items())
assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
extras=freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert meta['inventory']()==set(freeze['pins'])|set(extras)
assert all(sha(ROOT/p)==h for p,h in extras.items())
assert meta['git']('rev-parse','HEAD')==meta['git']('rev-parse','origin/main')==freeze['head']
assert meta['git']('status','--porcelain')==''
causal_run=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-LATE-CAUSAL2/run-0001/run.log'
causal_raw=causal_run.read_text(encoding='utf-8')
causal=json.loads(next(line.split(' ',1)[1] for line in causal_raw.splitlines() if line.startswith('QUALITY-LATE-CAUSAL2-RESULT ')))['receipt']
assert causal['pytest_report']['outcomes']=={'failed':2}
causal_ids={r['id'] for r in causal['pytest_report']['failures']}
assert len(causal_ids)==2 and causal_ids<=set(passed56)
old_fn=next(n for n in ast.parse((HERE/'candidates-v8-unfixed/tests/unit/ctl/test_native_quality_producer.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name=='test_late_operation_replacement_never_dispatches_donor_or_publishes')
new_fn=next(n for n in ast.parse((HERE/'candidates-v24/tests/unit/ctl/test_native_quality_producer.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name==old_fn.name)
assert ast.dump(old_fn,include_attributes=False)==ast.dump(new_fn,include_attributes=False)
prior_freeze=json.loads((HERE/'quality-before-root-guard21-v5.json').read_bytes())
assert {p:h for p,h in prior_freeze['pins'].items() if p.startswith('src/')}=={p:h for p,h in freeze['pins'].items() if p.startswith('src/')}
out=HERE/'source20-test24-final20-union76-completed-audit.json'
assert not out.exists()
out.write_bytes((json.dumps({
    'status':'CACHE_UNION76_GREEN_SOURCE20_TEST24_NOT_ACTUAL_ADOPTION',
    'fresh_final20_run_raw_sha256':sha(RUN/'run.log'),'repair_summary_sha256':sha(RUN/'summary.json'),
    'repair_host_sha256':sha(host_path),'repair_start_sha256':sha(start_path),'repair_inner_canonical_sha256':markers[0]['sha256'],
    'bundle_sha256':sha(bundle_path),'freeze_sha256':sha(freeze_path),
    'old_RED76_audit_sha256':sha(old_audit_path),'old_RED76_remains_RED':True,
    'reuse56_pass_ids':passed56,'fresh20_pass_ids':repaired,'union76_unique_ids':all76,
    'unique_union_count':76,'module_case_counts':dict(Counter(i.split('::',1)[0] for i in all76)),
    'sets_disjoint':True,'all76_final_test_semantics_covered_via_exact_AST_phase_delta':True,'new_final20_armed_after_original_copy_once':True,'wrong_phase_old10_not_reused':True,
    'no_claim_full76_ran_on_final_test22_bytes':True,'source5_and_unchanged_test_raw_exact':True,
    'all_actual969_SAME2_extra_inventory970_head_clean_exact':True,
    'late_operation_causal2_same_test_AST_old_functionalRED2_to_newPASS2':True,
    'causal2_underlying_actual_src_pins_same_only_cache_overlays_changed':True,
    'causal2_old_raw_sha256':sha(causal_run),
    'no_affected4_started':True,'no_product_import_or_rerun_by_auditor':True,
    'helper_sha256':sha(Path(__file__)),
},indent=2)+'\n').encode())
print(json.dumps({'receipt':str(out),'sha256':sha(out),'union76':True,'actual_source_unchanged':True}))
