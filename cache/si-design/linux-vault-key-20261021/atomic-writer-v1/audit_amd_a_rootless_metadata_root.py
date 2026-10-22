"""Audit terminal harness92 separately from actual53 PASS; no rerun or relabel."""
import base64
import collections
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

here=Path(__file__).resolve().parent; sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest(); load=lambda p:json.loads(p.read_bytes())
epoch=here/'fresh-runtime/epoch-1792645637543712300'; leg=epoch/'amd64-A'
assert sha(epoch/'terminal.json')=='e6a909314e908cb9e28f089a1e4afcc88c332b81d976f7d8d60e9b85e88067ea'
assert sha(leg/'receipt.json')=='3f9124858d4c04271c379a325eb59f87c27cf43975d77575cf53190105a981de'
terminal=load(epoch/'terminal.json'); receipt=load(leg/'receipt.json')
assert terminal['status']=='RED_STOPPED' and len(terminal['legs'])==1 and receipt['exit']==92
for stream in ['stdout','stderr']:assert sha(leg/(stream+'.txt'))==receipt[stream+'_sha256']
raw=(leg/'stdout.txt').read_text(encoding='utf-8'); marker='ATOMIC_RUNTIME_RESULT '
payloads=[json.loads(line[len(marker):]) for line in raw.splitlines() if line.startswith(marker)]; assert len(payloads)==1
proof=payloads[0]; report=base64.b64decode(proof.pop('junit_raw_base64'),validate=True)
assert proof==receipt['proof'] and hashlib.sha256(report).hexdigest()==proof['junit_raw_sha256']
assert proof['pytest_exit']==0 and not proof['all53_passed_no_skips_errors'] and proof['collection_errors']==[]
target='tests/safebox/vault/test_atomic_file_replace.py'
assert proof['pytest_command'][-1]==target and '--rootdir=/tmp/source' not in proof['pytest_command']
assert proof['pytest_command'][:3]==['--strict-markers','-c','/control/pytest.ini'] and 'rootdir: /control' in raw
ids=proof['collected_unique_nodeids']; assert len(ids)==len(set(ids))==53 and all(n.startswith('::test_') for n in ids)
assert len({n.split('[',1)[0] for n in ids})==22
rows=re.findall(r'^\.\./\.\./control(::.+?) <- \.\./tmp/source/(.+?) PASSED \[\s*\d+%\]$',raw,re.M)
assert len(rows)==53 and [n for n,p in rows]==ids and {p for n,p in rows}=={target}
reports=proof['reports']; assert len(reports)==159 and all(r['outcome']=='passed' for r in reports)
assert collections.Counter((r['nodeid'],r['when']) for r in reports)==collections.Counter((n,s) for n in ids for s in ['setup','call','teardown'])
tree=ET.fromstring(report); cases=list(tree.iter('testcase')); assert len(cases)==53
assert [case.attrib['name'] for case in cases]==[n[2:] for n in ids]
assert not any(list(tree.iter(name)) for name in ['failure','error','skipped'])
assert proof['architecture']=='amd64' and proof['machine']=='x86_64' and proof['leg']=='A' and '3.14.8' in proof['python']
assert proof['uid']==proof['gid']==1000 and proof['HOME']=='/home/tester' and proof['utf8_mode']==0 and proof['LC_ALL']=='C' and proof['PYTHONUTF8']=='0'
assert proof['network_interfaces']==['lo'] and proof['security_status']=={'CapEff':'0000000000000000','NoNewPrivs':'1'}
assert proof['source21_before_after_exact'] and proof['unexpected_product_or_old_test_modules']==[]
assert receipt['source21_pins']==terminal['source21_pins']==load(here/'source-static-preparation-packet-01a16039.json')['source21_pins']
for n,d in receipt['source21_pins'].items():assert sha(here/'source'/n)==sha(epoch/'source'/n)==d
assert not receipt['timed_out'] and not receipt['original_reader70_composition133_and_old_suites_executed'] and not receipt['causal_checks_executed']
out=epoch/'root-terminal-metadata-audit.json'; assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_ROOT_AMD_A_ACTUAL53_PASS_ORIGINAL_HARNESS92_RETAINED','original_terminal_sha256':sha(epoch/'terminal.json'),'original_receipt_sha256':sha(leg/'receipt.json'),'original_harness_exit':92,'pytest_exit':0,'observed_unique_actual_passes':53,'observed_families':22,'159_setup_call_teardown_all_pass':True,'unique_vv_arrow_module_hook_and_XML_exact_mapping':True,'canonical_observed_ids':[target+n for n in ids],'source21_exact_before_after':True,'original_harness_result_reclassified':False,'all_four_legs_accepted':False,'permitted_next_scope':'Independent identical diagnosis then separate harness epoch adds only --rootdir=/tmp/source and runs the three UNEXECUTED legs. Reuse this actual AMD-A53 with explicit metadata mapping; never rerun for cosmetic IDs. No source/test changes or old suites/causal/adoption acceptance.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'actual53_passed':True,'original_harness92_retained':True}))
