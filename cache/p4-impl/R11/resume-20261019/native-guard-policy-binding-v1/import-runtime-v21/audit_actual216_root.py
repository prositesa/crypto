"""Run only after normal actual216 terminal; close all source/raw/statics without reruns."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
before=here/'actual216-before.json';freeze=load(before)
host_path=here/'actual216-host-result.json';host=load(host_path)
assert host['freeze_sha256']==sha(before) and host['all969_same2_inventory970_hashonly_and_head_status_exact']
pins=freeze['actual_expected969_pins'];extras=freeze['ignored_extra_file_pins_hash_only_no_config_content']
inventory=runpy.run_path(str(here.parent.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
def stable():
    assert len(pins)==969 and all(sha(root/n)==d for n,d in pins.items())
    assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
    assert all(sha(root/n)==d for n,d in extras.items())
    assert inventory()==set(pins)|set(extras) and len(inventory())==970
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['published_claim_head']=='18c7e3b60287e5a860ba3b1106cfed17d0148b39'
    assert git('status','--porcelain')==freeze['status']
stable()
assert sha(here/'actual3-adoption.json')=='812022b684194b05111c6f05a526a941c44a6b71ecfbf3ed91a266425a36f347'
candidate=load(here/'candidate.json')
assert len(candidate['paths'])==3
assert set(git('diff','--name-only').splitlines())==set(candidate['paths'])
assert git('diff','--cached','--name-only')=='' and git('ls-files','--others','--exclude-standard')==''
assert all(sha(root/n)==row['candidate_sha256']==sha(here/'source'/n) for n,row in candidate['paths'].items())
old=load(here/'before-repair2.json')['pins']
assert all(d==old[n] for n,d in pins.items() if n not in candidate['paths'])
run=root/'.cache/linux-gate'/freeze['label']/'run-0001'
raw=(run/'pytest-B.log').read_text(encoding='utf-8');summary=load(run/'summary.json')
inner,=[json.loads(s.removeprefix('LINUX-GATE-RESULT ')) for s in raw.splitlines() if s.startswith('LINUX-GATE-RESULT ')]
assert set(summary)=={'label','head','verdict','findings',*inner} and all(summary[k]==v for k,v in inner.items())
assert summary['label']==freeze['label']=='R11-GUARD-IMPORT-RUNTIME-ACTUAL216'
assert summary['head']==freeze['published_claim_head']
assert inner['python']=='3.14.8' and inner['machine']=='x86_64'
assert set(inner['steps'])=={'snapshot','install','pytest-B'}
assert inner['steps']['snapshot']['files']==970 and inner['steps']['snapshot']['skipped']==0
assert inner['steps']['snapshot']['exit']==inner['steps']['install']['exit']==0
report=inner['steps']['pytest-B']['report']
assert report=={'exit_status':0,'outcomes':{'passed':216},'deselected':0,'failures':[],'skips':{}}
assert summary['verdict']=='GREEN' and not summary['findings']
assert host['exit']==inner['steps']['pytest-B']['exit']==0 and '216 passed in ' in raw
command,=[s for s in raw.splitlines() if s.startswith('===== pytest-B:')]
assert host['command']==freeze['command']
assert host['command'][:10]==['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label',freeze['label'],'--leg','B','--','--tb=line']
assert len(host['command'][10:])==11 and command.endswith(' -q --tb=line '+' '.join(host['command'][10:]))
statics=here/'actual-statics-run0001/receipt.json'
assert sha(statics)==freeze['statics_sha256']=='ac2591ef71acfbc2cbf9014339590d0afb1e93291fc97ca457c86e87ec9cdcb6'
s=load(statics);assert len(s['checks'])==3 and s['all969_same2_inventory970_exact']
for row in s['checks']:
    assert row['exit']==0
    for stream in ('stdout','stderr'):
        assert sha(statics.parent/(row['label']+'.'+stream))==row[stream+'_sha256']
assert sha(root/'scripts/linux_ledger.json')=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
stable()
out=here/'actual216-root-completed-audit.json';assert not out.exists()
out.write_text(json.dumps({'status':'CLEAR_ACTUAL_FOCUSED216_ONLY','actual216_pass':True,
    'whole_or_full_R11_acceptance':False,'freeze_sha256':sha(before),'host_sha256':sha(host_path),
    'all969_same2_inventory970_head_status_and_hashonly_extra_stable':True,'actual3_and_other966_exact':True,
    'actual_statics3_all0':True,'report':report,'seconds':inner['steps']['pytest-B']['seconds'],
    'max_rss_kib':inner['max_rss_kib'],'raw_sha256':{p.name:sha(p) for p in run.iterdir() if p.is_file()},
    'next':'After independent audit and any concurrent quality freeze close, update original HF/SAME2, commit actual3 under published18c claim, normal sync then fresh969/SAME2/970 freeze for normal whole gate. Expected24169 perleg, not observed or accepted yet.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'actual216_pass':True,'seconds':inner['steps']['pytest-B']['seconds']}))
