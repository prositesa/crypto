"""Terminal-only normal CLI focus audit; source/metadata/raw reads, no runtime rerun."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[5]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
git=lambda *args:subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*args],cwd=ROOT).decode().strip()
freeze_path=BASE/'actual-focused-before.json'
host_path=BASE/'actual-focused-host-result.json'
assert sha(freeze_path)=='e7b044546cbf3b060f619f02ffa6cd701ff9975ae8d371aa75fa0715ee5dea36'
assert sha(host_path)=='a585e8f33f79222f43c62c6f62f6aad107b28419dbcadbb677fe6548c703a46e'
freeze=read(freeze_path);host=read(host_path)
assert host['exit']==0 and host['all980_SAME2_981_hashonly_HEAD_origin_status_exact']
assert host['freeze_sha256']==sha(freeze_path) and host['command']==freeze['command']
pins=freeze['expected980_pins']
assert len(pins)==980 and len(freeze['same2_pins'])==2
assert set(freeze['hash_only_extras'])=={'.claude/settings.local.json'}
observe=BASE.parent.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'
assert sha(observe)=='e8f7f1071444916de33f7ce55385b8cd4d8aee08d58003f7d21cf2b090834a9e'
inventory=runpy.run_path(str(observe),run_name='metadata_only')['inventory']
packet_path=BASE/'packet.json'
assert sha(packet_path)==freeze['candidate_packet_sha256']=='f9eb9110cb077b1c36ff8b6e19c3ba53a0be8132a249b4bd475b4647f5965a6f'
packet=read(packet_path)
def stable():
    assert all(sha(ROOT/p)==h for p,h in pins.items())
    assert all(sha(Path(p))==h for p,h in freeze['same2_pins'].items())
    assert all(sha(ROOT/p)==h for p,h in freeze['hash_only_extras'].items())
    assert inventory()==set(pins)|set(freeze['hash_only_extras'])
    assert set(git('ls-files').splitlines())==set(pins)
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head']=='d98efcac96f769b07a82f6b312f304090ad34d26'
    assert git('status','--porcelain')==freeze['status']
    assert set(git('diff','--name-only').splitlines())==set(packet['candidate_pins'])
    assert not git('diff','--cached','--name-only')
stable()
claim_path=BASE.parent/'venue-guard-repair-actual3-claim-root-v1.json'
assert sha(claim_path)==freeze['claim_sha256']=='d3d1e5f425960d825b9f8666909eef41a40ac4ac22a90d8dbace5d0c06e62f17'
assert read(claim_path)['paths_preimages']==packet['preimage_pins']
for rel,h in packet['candidate_pins'].items():
    assert pins[rel]==sha(ROOT/rel)==sha(BASE/'candidate'/rel)==sha(BASE/'frozen-candidate3'/rel)==h
    assert sha(BASE/'preimages'/rel)==packet['preimage_pins'][rel]
peer_path=BASE/'source-static-completed-independent-peer-r11-v1.json'
assert sha(peer_path)=='b0c4135edd51ca06e13a273b86394aed00898a672f06042f8394fc6995ae0106'
assert sha(BASE/'source-three-inverse-independent-peer-r11-v1.json')=='fa4eb38cbc73a30daae2957c83b6fe37464fe69c9faa6dbde2bd95e4585db3f1'
assert sha(BASE/'source-static-completed-root-review-v1.json')=='d762ce8f11cd045c532651042a839fd1045c2fc93a6689918fc92a8bc9e732e0'
assert sha(ROOT/'scripts/linux_ledger.json')==freeze['original_ledger_sha256']=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
run=ROOT/'.cache/linux-gate/R11-FUNDING-VENUE-FOCUSED/run-0001'
raw_path=run/'pytest-B.log';raw=raw_path.read_text(encoding='utf-8')
payloads=[json.loads(line.split(' ',1)[1]) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert len(payloads)==1
result=payloads[0];summary=read(run/'summary.json')
assert summary['head']==freeze['head'] and summary['label']==freeze['label']=='R11-FUNDING-VENUE-FOCUSED'
assert summary['verdict']=='GREEN' and summary['findings']==[]
for key,value in result.items():assert summary[key]==value
assert result['python']=='3.14.8' and result['machine']=='x86_64'
steps=result['steps']
assert set(steps)=={'snapshot','install','pytest-B'}
assert steps['snapshot']['exit']==steps['install']['exit']==steps['pytest-B']['exit']==0
assert steps['snapshot']['files']==981 and steps['snapshot']['skipped']==0
report=steps['pytest-B']['report']
assert report=={'exit_status':0,'outcomes':{'passed':245},'deselected':0,'failures':[],'skips':{}}
selectors=['tests/unit/domain/test_funding_history.py','tests/unit/binance_market/test_coin_m_funding_history.py','tests/architecture/test_venue_static.py','tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract','tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src','tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src']
assert freeze['command']==['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label',freeze['label'],'--leg','B','--','--tb=line','-vv',*selectors]
install='===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work'
command='===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q --tb=line -vv '+' '.join(selectors)
assert [line for line in raw.splitlines() if line.startswith('===== ')]==['===== snapshot',install,command]
assert 'rootdir: /work' in raw and 'configfile: pyproject.toml' in raw and 'collecting ... collected 245 items' in raw
assert 'pytest-9.1.1' in raw and 'hypothesis-6.168.5' in raw and 'anyio-4.15.1' in raw and re.search(r'\b245 passed in ',raw)
ids=re.findall(r'^(tests/.+?) PASSED\s+\[\s*\d+%\]',raw,re.M)
assert len(ids)==len(set(ids))==245
assert not re.findall(r'^tests/.+? (?:FAILED|ERROR|SKIPPED|XFAILED|XPASSED)\s+\[',raw,re.M)
counts=Counter(n.split('::',1)[0] for n in ids)
expected_counts={selectors[0]:86,selectors[1]:77,selectors[2]:79,'tests/architecture/test_import_contracts.py':1,'tests/architecture/test_tripwires.py':2}
assert counts==expected_counts
assert all(selector in ids for selector in selectors[3:])
new_ids=[selectors[0]+'::test_only_the_explicit_native_coin_m_venue_is_accepted['+v+']' for v in ('BYBIT_LINEAR','OKX_SWAP')]+[
 selectors[2]+'::test_a_violating_snippet_is_flagged_by_its_rule[funding-history listed site without its guard]',
 selectors[2]+'::test_a_violating_snippet_is_flagged_by_its_rule[funding-history guard on the wrong operand]',
 selectors[2]+'::test_a_clean_snippet_is_not_flagged[funding-history exact operand is guarded before its branch]']
assert set(new_ids)<=set(ids)
assert selectors[2]+'::test_every_binary_branch_over_the_segments_is_listed_and_guarded' in ids
host_stdout=(BASE/'actual-focused-host.stdout.txt').read_text(encoding='utf-8')
assert not (BASE/'actual-focused-host.stderr.txt').read_bytes()
host_payload=[json.loads(line.split(' ',1)[1]) for line in host_stdout.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert host_payload==payloads and host_stdout.rstrip().endswith('GREEN R11-FUNDING-VENUE-FOCUSED: pytest-B')
stable()
out={'status':'CLOSED_ACTUAL_VENUE3_NORMAL_LINUX_B_FOCUSED245_INDEPENDENT_AUDIT','reviewer':'/root/r11_feasibility','actual245_pass':True,'actual_focused_pass':True,'freeze_sha256':sha(freeze_path),'host_receipt_sha256':sha(host_path),'published_claim_sha256':sha(claim_path),'head_origin':freeze['head'],'source980_SAME2_inventory981_hashonly_HEAD_status_exact_before_after':True,'actual3_exact_final_candidate3_and_preimages_retained':True,'own_whole_AST_source_delta_and_static_peer_sha256':sha(peer_path),'observed_passed_unique_IDs':245,'observed_module_counts':dict(counts),'five_new_direct_cases_passed':new_ids,'full_real_venue_scan_import_contract_HYG_scope_passed':True,'snapshot981_skipped0':True,'report_failure_error_skip_deselect':0,'python':'3.14.8','machine':'x86_64','leg':'B','step_seconds':steps['pytest-B']['seconds'],'host_seconds':host['seconds'],'raw_pins':{'pytest-B.log':sha(raw_path),'summary.json':sha(run/'summary.json'),'host.stdout':sha(BASE/'actual-focused-host.stdout.txt'),'host.stderr':sha(BASE/'actual-focused-host.stderr.txt')},'actual_unique_successful_nodeids':ids,'normal_CLI':freeze['command'],'earlier_whole_RED_and_VEN1_fingerprint_preserved':True,'ledger_not_changed':True,'actual_source3_focused_component_evidence_only':True,'whole_or_full_R11_acceptance':False,'limits':'Normal CLI focused legB only, no new full gate claim. Actual normal focus summary records Python/platform/snapshot/report, not imageID or independent daemon execution attestation; no such additional proof is inferred. Original whole RED remains honest and another full gate is required. Review performed only terminal artifact/hash/read-only Git inventory, no product imports/collection/runtime/rerun/source/HF/SAME2/Git/sync writes.','auditor_sha256':sha(Path(__file__))}
target=BASE/'actual-focused-independent-completed-peer-r11-v1.json'
assert not target.exists()
target.write_bytes((json.dumps(out,indent=2)+'\n').encode())
print(json.dumps({'path':str(target),'sha256':sha(target),'observed_passed':245,'status':out['status']}))
