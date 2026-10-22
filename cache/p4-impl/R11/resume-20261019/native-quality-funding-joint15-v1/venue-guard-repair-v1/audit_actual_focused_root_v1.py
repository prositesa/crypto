"""Close completed actual focused raw reports before releasing the actual980 epoch."""
import collections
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
freeze_path=here/'actual-focused-before.json'; freeze=load(freeze_path)
assert sha(freeze_path)=='e7b044546cbf3b060f619f02ffa6cd701ff9975ae8d371aa75fa0715ee5dea36'
host_path=here/'actual-focused-host-result.json'; assert sha(host_path)=='a585e8f33f79222f43c62c6f62f6aad107b28419dbcadbb677fe6548c703a46e'
host=load(host_path); assert host['exit']==0 and host['freeze_sha256']==sha(freeze_path)
assert host['command']==freeze['command']
inventory=runpy.run_path(str(here.parent.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
def stable():
    assert len(freeze['expected980_pins'])==980 and all(sha(root/n)==d for n,d in freeze['expected980_pins'].items())
    assert all(sha(Path(n))==d for n,d in freeze['same2_pins'].items())
    assert all(sha(root/n)==d for n,d in freeze['hash_only_extras'].items())
    assert inventory()==set(freeze['expected980_pins'])|set(freeze['hash_only_extras']) and len(inventory())==981
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head']
    assert git('status','--porcelain')==freeze['status']
stable()
gate=root/'.cache/linux-gate'/freeze['label']/'run-0001'; raw_path=gate/'pytest-B.log'; raw=raw_path.read_text(encoding='utf-8')
marker='LINUX-GATE-RESULT '
reports=[json.loads(line[len(marker):]) for line in raw.splitlines() if line.startswith(marker)]; assert len(reports)==1
data=reports[0]; step=data['steps']['pytest-B']; report=step['report']
assert set(data['steps'])=={'snapshot','install','pytest-B'}
assert data['steps']['snapshot']['files']==981 and data['steps']['snapshot']['skipped']==0
assert data['steps']['snapshot']['exit']==data['steps']['install']['exit']==0
assert data['machine']=='x86_64' and data['python']=='3.14.8'
assert step['exit']==report['exit_status']==0 and report['outcomes']=={'passed':245}
assert report['deselected']==0 and not report['failures'] and not report['skips']
vv=[(m.group(1),m.group(2)) for m in re.finditer(r'^(tests/.+?) (PASSED|FAILED|SKIPPED|ERROR)(?:\s+\[.*\])?\s*$',raw,re.MULTILINE)]
assert len(vv)==len({n for n,o in vv})==245 and all(o=='PASSED' for n,o in vv)
counts=collections.Counter(n.split('::',1)[0] for n,o in vv)
expected={'tests/unit/domain/test_funding_history.py':86,'tests/unit/binance_market/test_coin_m_funding_history.py':77,'tests/architecture/test_venue_static.py':79,'tests/architecture/test_import_contracts.py':1,'tests/architecture/test_tripwires.py':2}
assert dict(counts)==expected
assert any('funding-history listed site without its guard' in n for n,o in vv)
assert any('funding-history guard on the wrong operand' in n for n,o in vv)
assert any('funding-history exact operand is guarded' in n for n,o in vv)
assert 'tests/architecture/test_venue_static.py::test_every_binary_branch_over_the_segments_is_listed_and_guarded' in dict(vv)
host_stdout=(here/'actual-focused-host.stdout.txt').read_text(encoding='utf-8')
assert [json.loads(line[len(marker):]) for line in host_stdout.splitlines() if line.startswith(marker)]==reports
assert not (here/'actual-focused-host.stderr.txt').read_bytes()
assert sha(root/'scripts/linux_ledger.json')==freeze['original_ledger_sha256']=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
stable()
out=here/'actual245-completed-root-audit-v1.json'; assert not out.exists()
out.write_text(json.dumps({'status':'ROOT_CLOSED_ACTUAL_FOCUSED245_RAW_AND_FREEZE','host_sha256':sha(host_path),'freeze_sha256':sha(freeze_path),'raw_sha256':sha(raw_path),'passed':245,'module_counts_observed':dict(counts),'unique_verbose_passed_IDs':[n for n,o in vv],'fail_error_skip_deselect':0,'real_VEN1_original_failed_control_now_PASS':True,'missing_and_wrong_operand_guard_causal_snippets_PASS':True,'native_Bybit_OKX_refusals_included':True,'all980_SAME2_981_hashonly_HEAD_origin_status_exact':True,'old_combined_whole_RED_retained':True,'component_fullR11_or_whole_acceptance':False,'next':'Independent completed audit before edits; commit exact3+HF/SAME2 and sync, then justified whole run0002.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'actual_passed':245,'counts':dict(counts)}))
