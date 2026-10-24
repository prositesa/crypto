"""Independent audit of retained scratch-only validation; execute no project/test code."""
import difflib
import hashlib
import json
from pathlib import Path
import tomllib
import xml.etree.ElementTree as ET

BASE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
H4=BASE/'h4-execution'
RUN=H4/'runs/SCRATCH-PARENT-VALIDATION'
BUNDLE=H4/'bundles/SCRATCH-PARENT-VALIDATION'
OUT=H4/'packs/scratch-parent-validation'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def digest(raw):return hashlib.sha256(raw).hexdigest()

old=H4/'harness-v2'
new=H4/'harness-v2-scratch-only'
delta='        inside(Path("/scratch"), label).mkdir(parents=True, exist_ok=False)\n'
old_inner=(old/'inner.py').read_text(encoding='utf-8')
new_inner=(new/'inner.py').read_text(encoding='utf-8')
assert new_inner.count(delta)==1 and new_inner.replace(delta,'',1)==old_inner
unchanged={name:sha(old/name) for name in ('common.py','fresh_pytest.py','host.py')}
assert all(sha(new/name)==pin for name,pin in unchanged.items())
root_review=read(new/'root-scratch-review.json')
assert root_review['unchanged_files']==unchanged
bundle=read(BUNDLE/'bundle.json')
assert sha(BUNDLE/'bundle.json')==root_review['bundle_sha256']
assert all(sha(BUNDLE/name)==pin for name,pin in bundle['harness_sha256'].items())
assert all(sha(BUNDLE/name)==sha(new/name) for name in ('common.py','fresh_pytest.py','host.py','inner.py'))
rpath=RUN/'results.json'
rhash=sha(rpath)
r=read(rpath)
host=read(RUN/'host-request.json')
manifest=read(BUNDLE/'source-manifest.json')
pack=read(BUNDLE/'catalogue.json')
files=manifest['files']
assert len(files)==1257 and r['source_head']==manifest['head']==pack['source_head']=='cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert r['bundle_sha256']==sha(BUNDLE/'bundle.json')==host['bundle_sha256']
assert r['catalogue_sha256']==sha(BUNDLE/'catalogue.json')==host['catalogue_sha256']
assert r['status']=='COMPLETED_NEEDS_PRIMARY_REVIEW' and r['summary']=={'SURVIVED':1}
assert r['purpose']=='harness-validation' and r['H4_credit']==0 and r['completed_selected_rows'] is True
assert r['source_unchanged'] is True and r['private_fully_restored'] is True and not r['mutation_acceptance_complete']
assert files==host['source_files_before']==r['private_postinstall_inventory']
assert len(r['results'])==len(r['baselines'])==len(pack['mutations'])==1
mutation=pack['mutations'][0]
entry=r['results'][0]
app=mutation['application']
source=(BASE/'linux-archives/P4-H4-041-BOUNDARY/source'/mutation['path']).read_bytes()
assert digest(source)==mutation['base_sha256']==entry['base_sha256']==files['pyproject.toml']
assert source.count(app['old'].encode())==1
candidate=source.replace(app['old'].encode(),app['new'].encode(),1)
assert digest(candidate)==entry['mutant_sha256']
assert tomllib.loads(source.decode())==tomllib.loads(candidate.decode())
assert entry['status']=='SURVIVED' and entry['byte_exact_restored'] and entry['whole_private_inventory_restored']
baseline=next(iter(r['baselines'].values()))
restored=entry['restored_recheck']
phases=[('baseline',baseline,entry['base_sha256']),('harmless_comment',entry,entry['mutant_sha256']),('restored',restored,entry['base_sha256'])]
audit=[]
common_nodes=None
common_settings=None
pids=[]
for label,trial,target_hash in phases:
    paths={kind:RUN/trial[field] for kind,field in [('log','log'),('xml','junit_file'),('proof','import_proof'),('gate','gate_report')]}
    request_path=paths['proof'].with_name(paths['proof'].name.removesuffix('.imports.json')+'.request.json')
    request=read(request_path)
    proof=read(paths['proof'])
    gate=read(paths['gate'])
    assert proof==trial['proof'] and gate==trial['gate']
    assert trial['exit']==proof['pytest_exit']==gate['exit_status']==0
    assert not trial['unexpected_live_processes'] and not proof['integrity_errors'] and not proof['failures']
    assert proof['configured'] and proof['finished'] and proof['platform']=='linux' and proof['machine']=='x86_64' and proof['version']=='3.14.8'
    assert proof['hash_seed']=='1' and proof['utf8_mode']==1 and proof['cwd']=='/work'
    assert proof['bytecode_before_imports']==proof['bytecode_after_tests']==[]
    assert proof['profile']=={'database_is_none':True,'deadline_is_none':True,'derandomize':True,'max_examples':500,'name':'gate'}
    if common_nodes is None:
        common_nodes=proof['collected_nodeids'];common_settings=proof['effective_test_settings']
    assert proof['collected_nodeids']==common_nodes and proof['effective_test_settings']==common_settings
    assert len(common_nodes)==len(set(common_nodes))==38
    pids.append(proof['pid'])
    assert proof['pid']==trial['pid']
    expected=dict(files);expected['pyproject.toml']=target_hash
    assert request['expected_private_inventory']==expected
    assert request['target']['sha256']==proof['source_target']['sha256']==target_hash
    assert request['targets']==mutation['tests']
    assert all(t['path']=='/work/pyproject.toml' and t['sha256']==target_hash for t in (proof['target_before'],proof['target_after']))
    for phase in ('module_origins_before','module_origins'):
        for origin in proof[phase].values():
            assert origin['path'].startswith('/work/') and expected[origin['path'].removeprefix('/work/')]==origin['sha256']
    tree=ET.parse(paths['xml']).getroot()
    cases=list(tree.iter('testcase'))
    assert len(cases)==38 and all(not list(c) for c in cases)
    xml_nodes=[c.attrib['classname'].replace('.','/')+'.py::'+c.attrib['name'] for c in cases]
    assert sorted(xml_nodes)==sorted(common_nodes)
    assert gate['outcomes']=={'passed':38} and gate['deselected']==0 and not gate['failures'] and not gate['skips']
    paths['request']=request_path
    audit.append({'phase':label,'native_pid':proof['pid'],'seconds':trial['seconds'],'raw_cases_passed':38,'failures_errors_skips':0,
                  'profile':proof['profile'],'effective_test_settings':proof['effective_test_settings'],
                  'actual_native_module_origins':len(proof['module_origins']),'origins_and_target_hashes_exact':True,
                  'expected_full_private_inventory_files':1257,'raw_artifacts_sha256':{p.name:sha(p) for p in paths.values()}})
assert len(pids)==len(set(pids))==3
launcher_path=H4/'launchers/SCRATCH-PARENT-VALIDATION-result.json'
launcher=read(launcher_path)
assert launcher['exit']==0
receipt={'schema':'h4-scratch-parent-native-independent-review-v1','status':'CLOSED_EXPECTED_HARMLESS_SURVIVOR_BASELINE_AND_RESTORED_GREEN_ZERO_H4_CREDIT',
 'source_head':r['source_head'],'source_files':1257,'bundle_sha256':r['bundle_sha256'],'catalogue_sha256':r['catalogue_sha256'],
 'driver_review':{'exact_one_added_line':delta.strip(),'old_inner_sha256':sha(old/'inner.py'),'new_inner_sha256':sha(new/'inner.py'),
                  'unchanged_three_files':unchanged,'source_inside_helper_unchanged':True,
                  'meaning':'Create exactly the per-child parent under containment-checked /scratch before pytest uses nested basetemp; exist_ok=False refuses stale labels. Host/classifier/origins/process isolation/timeouts/profile/gate APIs unchanged.',
                  'delta':''.join(difflib.unified_diff(old_inner.splitlines(keepends=True),new_inner.splitlines(keepends=True),fromfile='harness-v2/inner.py',tofile='harness-v2-scratch-only/inner.py'))},
 'native_result':'SURVIVED1 expected for harmless TOML comment; actual baseline38+harmless38+restored38 all PASS',
 'harmless_toml_semantics_equal':True,'phases':audit,'fresh_native_processes':3,'total_case_executions':114,'distinct_named_cases':38,
 'source_and_private_restore':{'native_source_unchanged':True,'native_private_fully_restored':True,'target_byte_exact_restored':True,'whole_private_inventory_restored':True,
                             'original_full1257_manifest_matches_host_and_private_inventory':True,
                             'full_archive_audit_reused':str(H4/'packs/r11-165-cef/interruption-audit/receipt.json'),
                             'full_archive_audit_sha256':sha(H4/'packs/r11-165-cef/interruption-audit/receipt.json')},
 'resources':{'per_test_timeout':host['per_test_timeout'],'pack_timeout':host['pack_timeout'],'network':host['network'],'pull':host['pull'],'image_id':host['image_id']},
 'launcher_exit':launcher['exit'],'prior_raw_result_sha256':rhash,'root_scratch_review_sha256':sha(new/'root-scratch-review.json'),
 'evidence_sha256':{str(p):sha(p) for p in (BUNDLE/'bundle.json',BUNDLE/'catalogue.json',BUNDLE/'source-manifest.json',RUN/'host-request.json',launcher_path)},
 'H4_credit':0,'phase_acceptance':False,'native_or_mutant_processes_started_by_reviewer':0,'prior_artifacts_changed':False}
assert sha(rpath)==rhash
target=OUT/'mv14-runtime-review.json'
target.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'status':receipt['status'],'phases':3,'case_executions':114,'H4_credit':0,'receipt_sha256':sha(target)}))
