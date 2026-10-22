"""Audit fresh seven IDs and disjoint historical442 without rerunning either suite."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
freeze=load(here/'oracle7-before.json'); host=load(here/'oracle7-host-result.json')
assert host['exit']==0 and host['freeze_sha256']==sha(here/'oracle7-before.json')
assert host['command']==['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label','R11-FUNDING-ORACLE7','--leg','B','--','--tb=line','-vv',*freeze['failed7']]
def stable():
    assert len(freeze['pins'])==980 and all(sha(root/n)==d for n,d in freeze['pins'].items())
    assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
    extra=freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert all(sha(root/n)==d for n,d in extra.items())
    inventory=runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
    assert inventory()==set(freeze['pins'])|set(extra) and len(inventory())==981
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head'] and git('status','--porcelain')==freeze['status_porcelain']
stable()
gate=root/'.cache/linux-gate/R11-FUNDING-ORACLE7/run-0001'; summary=load(gate/'summary.json')
raw=(gate/'pytest-B.log').read_text(encoding='utf-8'); stdout=(here/'oracle7-host.stdout.txt').read_text(encoding='utf-8')
assert summary['head']==freeze['head'] and summary['verdict']=='GREEN' and not summary['findings']
assert summary['python']=='3.14.8' and summary['machine']=='x86_64'
assert summary['steps']['snapshot']['files']==981 and summary['steps']['snapshot']['skipped']==0 and summary['steps']['install']['exit']==0
assert set(summary['steps'])=={'snapshot','install','pytest-B'}
report=summary['steps']['pytest-B']['report']; assert report=={'exit_status':0,'outcomes':{'passed':7},'deselected':0,'failures':[],'skips':{}}
rows=re.findall(r'^(tests/.+?)\s+(PASSED|FAILED)\s+\[\s*\d+%\]',raw,re.M)
assert len(rows)==7 and len({n for n,s in rows})==7 and [n for n,s in rows]==freeze['failed7'] and all(s=='PASSED' for n,s in rows)
assert 'collected 7 items' in raw and (here/'oracle7-host.stderr.txt').read_bytes()==b''
marker='LINUX-GATE-RESULT '
gp=[json.loads(line[len(marker):]) for line in raw.splitlines() if line.startswith(marker)]
hp=[json.loads(line[len(marker):]) for line in stdout.splitlines() if line.startswith(marker)]
assert len(gp)==len(hp)==1 and gp==hp and gp[0]['steps']==summary['steps']
prior=root/'.cache/linux-gate/R11-FUNDING-HISTORY-FOCUSED/run-0001/pytest-B.log'
assert sha(prior)=='232ca70e09e8ef62042a855457d45f08151308080ced59dacf805d491a890ef8'
oldrows=re.findall(r'^(tests/.+?)\s+(PASSED|FAILED)\s+\[\s*\d+%\]',prior.read_text(encoding='utf-8'),re.M)
passed442={n for n,s in oldrows if s=='PASSED'}; failed7={n for n,s in oldrows if s=='FAILED'}
assert len(passed442)==442 and failed7==set(freeze['failed7']) and not passed442&failed7
assert len(passed442|failed7)==449
oldfreeze=load(here/'actual15-adoption-and-freeze.json')
target=freeze['only_test_oracle_changed']
assert all(freeze['pins'][n]==d for n,d in oldfreeze['actual_expected980_pins'].items() if n not in {target,'docs/HANDOFF.md'})
assert sha(root/target)=='04c8f6beff39fd3c0dd46c63bca5f62b79f8d6362c46612c5e88aef565df0945'
original=ast.parse((here/'test-oracle-repair-v1/original-test.py').read_bytes()); restored=ast.parse((root/target).read_bytes())
inverse={r'^funding_history:response\?exceeds\?requested\?limit$':'exceeds requested limit',r'^funding_history\.row:expected\?native\?text\?keys$':'native text keys',r'^funding_history:rows\?differ\?from\?request$':'differ from request'}
changed=0
for node in ast.walk(restored):
    if isinstance(node,ast.keyword) and node.arg=='match' and isinstance(node.value,ast.Constant) and node.value.value in inverse:
        node.value.value=inverse[node.value.value]; changed+=1
assert changed==5 and ast.dump(restored,include_attributes=False)==ast.dump(original,include_attributes=False)
evidence={str(p.relative_to(root)):sha(p) for p in [here/'oracle7-before.json',here/'oracle7-host-result.json',here/'oracle7-host.stdout.txt',here/'oracle7-host.stderr.txt',gate/'pytest-B.log',gate/'summary.json',prior,here/'oracle-repair-source-root-review.json',here/'oracle-repair-published-claim.json']}
stable()
out=here/'oracle7-completed-root-audit.json'; assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_ROOT_NORMAL_LINUX_B_FRESH7_PASS_DISJOINT_UNION449','fresh7_pass':True,'fresh7_observed_unique_ids':freeze['failed7'],'unchanged442_reused_disjoint_ids':sorted(passed442),'disjoint_union_passed449':True,'single_final449_suite_run_claimed':False,'all980_SAME2_inventory981_hashonly_HEAD_origin_status_exact':True,'wholeAST_inverse_only5_match_constants_exact':True,'other978_snapshot_files_unchanged_besides_test_and_handoff':True,'original449_RED_immutable':True,'evidence_pins':evidence,'component_or_whole_acceptance':False,'next':'Independent7 audit then fixedtest+HF/SAME2 commit/sync; one fresh combined whole originalledger/baseline/image.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out),'fresh_passed':7,'reused_unchanged_disjoint_passed':442,'total_unique_disjoint':449}))
