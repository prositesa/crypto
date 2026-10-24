"""Read only retained native artifacts; never execute tests/project/harness code."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = ROOT/'.cache/continuation-20261024'
H4 = BASE/'h4-execution'
RUN = H4/'runs/R11-165-CEF'
BUNDLE = H4/'bundles/R11-165-CEF'
OUT = H4/'packs/r11-165-cef/interruption-audit'
ARCHIVE = BASE/'linux-archives/P4-H4-041-BOUNDARY'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_bytes())
def encoded(x): return (json.dumps(x,indent=2,sort_keys=True,ensure_ascii=True)+'\n').encode('ascii')
def write(name,x): (OUT/name).write_text(json.dumps(x,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def matches(actual,expected): return actual==expected or actual.startswith(expected+'[')

result_path = RUN/'results.json'
before_result_sha = sha(result_path)
r = read(result_path)
bundle = read(BUNDLE/'bundle.json')
manifest = read(BUNDLE/'source-manifest.json')
host = read(RUN/'host-request.json')
launch = read(RUN/'launch-spec.json')
pack = read(BUNDLE/'catalogue.json')
process_path = H4/'launchers/R11-165-CEF-process.json'
process = read(process_path)
snapshot_path = H4/'phase4-native-process-snapshot.json'
snapshot = read(snapshot_path)
files = manifest['files']
assert len(files)==1257 and manifest['head']==r['source_head']==bundle['source_head']==host['source_head']==process['source_head']
assert r['source_head']=='cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert r['bundle_sha256']==sha(BUNDLE/'bundle.json')==process['bundle_sha256']==host['bundle_sha256']
assert r['catalogue_sha256']==sha(BUNDLE/'catalogue.json')==host['catalogue_sha256']
assert sha(BUNDLE/'source-manifest.json')==bundle['source_manifest_sha256']
assert host['source_files_before']==files==r['private_postinstall_inventory']
assert r['snapshot']=={'directories':132,'files':1257,'skipped':0}
frozen_harness_pins = {n:sha(BUNDLE/n) for n in bundle['harness_sha256']}
assert frozen_harness_pins==bundle['harness_sha256']
actual_archive_bad = [name for name,pin in files.items() if sha(ARCHIVE/'source'/name)!=pin]
assert not actual_archive_bad
assert r['private_fully_restored'] is True and r['source_unchanged'] is True
assert r['status']=='INFRASTRUCTURE_FAILURE' and r['completed_selected_rows'] is False
assert r['results']==[] and r['summary']=={} and r['mutation_acceptance_complete'] is False
assert len(r['selected_ids'])==165
selected = [row for row in pack['mutations'] if row['id'] in r['selected_ids']]
assert len(selected)==165
groups = {}
for row in selected:
    g={'tests':sorted(row['tests']),'path':row['path'],'kind':row['target_kind']}
    key=hashlib.sha256(encoded(g)).hexdigest()[:24]
    if key not in groups: groups[key]={**g,'rows':[]}
    groups[key]['rows'].append(row)
assert list(r['baselines'])==sorted(groups)[:len(r['baselines'])]
audits=[]
all_nodes=Counter()
settings={}
all_pids=[]
for key,b in r['baselines'].items():
    paths={suffix:RUN/f'baseline-{key}{suffix}' for suffix in ('.request.json','.imports.json','.gate.json','.xml','.log')}
    assert all(p.is_file() for p in paths.values())
    rawpins={p.name:sha(p) for p in paths.values()}
    request,proof,gate=read(paths['.request.json']),read(paths['.imports.json']),read(paths['.gate.json'])
    assert proof==b['proof'] and gate==b['gate']
    assert request['expected_private_inventory']==files
    target=request['target']
    assert target==proof['source_target'] and target['sha256']==files[target['path']]
    assert target['path']==groups[key]['path'] and request['targets']==groups[key]['tests']
    errors=[]
    if not(proof['configured'] and proof['finished'] and not proof['integrity_errors']): errors.append('proof/integrity')
    if proof['platform']!='linux' or proof['machine']!='x86_64' or proof['version']!='3.14.8': errors.append('native runtime')
    if proof['profile']!={'database_is_none':True,'deadline_is_none':True,'derandomize':True,'max_examples':500,'name':'gate'}: errors.append('profile')
    if proof['hash_seed']!='1' or proof['utf8_mode']!=1 or proof['cwd']!='/work': errors.append('leg environment')
    if proof['bytecode_before_imports'] or proof['bytecode_after_tests'] or b['unexpected_live_processes']: errors.append('bytecode/leak')
    if proof['pid']!=b['pid'] or proof['parent_pid']!=7: errors.append('fresh process')
    all_pids.append(proof['pid'])
    origin_bad=[]
    for stage in ('module_origins_before','module_origins'):
        for name,origin in proof[stage].items():
            path=origin['path']
            if not path.startswith('/work/') or files.get(path.removeprefix('/work/'))!=origin['sha256']:
                origin_bad.append({'stage':stage,'module':name,**origin})
    if origin_bad: errors.append('module source origins')
    for phase in ('target_before','target_after'):
        t=proof[phase]
        if t['path']!='/work/'+target['path'] or t['sha256']!=target['sha256']: errors.append(phase)
    tree=ET.parse(paths['.xml']).getroot()
    cases=list(tree.iter('testcase'))
    xml={'missing':False,'cases':len(cases),'failures':sum(len(c.findall('failure')) for c in cases),'errors':max(sum(len(c.findall('error')) for c in cases),sum(int(s.get('errors',0)) for s in tree.iter('testsuite'))),'skipped':sum(len(c.findall('skipped')) for c in cases)}
    assert xml==b['junit']
    nodes=proof['collected_nodeids']
    if len(nodes)!=len(set(nodes)) or len(nodes)!=len(cases): errors.append('collection/cardinality')
    if any(not any(matches(node,p) for node in nodes) for row in groups[key]['rows'] for p in row['primary_nodes']): errors.append('uncollected primary')
    xml_nodes=[c.attrib['classname'].replace('.','/')+'.py::'+c.attrib['name'] for c in cases]
    if sorted(xml_nodes)!=sorted(nodes): errors.append('raw JUnit node identity')
    if proof['pytest_exit']!=b['exit'] or gate['exit_status']!=b['exit'] or gate['deselected']: errors.append('exit/disposition')
    green=(b['exit']==0 and not proof['failures'] and xml['failures']==xml['errors']==xml['skipped']==0 and gate['outcomes']=={'passed':len(nodes)} and not gate['failures'] and not gate['skips'])
    if green:
        assert b['status']=='BASELINE_PASS'
    else:
        assert key=='db63930cd0492a0c9996dbbe' and b['status']=='INFRA'
    if green and errors: raise AssertionError((key,errors,origin_bad[:2]))
    all_nodes.update(nodes)
    for node,setting in proof['effective_test_settings'].items():
        settings.setdefault(node,[])
        if setting not in settings[node]: settings[node].append(setting)
    audits.append({'key':key,'group':{k:v for k,v in groups[key].items() if k!='rows'},'original_rows':[row['id'] for row in groups[key]['rows']],
       'native_pid':proof['pid'],'seconds':b['seconds'],'recorded_status':b['status'],'native_exit':b['exit'],'raw_junit':xml,
       'raw_proof_complete':proof['finished'],'full_request_inventory_1257_matches':True,'target_before_after_exact':True,
       'module_origins_count':len(proof['module_origins']),'module_origin_mismatches':origin_bad,'audit_errors':errors,
       'collected_nodeids':nodes,'effective_test_settings':proof['effective_test_settings'],'profile':proof['profile'],
       'reusable_green_baseline':green and not errors,'raw_files_sha256':rawpins})
assert len(all_pids)==len(set(all_pids))
green=[a for a in audits if a['reusable_green_baseline']]
assert len(audits)==108 and len(green)==107
last=audits[-1]
last_green=green[-1]
failed=r['baselines'][last['key']]
assert failed['exit']==1 and failed['seconds']<300
assert failed['proof']['failures'][0]['when']=='setup'
assert failed['proof']['failures'][0]['exception_type']=='FileNotFoundError'
never_started=sorted(set(groups)-set(r['baselines']))
artifacts=list(RUN.iterdir())
mutation_artifacts=[p.name for p in artifacts if p.name.startswith(('row-','restored-')) or p.name in {'active-mutation.json','backups','recovery-result.json'}]
assert not mutation_artifacts
launcher_result=H4/'launchers/R11-165-CEF-result.json'
evidence_pins={str(p):sha(p) for p in (result_path,RUN/'host-request.json',RUN/'launch-spec.json',process_path,snapshot_path,BUNDLE/'bundle.json',BUNDLE/'source-manifest.json',BUNDLE/'catalogue.json',BUNDLE/'inner.py',BUNDLE/'fresh_pytest.py',BUNDLE/'common.py',BUNDLE/'host.py')}
summary={'schema':'h4-r11-165-interruption-audit-v1','status':'TERMINAL_BASELINE_INFRA_SETUP_NO_MUTATIONS',
 'source_head':r['source_head'],'source_manifest_files':1257,'bundle_sha256':r['bundle_sha256'],'catalogue_sha256':r['catalogue_sha256'],
 'native_terminal_status':r['status'],'native_terminal_error':r['error'],'native_traceback':r['traceback'],
 'last_completed_baseline':last,'last_completed_green_baseline':last_green,
 'counts':{'selected_original_rows':165,'planned_distinct_baseline_groups':len(groups),'completed_baseline_groups':108,'reusable_green_baseline_groups':107,
           'setup_infra_groups':1,'never_started_baseline_groups':len(never_started),'mutation_trials_started':0,'accepted_mutation_kills':0,
           'green_group_case_executions':sum(x['raw_junit']['cases'] for x in green),'all_completed_case_executions':sum(x['raw_junit']['cases'] for x in audits),
           'distinct_collected_nodes_across_completed_groups':len(all_nodes)},
 'cause':{'classification':'HARNESS_BASETEMP_PARENT_NOT_CREATED','phase':'pytest fixture setup','actual_exception':'FileNotFoundError',
         'exact_path':'/scratch/baseline-db63930cd0492a0c9996dbbe/basetemp',
         'native_failure':failed['proof']['failures'][0],
         'source_provenance':'Frozen inner.py153-168 passes --basetemp=/scratch/<label>/basetemp but creates no /scratch/<label> parent. pytest pathlib.mkdir(parents=False) fails. inner.py225-235 aborts on the completed failed baseline before MUTANTS_RUNNING236 or backup creation238-239.',
         'not_a_product_assertion_or_collection_failure':True,'native_test_timeout':False,'pack_timeout_not_evidenced':True,
         'native_child_was_not_killed':True,'host_wrapper_exit_code':'Unrecorded: no launcher-result.json; do not invent it.'},
 'no_mutation_proof':{'results_empty':True,'active_journal_absent':True,'backups_absent':True,'row_or_restored_trial_files_absent':True,
                      'loop_boundary':'All baseline groups run before any mutation; failure at inner.py232 precedes mutation section236.'},
 'reuse':{'green_group_keys':[a['key'] for a in green],'baseline_details':'baselines.json','effective_settings':'effective-settings.json',
         'conditions':'Reuse these retained baseline facts only for exactly the same CEF source1257, target/scoped original selector group, locked image/native Python/leg/profile/effective settings and pinned raw files. A future revised harness must explicitly bind provenance and fresh mutation process origins/restoration; this audit does not authorize a resume or launch.',
         'failed_group_not_green':last['key'],'passing_case_inside_failed_group_not_whole_group_credit':True,
         'unfinished_groups_excluded':never_started},
 'source_and_restore':{'recorded_source_unchanged':True,'recorded_private_fully_restored':True,'private_postinstall1257_equals_frozen_manifest':True,
                       'host_source_before1257_equals_frozen_manifest':True,'independently_rehashed_archive1257_matches':True,
                       'actual_native_private_files_unavailable_after_container_exit':'Only retained native final inventory equality and each request/origin/target proof are observable now; no new private-container inspection or donated state.'},
 'native_environment':r['environment'],'runtime':r['native_runtime'],'preparation':r['preparation'],'image_id':host['image_id'],
 'resource_policy':{'per_test_timeout':host['per_test_timeout'],'pack_timeout':host['pack_timeout'],'network':host['network'],'pull':host['pull'],'unchanged':True},
 'process_proof':{'root_native_snapshot':str(snapshot_path),'pid':process['pid'],'native_tasklist_absent':snapshot['processes'][0],
                  'docker_snapshot_empty':snapshot['containers']=='','snapshot_is_external_read_only_parent_evidence':True},
 'empty_host_logs':{name:(H4/'launchers'/name).stat().st_size for name in ['R11-165-CEF.log']},
 'empty_container_log_bytes':(RUN/'container.log').stat().st_size,'launcher_terminal_receipt_present':launcher_result.exists(),
 'evidence_sha256':evidence_pins,'frozen_harness_sha256':frozen_harness_pins,
 'old_outputs_modified':False,'tests_project_imports_mutants_Docker_Git_started_by_auditor':0,'fresh_kill_credit':0,'acceptance_complete':False}
assert sha(result_path)==before_result_sha
write('baselines.json',{'schema':'h4-retained-baseline-reuse-v1','groups':audits,'never_started_group_keys':never_started})
write('effective-settings.json',{'profile':'gate','per_named_property':settings,'new_test_executions':0})
write('receipt.json',summary)
write('finalization.json',{'status':summary['status'],'files_sha256':{name:sha(OUT/name) for name in ('audit_saved.py','baselines.json','effective-settings.json','receipt.json')},'old_result_sha256_unchanged':sha(result_path),'new_runtime_execution':0})
print(json.dumps({'status':summary['status'],'counts':summary['counts'],'last_green_key':last_green['key'],'failed_key':last['key'],'receipt_sha256':sha(OUT/'receipt.json'),'finalization_sha256':sha(OUT/'finalization.json')}))
