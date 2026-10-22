"""Read-only completed finite causal artifacts; no candidate imports or execution."""
import ast
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

BASE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
packet_path=BASE/'causal10-completed-packet-01a16039.json'
assert sha(packet_path)=='bea15bec4e874bcc0aedec72020f193322a4e47f7b0cd0cbfe16ffd997ea0fde'
packet=read(packet_path)
assert sha(BASE/packet['evidence']['path'])==packet['evidence']['sha256']
evidence=read(BASE/packet['evidence']['path'])
assert len(evidence)==packet['evidence']['entries']==322
for rel,h in evidence.items():
    assert sha(BASE/rel)==h,(rel,'evidence')
for rel,h in packet['external_closed_pins'].items():
    assert sha(BASE/rel)==h,(rel,'closed prerequisite')
run=BASE/packet['runtime_epoch']
assert sha(run/'terminal.json')==packet['terminal_sha256']=='598c6704b31639713333fc36a38e6703d67cec767defd4d4223eeb7d644eb16c'
terminal=read(run/'terminal.json')
assert terminal['status']=='EXACT_FINITE10_TERMINAL_AWAITING_ORACLE_AUDIT'
assert terminal['baseline_reruns']==0 and not terminal['old_suites_executed'] and not terminal['actual_files_modified'] and terminal['source21_baseline_unchanged']
grant=read(BASE/'causal10-runtime-root-release-01a16039-v1.json')
recipes=read(BASE/'causal10-finite-metadata-01a16039.json')
assert terminal['grant_sha256']==packet['release_sha256']==sha(BASE/'causal10-runtime-root-release-01a16039-v1.json')
assert terminal['recipe_sha256']==sha(BASE/'causal10-finite-metadata-01a16039.json')
pins=packet['baseline_source21_pins']
FILE='src/trader_safebox/vault/filevault.py'
TEST='tests/safebox/vault/test_atomic_file_replace.py'
assert len(pins)==21 and pins[FILE]==grant['source']==recipes['source_sha256'] and pins[TEST]==grant['unchanged_test']==recipes['test_sha256']
inventory=lambda folder:{p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}
assert inventory(BASE/'source')==inventory(BASE/'frozen-source21')==pins
source=(BASE/'source'/FILE).read_bytes()
text=source.decode('utf-8')
old_ast=ast.parse(source)
old_functions={n.name:n for n in old_ast.body if isinstance(n,ast.FunctionDef)}
assert sha(BASE/'run_causal10_01a16039.py')==sha(run/'host_runner.py')==packet['host_runner_sha256']=='e8563533755ab1fedf4f51c5b5974a7cd84b543d4838a7f98d374a56fa2b6e73'
baseline_paths={'amd64-A':BASE/'fresh-runtime/epoch-1792645637543712300/amd64-A','amd64-B':BASE/'fresh-runtime/epoch-1792645891559586200/amd64-B','arm64-A':BASE/'fresh-runtime/epoch-1792645891559586200/arm64-A','arm64-B':BASE/'fresh-runtime/epoch-1792645891559586200/arm64-B'}
baseline_ids={}
for leg,folder in baseline_paths.items():
    xml=ET.parse(folder/'report.xml')
    cases=list(xml.iter('testcase'))
    assert len(cases)==53 and all(not list(c) for c in cases)
    baseline_ids[leg]={TEST+'::'+c.get('name') for c in cases}
    assert len(baseline_ids[leg])==53
assert all(ids==baseline_ids['amd64-B'] for ids in baseline_ids.values())
expected_oracles={
 'AW01':('AssertionError','assert outcome.reason == "PERMISSIONS"','Only the fixed refusal reason taxonomy changed to STORAGE rather than PERMISSIONS. Later open-spy/no-write assertions were not reached; no unsafe-write or reached-spy claim is credited.'),
 'AW02':('AssertionError','assert len(counts) > 1','Exactly one positive7-byte write is observed at the count oracle; complete-byte assertions after it were not reached.'),
 'AW03':('AssertionError','assert trace.events == [','Original event-order assertion detects missing new-file barrier; later cleanup and final reader assertions were not reached.'),
 'AW04':('AssertionError','assert trace.events == [','Original event-order assertion detects primary replacement before previous-directory barrier; no later assertion credit.'),
 'AW05':('AssertionError','assert outcome.primary == "ATTEMPTED_UNKNOWN"','Original attempt-state oracle detects NOT_ATTEMPTED after effect-then-raised replacement. No subsequent file-byte assertion credit.'),
 'AW06':('FileNotFoundError','assert path.stat().st_ino == identity','Exact pre-created matching-old hardlink is absent at its original inode-preservation assertion after mutant claims ownership on EEXIST. Setup/teardown pass; this is lost foreign collision, not missing import/setup. Later payload checks not reached.'),
 'AW07':('AssertionError','assert (outcome.primary, outcome.previous, outcome.barrier) == (primary, previous, barrier)','Original immutable commit-facts tuple detects cleanup incorrectly resetting returned primary/barrier facts. No later byte/cleanup oracle credit.'),
 'AW08':('SystemExit','SystemExit: different-cleanup-control','The old wrapper permits cleanup SystemExit to replace active original errno-getter KeyboardInterrupt. Original pytest.raises(KeyboardInterrupt) rejects that different outward control; later identity/order assertions not reached.'),
 'AW09':('AssertionError','assert outcome.cleanup_failed','Original cleanup-failure flag detects bypassed identity check. Later foreign-payload/orphan-preservation assertions not reached; no direct mutant-run payload deletion proof credited.'),
 'AW10':('AssertionError','assert closed == registered','The actual returned FD registration MemoryError produces no close attempt; original list equality fails. Later EBADF/data assertions not reached and get no mutant-run credit.'),
}
results=[]
common_inner=None
assert len(recipes['mutants'])==len(packet['results'])==len(terminal['results'])==10
for recipe,claimed,term in zip(recipes['mutants'],packet['results'],terminal['results'],strict=True):
    identity=recipe['id']; key=identity.split('-')[0]
    folder=run/identity
    target=recipe['unchanged_final_test_nodeid']
    assert claimed['id']==term['id']==identity and claimed['target']==target
    assert read(folder/'control/recipe.json')==recipe
    assert target in baseline_ids['amd64-B']
    expected=pins|{FILE:recipe['mutant_reconstructed_raw_sha256']}
    assert inventory(folder/'source')==expected==read(folder/'control/pins.json')
    function=old_functions[recipe['only_function']]
    segment=''.join(text.splitlines(keepends=True)[function.lineno-1:function.end_lineno])
    assert segment.count(recipe['old_segment'])==1
    changed=segment.replace(recipe['old_segment'],recipe['new_segment'],1)
    reconstruct=text.replace(segment,changed,1).encode('utf-8')
    assert reconstruct==(folder/'source'/FILE).read_bytes()
    assert hashlib.sha256(reconstruct).hexdigest()==recipe['mutant_reconstructed_raw_sha256']==claimed['mutant_sha256']
    tree=ast.parse(reconstruct)
    nodes={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    assert set(nodes)==set(old_functions)
    assert [name for name,n in old_functions.items() if ast.dump(n)!=ast.dump(nodes[name])]==[recipe['only_function']]
    tree.body=[old_functions[n.name] if isinstance(n,ast.FunctionDef) and n.name==recipe['only_function'] else n for n in tree.body]
    assert ast.dump(tree)==ast.dump(old_ast)
    receipt=read(folder/'receipt.json'); proof=read(folder/'proof.json'); start=read(folder/'start.json')
    assert sha(folder/'receipt.json')==claimed['receipt_sha256']==term['receipt_sha256']
    assert receipt['proof']==proof and sha(folder/'proof.json')==claimed['proof_sha256']
    assert receipt['source21_pins']==start['source21_pins']==expected and receipt['baseline_source21_pins']==pins
    assert receipt['source_baseline_frozen_and_mutant_before_after_exact'] and receipt['single_named_helper_AST_delta']
    assert not receipt['baseline_rerun'] and not receipt['old_suites_executed'] and not receipt['timed_out']
    assert receipt['host_exit']==term['host_exit']==claimed['harness_exit']==0
    assert proof['pytest_exit']==term['pytest_exit']==claimed['pytest_exit']==1
    assert receipt['mutant_sha256']==expected[FILE] and receipt['unchanged_test_sha256']==pins[TEST]
    inner=(folder/'control/run_inner.py').read_bytes()
    assert hashlib.sha256(inner).hexdigest()==packet['common_inner_sha256']=='d04402d91f2e5642b2ded5f5f1351c98f0cfe414664af9a803905a603c5c2d78'
    if common_inner is None: common_inner=inner
    assert common_inner==inner and start['inner_sha256']==packet['common_inner_sha256']
    assert (folder/'control/pytest.ini').read_bytes()==b'[pytest]\naddopts = --strict-markers\n'
    command=start['command']
    assert command==receipt['command'] and command[:4]==['docker','run','--rm','--pull=never']
    for flag,value in (('--platform','linux/amd64'),('--network','none'),('--user','1000:1000'),('--memory','512m'),('--cap-drop','ALL'),('--security-opt','no-new-privileges'),('--workdir','/prototype'),('--entrypoint','/opt/venv/bin/python')):
        assert command[command.index(flag)+1]==value
    assert '--read-only' in command and '--privileged' not in command
    mounts=[command[n+1] for n,arg in enumerate(command) if arg=='--mount']
    assert mounts==['type=bind,source='+str(folder/'source')+',target=/prototype,readonly','type=bind,source='+str(folder/'control')+',target=/control,readonly']
    tmpfs=[command[n+1] for n,arg in enumerate(command) if arg=='--tmpfs']
    assert tmpfs==['/tmp:rw,exec,mode=1777,size=268435456','/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216']
    env=[command[n+1] for n,arg in enumerate(command) if arg=='--env']
    assert env==['PYTEST_DISABLE_PLUGIN_AUTOLOAD=1','LC_ALL=C.UTF-8','PYTHONUTF8=1','TZ=UTC']
    image='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    assert command[command.index(image)+1:]==['-I','-B','-X','utf8=1','/control/run_inner.py','B','amd64']
    assert proof['pytest_command']==['--strict-markers','--rootdir=/tmp/source','-c','/control/pytest.ini','--confcutdir=/tmp/source/tests/safebox/vault','--import-mode=importlib','-p','no:cacheprovider','--basetemp=/tmp/pytest','-vv','--tb=short','--junitxml=/tmp/report.xml',target]
    assert proof['collected_unique_nodeids']==[target] and proof['item_paths']==['/tmp/source/'+TEST]
    assert not proof['collection_errors'] and not proof['infrastructure_or_unreviewed_failure'] and not proof['unexpected_product_or_old_test_modules']
    assert proof['single_call_failed'] and not proof['single_call_survived'] and proof['source21_before_after_exact']
    assert proof['machine']=='x86_64' and proof['python'].startswith('3.14.8 ')
    assert proof['uid']==proof['gid']==1000 and proof['HOME']=='/home/tester'
    assert proof['LC_ALL']=='C.UTF-8' and proof['PYTHONUTF8']=='1' and proof['TZ']=='UTC' and proof['utf8_mode']==1
    assert proof['network_interfaces']==['lo'] and proof['security_status']=={'CapEff':'0000000000000000','NoNewPrivs':'1'} and proof['vault_test_mode']=='0o700'
    mount_map={line.split()[4]:line.split()[5].split(',') for line in proof['mountinfo_relevant']}
    assert set(mount_map)=={'/','/tmp','/vault-test','/prototype','/control'}
    assert all('ro' in mount_map[n] for n in ('/','/prototype','/control')) and all('rw' in mount_map[n] for n in ('/tmp','/vault-test'))
    reports=proof['reports']
    assert [(r['nodeid'],r['when'],r['outcome']) for r in reports]==[(target,'setup','passed'),(target,'call','failed'),(target,'teardown','passed')]
    exception,needle,conclusion=expected_oracles[key]
    call=reports[1]
    assert call['exception']=={'module':'builtins','name':exception}
    assert call['exception']['name']==claimed['actual_exception'] and call['longrepr']==claimed['actual_first_failure'] and needle in call['longrepr']
    stdout=(folder/'stdout.txt').read_bytes(); stderr=(folder/'stderr.txt').read_bytes()
    assert not stderr and sha(folder/'stdout.txt')==claimed['stdout_sha256']==receipt['stdout_sha256'] and sha(folder/'stderr.txt')==claimed['stderr_sha256']==receipt['stderr_sha256']
    data=stdout.decode('utf-8')
    vv=re.findall(r'^(tests/safebox/vault/test_atomic_file_replace\.py::\S+) (FAILED|PASSED)',data,re.M)
    assert vv==[(target,'FAILED')] and receipt['vv_outcomes']==[[target,'FAILED']]
    assert 'collected 1 item' in data and re.search(r'\b1 failed in ',data) and call['longrepr'] in data
    markers=[json.loads(line.split(' ',1)[1]) for line in data.splitlines() if line.startswith('ATOMIC_CAUSAL_RESULT ')]
    assert len(markers)==1
    marker=markers[0]
    assert base64.b64decode(marker.pop('junit_raw_base64'),validate=True)==(folder/'report.xml').read_bytes()
    assert marker==proof and sha(folder/'report.xml')==proof['junit_raw_sha256']==claimed['junit_raw_sha256']
    xml=ET.parse(folder/'report.xml')
    suites=list(xml.iter('testsuite')); cases=list(xml.iter('testcase')); fails=list(xml.iter('failure'))
    assert len(suites)==len(cases)==len(fails)==1
    assert {k:suites[0].get(k) for k in ('tests','errors','failures','skipped')}=={'tests':'1','errors':'0','failures':'1','skipped':'0'}
    assert cases[0].get('classname')=='tests.safebox.vault.test_atomic_file_replace' and TEST+'::'+cases[0].get('name')==target
    assert fails[0].text==call['longrepr'] and len(list(cases[0]))==1
    for baseline in recipe['existing_baseline']:
        folder0=baseline_paths[baseline['leg']]
        assert sha(folder0/'receipt.json')==baseline['receipt_sha256'] and sha(folder0/'proof.json')==baseline['proof_sha256']
        assert target in baseline_ids[baseline['leg']]
    results.append({'id':identity,'target':target,'single_helper_only':recipe['only_function'],'mutant_sha256':expected[FILE],'receipt_sha256':sha(folder/'receipt.json'),'reviewed_functional_kill':True,'actual_first_exception':exception,'actual_first_failure':call['longrepr'],'credited_oracle_only':conclusion,'later_assertions_runtime_credit':False,'same_unchanged_target_in_closed53_fourlegs':True,'baseline_rerun':False})
assert inventory(BASE/'source')==inventory(BASE/'frozen-source21')==pins
result={'status':'CLOSED_INDEPENDENT_FINITE10_REVIEWED_FIRST_ORACLE_FUNCTIONAL_KILLS','reviewer':'/root/r11_feasibility','packet_sha256':sha(packet_path),'evidence322_and_external6_exact':True,'runtime_terminal_sha256':sha(run/'terminal.json'),'root_release_sha256':packet['release_sha256'],'baseline_closed_peer_sha256':sha(BASE/'completed-runtime-packet-independent-peer-r11-v1.json'),'full_host_and_common_inner_read':True,'independent_reconstruction_all10_raw_exact_and_other_module_AST_exact':True,'baseline_source21_frozen21_and_test_unchanged_exact':True,'selected_target_each_vv_hook_junit_agree':True,'new_mutant_call_executions':10,'reviewed_functional_kills':10,'survived_or_equivalent':0,'infrastructure_errors':0,'baseline_rerun_or_old_suites':False,'results':results,'findings':[],'bounded_causal_mechanics_evidence_eligible':True,'fullowner_or_5s_or_actual_SI3_or_fullR11_acceptance':False,'limits':'Finite released list only, no exhaustive mutation score. Conditional borrowed-FD/cooperative premises remain. First functional oracle only: AW01 reason taxonomy, AW06 lost existing hardlink at stat assertion, AW08 distinct outward cleanup control. All later unreached assertions receive zero mutant-run credit. Four baseline epochs reused by explicit exact selected IDs; original AMD-A RED92/mapping unchanged. No reviewer runtime/collect/import or actual source/docs/HF/SAME2/Git/sync changes.','auditor_sha256':sha(Path(__file__))}
target=BASE/'causal10-completed-independent-peer-r11-v1.json'
assert not target.exists()
target.write_bytes((json.dumps(result,indent=2)+'\n').encode())
print(json.dumps({'path':str(target),'sha256':sha(target),'reviewed_functional_kills':10,'status':result['status']}))
