"""Close seven completed private frame mutations from original raw bytes and exact recipes."""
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
packet=here/'causal-seven-completed-packet-v1.json'
assert sha(packet)=='ae46e37249d021f52bda13fb83851d702854dd4961dfbb859aa3da53462c0d7b'
p=load(packet); assert len(p['evidence_pins'])==243
assert all(sha(here/n)==d for n,d in p['evidence_pins'].items())
plan=load(here/'causal-seven-metadata-v1.json')
assert sha(here/'causal-seven-metadata-v1.json')==p['metadata_recipe_sha256']
assert sha(here/'causal-runtime-root-grant-20261022.json')==p['release_sha256']
assert sha(here/'causal7-metadata-completed-root-review-v1.json')==p['root_metadata_review_sha256']
pins=plan['source24_baseline_pins']; assert len(pins)==24
assert all(sha(here/'source'/n)==d for n,d in pins.items())
fixture=plan['fixture_path']; raw_fixture=(here/'source'/fixture).read_bytes()
terminal=load(here/'causal-runtime/run0001/terminal.json')
assert terminal['status']=='FINITE7_TERMINAL_NEEDS_DUAL_CAUSAL_AUDIT' and not terminal['baseline52_rerun']
assert len(terminal['records'])==len(plan['recipes'])==len(p['observed']['rows'])==7
expected_messages=['AssertionError: assert','GroundingContractError: grounding contract refused: UNAVAILABLE','Failed: DID NOT RAISE GroundingContractError',None,'Failed: DID NOT RAISE GroundingContractError',"AssertionError: assert 'IDENTITY' == 'UNAVAILABLE'",'AssertionError: assert 1 == 0']
rows=[]
for index,(case,row,endrow) in enumerate(zip(plan['recipes'],p['observed']['rows'],terminal['records'],strict=True)):
    assert case['id']==row['id']==endrow['id']
    folder=here/'causal-runtime/run0001'/case['id']; receipt=load(folder/'receipt.json'); start=load(folder/'start.json')
    assert sha(folder/'receipt.json')==row['evidence_receipt_sha256']==endrow['receipt_sha256']
    raw=(folder/'stdout.txt').read_bytes(); assert sha(folder/'stdout.txt')==row['stdout_sha256']==receipt['stdout_sha256']
    assert not (folder/'stderr.txt').read_bytes() and sha(folder/'stderr.txt')==row['stderr_sha256']
    markers={}
    for marker in ['FRAME_START','FRAME_HOOK_BASE64','FRAME_XML_BASE64','FRAME_RESULT']:
        found=[line.split(b' ',1)[1] for line in raw.splitlines() if line.startswith(marker.encode()+b' ')]; assert len(found)==1
        markers[marker]=found[0]
    hook_bytes=base64.b64decode(markers['FRAME_HOOK_BASE64'],validate=True); xml=base64.b64decode(markers['FRAME_XML_BASE64'],validate=True)
    assert hook_bytes==(folder/'hook.json').read_bytes() and xml==(folder/'junit.xml').read_bytes()
    proof=json.loads(markers['FRAME_RESULT']); hook=json.loads(hook_bytes); runtime_start=json.loads(markers['FRAME_START'])
    assert proof==receipt['proof']
    assert hashlib.sha256(hook_bytes).hexdigest()==row['hook_sha256']==proof['hook_sha256']
    assert hashlib.sha256(xml).hexdigest()==row['xml_sha256']==proof['xml_sha256']
    target=case['target']; assert row['target']==target and hook['collected']==[target] and not hook['deselected']
    assert all(c['outcome']=='passed' for c in hook['collection_reports'])
    outcome='passed' if index==3 else 'failed'
    assert [(r['when'],r['outcome'],r['nodeid']) for r in hook['reports']]==[(w,o,target) for w,o in [('setup','passed'),('call',outcome),('teardown','passed')]]
    code=0 if index==3 else 1
    assert receipt['exit']==proof['exit']==proof['session_exit']==hook['session_exit']==hook['pytest_return']==code
    cases=ET.fromstring(xml).findall('.//testcase'); assert len(cases)==1
    xmlcase=cases[0]; assert xmlcase.attrib['classname']=='tests.unit.brain.test_framed_exchange_boundary' and xmlcase.attrib['name']==target.split('::',1)[1]
    assert not xmlcase.findall('error') and not xmlcase.findall('skipped')
    failures=xmlcase.findall('failure'); assert len(failures)==code
    message='' if not failures else failures[0].attrib['message']
    assert hashlib.sha256(message.encode()).hexdigest()==row['first_oracle_message_full_sha256']
    if index!=3:
        assert expected_messages[index] in message
        body=failures[0].text or ''
        if index==0: assert 'assert outcome.request_frame_sha256 == hashlib.sha256(ports[0]).hexdigest()' in body
        if index==6: assert 'len(decoded)' in body
    assert not receipt['incidental_type_import_error'] and receipt['single_exact_ID'] and receipt['source_stable'] and receipt['originals_stable']
    vv=[(m.group(1),m.group(2)) for m in re.finditer(r'^(tests/.+?) (PASSED|FAILED)(?:\s+\[.*\])?\s*$',raw.decode(),re.MULTILINE)]
    assert vv==[(target,'PASSED' if index==3 else 'FAILED')]
    assert proof['python']=='3.14.8' and proof['platform']=='x86_64' and proof['leg']=='B' and proof['uid']==1000 and proof['home']=='/home/tester'
    assert proof['no_core_or_harness_import'] and proof['original_conftest_absent']
    args=runtime_start['pytest_args']; assert '--rootdir=/tmp/source' in args and '--strict-markers' in args and '--strict-config' in args and '-vv' in args and args[-1]==target
    command=start['command']; assert '--read-only' in command
    for option,value in [('--network','none'),('--platform','linux/amd64'),('--memory','512m'),('--cap-drop','ALL'),('--user','1000:1000')]: assert command[command.index(option)+1]==value
    changed=raw_fixture
    for step in case['recipe']:
        a,b=step['before_utf8'].encode(),step['after_utf8'].encode(); assert changed.count(a)==1
        changed=changed.replace(a,b,1)
    assert hashlib.sha256(changed).hexdigest()==case['expected_mutant_fixture_sha256']==row['mutant_fixture_sha256']==sha(folder/'source'/fixture)
    expected=pins|{fixture:row['mutant_fixture_sha256']}
    assert all(sha(folder/'source'/n)==d for n,d in expected.items())
    assert proof['source_before']==proof['source_after']==expected
    assert hashlib.sha256(ast.dump(ast.parse(changed),include_attributes=False).encode()).hexdigest()==case['whole_mutant_AST_sha256']
    rows.append({'id':case['id'],'target':target,'functional_first_oracle_kill':index!=3,'survivor_zero_kill':index==3,'only_reached_oracle_credited':True,'limit':row['attribution_limit'],'receipt_sha256':sha(folder/'receipt.json')})
peer=here/'causal-seven-completed-independent-peer-r11-v1.json'; assert sha(peer)=='e9f1ce80d99d6ad3c0b02fd7826e6df5d302b2644708e16f40540f20d4c4163c'
out=here/'causal7-completed-root-audit-v1.json'; assert not out.exists()
out.write_text(json.dumps({'status':'ROOT_CLOSED_COMPLETED_PRIVATE_FRAME_FINITE7_CAUSAL_AUDIT','packet_sha256':sha(packet),'independent_peer_sha256':sha(peer),'new_mutant_executions':7,'unique_selected_baseline_IDs':6,'baseline52_reruns':0,'functional_first_oracle_kills':6,'survivor_zero_kill_credit':1,'infrastructure_no_credit':0,'evidence243_source24_and_other23_each_exact':True,'rows':rows,'CF02_limit':'Only fixed refusal plus exact source changed argument; downstream validation not reached/credited.','CF04_limit':'Independent exact result-type guard retained, observed survivor; no mutation score inflation.','actual_B8_CFE_S01_or_provider_delivery_readiness_risk_economics_accepted':False,'no_runtime_by_auditor':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'functional_first_oracle_kills':6,'survivor_no_credit':1}))
