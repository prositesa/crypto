"""Audit actual new53 in four Linux legs, with original rootless AMD-A mapped honestly."""
import base64
import collections
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest(); load=lambda p:json.loads(p.read_bytes())
packetfile=here/'fresh-runtime-union-packet-01a16039.json'; assert sha(packetfile)=='fa3583e9e79cf95bade7095ee7271f8dbf7f524958fc7d1e59b0423bf16cbe12'
packet=load(packetfile); prep=load(here/'source-static-preparation-packet-01a16039.json')
assert packet['source21_pins']==prep['source21_pins'] and packet['base20_pins']==prep['base20_pins']
for n,d in packet['source21_pins'].items():assert sha(here/'source'/n)==sha(here/'frozen-source21'/n)==d
for n,d in packet['base20_pins'].items():assert sha(here.parent/'authenticated-reader-v1/source'/n)==d
for n,d in packet['scanner13_pins'].items():assert sha(root/n)==d
for n,d in packet['external_closed_pins'].items():assert sha(here/n)==d
manifestfile=here/packet['evidence']['path']; assert sha(manifestfile)==packet['evidence']['sha256']
manifest=load(manifestfile); assert len(manifest)==103 and all(sha(here/n)==d for n,d in manifest.items())
assert len(packet['observed_legs'])==4 and packet['observed_total_case_executions']==212
target='tests/safebox/vault/test_atomic_file_replace.py'
old=here/'fresh-runtime/epoch-1792645637543712300'; oldaudit=load(old/'root-terminal-metadata-audit.json')
assert sha(old/'root-terminal-metadata-audit.json')=='a9e676b59060392408675b4919b685f42d6f7554092a7a2086afeeda2ef8cfaa'
assert oldaudit['observed_unique_actual_passes']==53 and oldaudit['original_harness_exit']==92
assert sha(old/'metadata-diagnosis-independent-r11-v1.json')=='65b6a4007b6ed435b81f02663e576758ea900bde67fda52d50d88bac4fd64c5c'
expected=oldaudit['canonical_observed_ids']; assert len(expected)==len(set(expected))==53
observed=[]
for row in packet['observed_legs']:
    folder=here/row['epoch']/row['leg']; receipt=load(folder/'receipt.json'); proof=receipt['proof']
    assert sha(folder/'receipt.json')==row['receipt_sha256']
    assert receipt['source21_pins']==packet['source21_pins']
    for n,d in packet['source21_pins'].items():assert sha(here/row['epoch']/'source'/n)==d
    assert all(sha(folder/(s+'.txt'))==receipt[s+'_sha256']==row[s+'_sha256'] for s in ['stdout','stderr'])
    raw=(folder/'stdout.txt').read_text(encoding='utf-8'); marker='ATOMIC_RUNTIME_RESULT '
    payload=[json.loads(line[len(marker):]) for line in raw.splitlines() if line.startswith(marker)]; assert len(payload)==1
    result=payload[0]; xml=base64.b64decode(result.pop('junit_raw_base64'),validate=True)
    assert result==proof and hashlib.sha256(xml).hexdigest()==proof['junit_raw_sha256']==row['raw_junit_sha256']
    assert proof['pytest_exit']==0 and proof['collection_errors']==[]
    ids=proof['collected_unique_nodeids']; assert len(ids)==len(set(ids))==53 and len(proof['families'])==22
    if row['leg']=='amd64-A':
        assert receipt['exit']==92 and [target+n for n in ids]==expected
    else:
        assert receipt['exit']==0 and proof['all53_passed_no_skips_errors'] and ids==expected
        assert '--rootdir=/tmp/source' in proof['pytest_command']
        actual=re.findall(r'^(tests/safebox/vault/test_atomic_file_replace\.py::.+?) PASSED \[\s*\d+%\]$',raw,re.M)
        assert actual==ids and 'rootdir: /tmp/source' in raw
    reports=proof['reports']; assert len(reports)==159 and all(r['outcome']=='passed' for r in reports)
    assert collections.Counter((r['nodeid'],r['when']) for r in reports)==collections.Counter((n,phase) for n in ids for phase in ['setup','call','teardown'])
    tree=ET.fromstring(xml); cases=list(tree.iter('testcase')); assert len(cases)==53
    assert [c.attrib['name'] for c in cases]==[n.split('::',1)[1] for n in ids]
    assert not any(list(tree.iter(n)) for n in ['failure','error','skipped'])
    architecture,leg=row['leg'].split('-')
    assert proof['architecture']==architecture and proof['leg']==leg and '3.14.8' in proof['python']
    assert proof['machine']=={'amd64':'x86_64','arm64':'aarch64'}[architecture]
    assert proof['uid']==proof['gid']==1000 and proof['HOME']=='/home/tester'
    assert proof['utf8_mode']==(0 if leg=='A' else 1) and proof['PYTHONUTF8']==('0' if leg=='A' else '1')
    assert proof['LC_ALL']==('C' if leg=='A' else 'C.UTF-8') and (leg=='A' or proof['TZ']=='UTC')
    assert proof['network_interfaces']==['lo'] and proof['security_status']=={'CapEff':'0000000000000000','NoNewPrivs':'1'}
    assert proof['vault_test_mode']=='0o700' and proof['source21_before_after_exact'] and proof['unexpected_product_or_old_test_modules']==[]
    command=receipt['command']; assert command[command.index('--network')+1]=='none' and '--read-only' in command and command[command.index('--user')+1]=='1000:1000'
    assert receipt['image']==row['image']==('sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba' if architecture=='amd64' else 'sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e')
    observed.append({'leg':row['leg'],'passed':53,'families':22,'failed':0,'errors':0,'skipped':0,'original_harness_exit':receipt['exit'],'raw_receipt_sha256':sha(folder/'receipt.json')})
assert {r['leg'] for r in observed}=={'amd64-A','amd64-B','arm64-A','arm64-B'}
assert not packet['old_reader70_composition133_or_older_suites_executed'] and not packet['causal10_plan_executed_or_authorized']
assert load(old/'terminal.json')['status']=='RED_STOPPED'
out=here/'runtime53-four-union-completed-root-audit.json'; assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_ROOT_ACTUAL53_EACH_FOUR_LEGS_DISTINCT_EPOCH_UNION','packet_sha256':sha(packetfile),'source21_base20_scanners13_evidence103_exact':True,'observed':observed,'actual_unique_cases_each_leg':53,'actual_case_executions':212,'same_actual_canonical_ids_each_leg':expected,'old_AMD_A_harness92_RED_and_mapping_audits_retained':True,'single_four_leg_GREEN_epoch_claimed':False,'all_four_focused_baselines_pass':True,'old_suites_or_causal_executed':False,'public_writer_actual_SI3_or_full_R11_acceptance':False,'scope':'Conditional private complete-file syscall mechanics only. Trusted internal owner/auth/heldFD/flock/lifetime premises, no 5s owner or lostupdate/time/nonce/backup/service/powerloss/antirollback evidence.','next':'Independent completed audit then separate finite10causal release after frame4cache runtime terminal; no repeated successful53baseline.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'passed_each_leg':53,'observed_case_executions':212,'original_RED92_retained':True}))
