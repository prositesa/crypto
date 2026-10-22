"""Root terminal raw and unchanged source audit, no product import or test rerun."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
freeze_path=here/'actual211-before-v18.json'
freeze=json.loads(freeze_path.read_text())
host_path=here/'actual211-host-v18-result.json'
host=json.loads(host_path.read_text())
assert host['freeze_sha256']==sha(freeze_path)
pins=freeze['pins']
extras=freeze['ignored_extra_file_pins_hash_only_no_config_content']
inventory=runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']

def unchanged():
    assert len(pins)==969 and all(sha(root/p)==v for p,v in pins.items())
    assert all(sha(Path(p))==v for p,v in freeze['shared_memory_pins'].items())
    assert all(sha(root/p)==v for p,v in extras.items())
    assert inventory()==set(pins)|set(extras) and len(inventory())==970
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head']==freeze['origin']=='d992815e0e42584877b8340641d2de131c0c9d38'
    assert git('status','--porcelain')==freeze['status']

unchanged()
bundle_path=here/'candidate-bundle-v18-pinned.json'
assert sha(bundle_path)==freeze['bundle_sha256']=='4542605c6c5399f638c8f5d4dc8f15a47f9344a6dd24f45c8da039cee2299328'
bundle=json.loads(bundle_path.read_text())
modified={p for p,v in bundle['paths'].items() if v['actual_preimage_sha256'] is not None}
added=set(bundle['paths'])-modified
assert len(modified)==6 and len(added)==1
assert set(git('diff','--name-only').splitlines())==modified and not git('diff','--cached','--name-only')
assert set(git('ls-files','--others','--exclude-standard').splitlines())==added
assert all(sha(root/p)==v['candidate_sha256']==sha(Path(v['candidate'])) for p,v in bundle['paths'].items())
prior=json.loads((here/'prototype-before-d992815e-v1.json').read_text())['pins']
assert len(prior)==968 and all(pins[p]==v for p,v in prior.items() if p not in modified)
assert sha(here/'actual-adoption-seven-v18.json')==freeze['adoption_sha256']=='3da46e9b931818c848b8f44e36c802bb7ec158b47181f7ba45fd203ba3e99c2b'
run=root/'.cache/linux-gate/R11-GUARD-BINDING-ACTUAL211/run-0001'
summary=json.loads((run/'summary.json').read_text())
raw=(run/'pytest-B.log').read_text(encoding='utf-8')
inner,=[json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert set(summary)=={'label','head','verdict','findings',*inner}
assert all(summary[k]==v for k,v in inner.items())
assert summary['head']==freeze['head'] and summary['label']==freeze['label']=='R11-GUARD-BINDING-ACTUAL211'
assert inner['python']=='3.14.8' and inner['machine']=='x86_64'
assert set(inner['steps'])=={'snapshot','install','pytest-B'}
assert inner['steps']['snapshot']['exit']==inner['steps']['install']['exit']==0
assert inner['steps']['snapshot']['files']==970 and inner['steps']['snapshot']['skipped']==0
report=inner['steps']['pytest-B']['report']
assert report=={'exit_status':0,'outcomes':{'passed':211},'deselected':0,'failures':[],'skips':{}}
assert host['exit']==inner['steps']['pytest-B']['exit']==0 and '211 passed in ' in raw
assert summary['verdict']=='GREEN' and summary['findings']==[]
assert host['command'][:10]==['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label',freeze['label'],'--leg','B','--','--tb=line']
command,=[s for s in raw.splitlines() if s.startswith('===== pytest-B:')]
assert command.endswith(' -q --tb=line '+' '.join(host['command'][10:]))
assert len(host['command'][10:])==10
for key in ['actual969_exact_before_after','same_existing_memory2_exact_before_after','snapshot_inventory970_exact_after','hash_only_ignored_extra_exact_after','head_origin_status_unchanged']:
    assert host[key] is True
statics_path=here/'actual-statics-v18/receipt.json'
assert sha(statics_path)=='38ae770f4d50d2cb0825bcd5af96f64ee3f0b809fb3330c5accc004025d35804'
statics=json.loads(statics_path.read_text())
assert len(statics['checks'])==3 and all(r['exit']==0 for r in statics['checks'])
assert statics['actual969_same2_and_hash_only_extra_exact_before_after']
assert sha(root/'scripts/linux_ledger.json')=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
unchanged()
out=here/'actual211-root-completed-audit-v18.json'
assert not out.exists()
out.write_text(json.dumps({
 'status':'CLEAR_FOCUSED_ACTUAL211_ONLY','actual211_pass':True,
 'whole_gate_or_full_R11_acceptance':False,'head_origin':freeze['head'],
 'source_freeze_sha256':sha(freeze_path),'host_sha256':sha(host_path),
 'actual969_same2_snapshot970_and_ignored_extra_unchanged':True,
 'actual7_pinned_and_other962_bytes_exact':True,'actual_statics3_all0':True,
 'report':report,'raw_sha256':{p.name:sha(p) for p in run.iterdir() if p.is_file()},
 'normal_command':command,'seconds':inner['steps']['pytest-B']['seconds'],'max_rss_kib':inner['max_rss_kib'],
 'review':'Root final source/fixtures/newtest and cache epochs already reviewed. This audit reads actual normal CLI raw JSON and report, source/metadata/hash inventory, preserving original ledger. No assertions, test filters, resource limits, clock/financial/owner semantics changed. All211pass on final adopted18, separate from prior cache14/17+fullAST/bytecode LF proof.',
 'next':'Checkpoint actual7 with HF/SAME2, sync clean published main, fresh969/970 freeze then one authoritative wholeR11-GUARD-BINDING. Expected24165 each A/B; no whole/component acceptance inferred.'
},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'actual211_pass':True,'seconds':inner['steps']['pytest-B']['seconds']}))
