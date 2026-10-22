"""Root completed actual52 four-leg artifact audit; no source or runtime mutation."""
import base64
import collections
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest(); load=lambda p:json.loads(p.read_bytes())
packetfile=here/'fresh-four-runtime-packet-v1.json'; assert sha(packetfile)=='8bb2798909c44ee3fc10cd8f8fc786be51b97a4cbc69cc80cd591eb1d0604208'
packet=load(packetfile); original=here/'packet.json'
assert sha(original)==packet['original_static_packet']['sha256']=='9f314a998f7ae8ba9fe836863fc4462994ffc3b99eb40e759fcdfad2c41f76c8'
prep=load(original); pins=packet['source24_pins']; assert len(pins)==24 and pins==prep['source_pins']
assert len(packet['evidence_pins'])==66 and all(sha(here/n)==d for n,d in packet['evidence_pins'].items())
assert all(sha(here/n)==d for n,d in prep['evidence_pins'].items())
for n,d in pins.items():
    assert sha(here/'source'/n)==d
    if n not in prep['new2']:assert sha(root/n)==d
base=here/'fresh-runtime/run0001'; terminal=load(base/'terminal.json')
expected=set(packet['observed']['actual_IDs']); assert len(expected)==52
assert len({n.split('[',1)[0] for n in expected})==19
observed=[]
for row in packet['observed']['legs']:
    folder=base/row['leg']; receipt=load(folder/'receipt.json'); assert sha(folder/'receipt.json')==row['receipt_sha256']
    proof=receipt['proof']; assert receipt['exit']==proof['exit']==proof['session_exit']==0
    assert receipt['source_stable'] and receipt['source_before']==receipt['source_after']==receipt['snapshot_after']==pins
    assert receipt['actual_original_dependencies_after']=={n:d for n,d in pins.items() if n not in prep['new2']}
    assert all(sha(folder/(s+'.txt'))==receipt[s+'_sha256']==row[s+'_sha256'] for s in ['stdout','stderr'])
    raw=(folder/'stdout.txt').read_text(encoding='utf-8')
    def marked(marker):
        rows=[line[len(marker):] for line in raw.splitlines() if line.startswith(marker)]; assert len(rows)==1
        return rows[0]
    start=json.loads(marked('FRAME_START ')); result=json.loads(marked('FRAME_RESULT ')); assert result==proof
    hookraw=base64.b64decode(marked('FRAME_HOOK_BASE64 '),validate=True)
    xmlraw=base64.b64decode(marked('FRAME_XML_BASE64 '),validate=True)
    assert hashlib.sha256(hookraw).hexdigest()==sha(folder/'hook.json')==proof['hook_sha256']==row['hook_sha256']
    assert hashlib.sha256(xmlraw).hexdigest()==proof['xml_sha256']==row['xml_sha256']
    hook=json.loads(hookraw); ids=hook['collected']; assert len(ids)==len(set(ids))==52 and set(ids)==expected
    assert hook['deselected']==[] and hook['session_exit']==hook['pytest_return']==0
    assert all(r['outcome']=='passed' for r in hook['collection_reports'])
    assert proof['reports']==hook['reports'] and len(proof['reports'])==156 and all(r['outcome']=='passed' for r in proof['reports'])
    assert collections.Counter((r['nodeid'],r['when']) for r in proof['reports'])==collections.Counter((n,p) for n in ids for p in ['setup','call','teardown'])
    vv=re.findall(r'^(tests/unit/brain/test_framed_exchange_boundary\.py::.+?) PASSED \[\s*\d+%\]$',raw,re.M)
    assert vv==ids
    tree=ET.fromstring(xmlraw); cases=list(tree.iter('testcase')); assert len(cases)==52
    assert [c.attrib['name'] for c in cases]==[n.split('::',1)[1] for n in ids]
    assert not any(list(tree.iter(n)) for n in ['failure','error','skipped'])
    arch,leg=row['leg'].split('-'); machine={'amd64':'x86_64','arm64':'aarch64'}[arch]
    assert proof['platform']==start['platform']==machine and proof['leg']==start['leg']==leg and proof['python']=='3.14.8'
    assert proof['uid']==start['uid']==1000 and proof['home']==start['home']=='/home/tester'
    assert start['utf8_mode']==int(leg=='B') and start['source_pins']==pins
    assert '--rootdir=/tmp/source' in start['pytest_args'] and start['pytest_args'][-1]=='tests/unit/brain/test_framed_exchange_boundary.py'
    assert '--strict-markers' in start['pytest_args'] and '--strict-config' in start['pytest_args'] and '-vv' in start['pytest_args']
    assert start['LC_ALL']=='C' if leg=='A' else start['LANG']=='C.UTF-8' and start['TZ']=='UTC'
    assert proof['source_before']==proof['source_after']==pins and proof['no_core_or_harness_import'] and proof['original_conftest_absent']
    assert all(path.startswith('/tmp/source/') for path in proof['module_origins'].values())
    command=receipt['command']; assert command[command.index('--network')+1]=='none' and '--read-only' in command and command[command.index('--user')+1]=='1000:1000'
    assert receipt['image']==row['image']==('sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba' if arch=='amd64' else 'sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e')
    observed.append({'leg':row['leg'],'passed':52,'fail_error_skip_deselect':0,'receipt_sha256':sha(folder/'receipt.json')})
assert {r['leg'] for r in observed}=={'amd64-A','amd64-B','arm64-A','arm64-B'}
out=here/'fresh52-four-completed-root-audit.json'; assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_ROOT_PRIVATE_TEST_ONLY_ACTUAL52_EACH_FOUR_LEGS','packet_sha256':sha(packetfile),'source24_original22_raw_exact_before_after':True,'new_evidence66_and_original90_exact':True,'raw_vv_hook_JUnit52_ids_and156phases_perleg_exact':True,'observed':observed,'actual_case_executions':208,'actual_unique_cases_each_leg':52,'actual_IDs':sorted(expected),'old139_63_75_87_suites_donated_or_rerun':False,'causal_executed':False,'production_application_or_actual_phase_accepted':False,'CFE_S01':'Actual B8owner NONCLEAR/SCOPE-EMPTY unchanged. These are private test fixture mechanics, not provider delivery/READY/STRONG/clock/journal/risk/execution/economic evidence.','next':'Independent completed audit then finite causal metadata review/release after kernel10 runtime terminal. No baseline52 rerun.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'passed_each_leg':52,'actual_case_executions':208}))
