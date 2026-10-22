"""Read completed mutant raw artifacts; credit only the first reached reviewed oracle."""
import ast
import base64
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
packet_path=here/'causal10-completed-packet-01a16039.json'
assert sha(packet_path)=='bea15bec4e874bcc0aedec72020f193322a4e47f7b0cd0cbfe16ffd997ea0fde'
p=load(packet_path); epoch=here/p['runtime_epoch']; terminal=load(epoch/'terminal.json')
assert sha(epoch/'terminal.json')==p['terminal_sha256']=='598c6704b31639713333fc36a38e6703d67cec767defd4d4223eeb7d644eb16c'
manifest_path=here/p['evidence']['path']; assert sha(manifest_path)==p['evidence']['sha256']
manifest=load(manifest_path); assert len(manifest)==p['evidence']['entries']==322
assert all(sha(here/n)==d for n,d in manifest.items())
assert all(sha(here/n)==d for n,d in p['external_closed_pins'].items())
baseline=p['baseline_source21_pins']; assert len(baseline)==21
for directory in ['source','frozen-source21']:
    paths={q.relative_to(here/directory).as_posix() for q in (here/directory).rglob('*') if q.is_file() and '__pycache__' not in q.parts}
    assert paths==set(baseline)
    assert all(sha(here/directory/n)==d for n,d in baseline.items())
assert p['baseline_reruns']==terminal['baseline_reruns']==0
assert not p['old53_70_133_or_other_suites_executed'] and not terminal['old_suites_executed']
assert sha(epoch/'host_runner.py')==p['host_runner_sha256']=='e8563533755ab1fedf4f51c5b5974a7cd84b543d4838a7f98d374a56fa2b6e73'
recipes=load(here/'causal10-finite-metadata-01a16039.json')['mutants']; assert len(recipes)==10
expected_oracles=[
    'assert outcome.reason == "PERMISSIONS"',
    'assert len(counts) > 1',
    'assert trace.events == [',
    'assert trace.events == [',
    'assert outcome.primary == "ATTEMPTED_UNKNOWN"',
    'assert path.stat().st_ino == identity',
    'assert (outcome.primary, outcome.previous, outcome.barrier) == (primary, previous, barrier)',
    'SystemExit: different-cleanup-control',
    'assert outcome.cleanup_failed',
    'assert closed == registered',
]
file='src/trader_safebox/vault/filevault.py'; test='tests/safebox/vault/test_atomic_file_replace.py'
original=(here/'source'/file).read_text(encoding='utf-8')
orig_tree=ast.parse(original)
orig_functions={n.name:n for n in orig_tree.body if isinstance(n,ast.FunctionDef)}
rows=[]
assert len(p['results'])==len(terminal['results'])==10
for index,(recipe,row,endrow) in enumerate(zip(recipes,p['results'],terminal['results'],strict=True)):
    assert recipe['id']==row['id']==endrow['id']
    path=epoch/row['id']; receipt=load(path/'receipt.json'); proof=load(path/'proof.json')
    assert sha(path/'receipt.json')==row['receipt_sha256']==endrow['receipt_sha256']
    assert sha(path/'proof.json')==row['proof_sha256']
    raw=(path/'stdout.txt').read_bytes(); assert sha(path/'stdout.txt')==row['stdout_sha256']
    assert sha(path/'stderr.txt')==row['stderr_sha256'] and not (path/'stderr.txt').read_bytes()
    embedded=[json.loads(line.split(b' ',1)[1]) for line in raw.splitlines() if line.startswith(b'ATOMIC_CAUSAL_RESULT ')]
    assert len(embedded)==1; inner=embedded[0]
    xml=base64.b64decode(inner.pop('junit_raw_base64'),validate=True)
    assert inner==proof==receipt['proof']
    assert xml==(path/'report.xml').read_bytes()
    assert hashlib.sha256(xml).hexdigest()==proof['junit_raw_sha256']==row['junit_raw_sha256']
    target=recipe['unchanged_final_test_nodeid']; assert target==row['target']==proof['target']
    assert proof['collected_unique_nodeids']==[target] and proof['item_paths']==['/tmp/source/'+test]
    assert not proof['collection_errors'] and not proof['infrastructure_or_unreviewed_failure']
    assert proof['single_call_failed'] and not proof['single_call_survived']
    reports=proof['reports']; assert [(r['when'],r['outcome'],r['nodeid']) for r in reports]==[(w,o,target) for w,o in [('setup','passed'),('call','failed'),('teardown','passed')]]
    failure=reports[1]; assert failure['longrepr']==row['actual_first_failure']
    assert expected_oracles[index] in failure['longrepr']
    expected_exception='FileNotFoundError' if index==5 else 'SystemExit' if index==7 else 'AssertionError'
    assert failure['exception']=={'module':'builtins','name':expected_exception}
    if index==5: assert '.vault.tv1.0123456789abcdef.prev.tmp' in failure['longrepr']
    if index==7: assert 'KeyboardInterrupt: original-errno-control' in failure['longrepr']
    cases=ET.fromstring(xml).findall('.//testcase'); assert len(cases)==1
    case=cases[0]; assert case.attrib['name']==target.split('::',1)[1]
    assert case.attrib['classname']=='tests.safebox.vault.test_atomic_file_replace'
    assert len(case.findall('failure'))==1 and not case.findall('error') and not case.findall('skipped')
    vv=[(m.group(1).decode(),m.group(2).decode()) for m in re.finditer(rb'^(tests/safebox/vault/test_atomic_file_replace\.py::\S+) (FAILED|PASSED)',raw,re.MULTILINE)]
    assert vv==[(target,'FAILED')]
    assert receipt['host_exit']==row['harness_exit']==0 and proof['pytest_exit']==row['pytest_exit']==1
    assert not receipt['timed_out'] and not receipt['baseline_rerun'] and not receipt['old_suites_executed']
    assert proof['machine']=='x86_64' and proof['python'].startswith('3.14.8')
    assert proof['HOME']=='/home/tester' and proof['uid']==proof['gid']==1000
    assert proof['LC_ALL']=='C.UTF-8' and proof['PYTHONUTF8']=='1' and proof['utf8_mode']==1 and proof['TZ']=='UTC'
    assert proof['network_interfaces']==['lo'] and proof['security_status']=={'CapEff':'0000000000000000','NoNewPrivs':'1'}
    assert proof['vault_test_mode']=='0o700' and not proof['unexpected_product_or_old_test_modules']
    command=receipt['command']; assert command==load(path/'start.json')['command']
    for option,value in [('--network','none'),('--platform','linux/amd64'),('--user','1000:1000'),('--memory','512m'),('--cap-drop','ALL'),('--security-opt','no-new-privileges')]:
        assert command[command.index(option)+1]==value
    assert '--read-only' in command and receipt['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    assert sha(path/'control/run_inner.py')==p['common_inner_sha256']
    fn=orig_functions[recipe['only_function']]
    segment=''.join(original.splitlines(keepends=True)[fn.lineno-1:fn.end_lineno])
    assert segment.count(recipe['old_segment'])==1
    mutant=original.replace(segment,segment.replace(recipe['old_segment'],recipe['new_segment'],1),1)
    assert hashlib.sha256(mutant.encode()).hexdigest()==recipe['mutant_reconstructed_raw_sha256']==row['mutant_sha256']==sha(path/'source'/file)
    assert all(sha(path/'source'/n)==d for n,d in baseline.items() if n!=file)
    assert sha(path/'source'/test)==row['unchanged_test_sha256']==baseline[test]
    other=ast.parse(mutant)
    changes=[a.name for a,b in zip(orig_tree.body,other.body,strict=True) if ast.dump(a,include_attributes=False)!=ast.dump(b,include_attributes=False)]
    assert changes==[recipe['only_function']]
    assert len(row['baseline_reuse'])==4 and all(w['target_observed_passed_in_closed_union'] for w in row['baseline_reuse'])
    rows.append({'id':row['id'],'target':target,'exception':expected_exception,'credited_only_first_reached_oracle':expected_oracles[index],'unreached_assertions_credited':False,'limit':row['unexecuted_assertions_limit'],'receipt_sha256':row['receipt_sha256']})
out=here/'causal10-completed-root-audit-v1.json'; assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_ROOT_COMPLETED_FINITE10_RAW_ORACLE_AUDIT','packet_sha256':sha(packet_path),'evidence322_source21_and_frozen21_exact':True,'functional_first_oracle_kills':10,'survivors_or_equivalent':0,'infrastructure_no_credit':0,'new_single_case_mutant_executions':10,'baseline_reruns':0,'rows':rows,'AW01_limit':'First failure detects refusal-reason contract (STORAGE vs PERMISSIONS), not proof of unsafe write or later open-spy assertions.','full_writer_owner_5s_nonce_generation_powerloss_antirollback_actualSI3_accepted':False,'source_or_tests_changed_or_runtime_executed_by_auditor':False,'next':'Independent completed raw audit before bounded causal evidence acceptance; no further runtime granted.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'first_oracle_functional_kills':10}))
