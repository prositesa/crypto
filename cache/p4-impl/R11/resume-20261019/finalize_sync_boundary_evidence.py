from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,subprocess,xml.etree.ElementTree as ET
root=Path(__file__).resolve().parents[4];here=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
freeze_raw=(here/'gate-hygiene-runtime-freeze.json').read_bytes();freeze=json.loads(freeze_raw)
gate_dir=root/'.cache/linux-gate/SYNC-OPENAI-BOUNDARY/run-0002'
gate_raw=(gate_dir/'summary.json').read_bytes();gate=json.loads(gate_raw)
assert gate['verdict']=='GREEN' and not gate['findings'],gate.get('findings')
assert freeze['claim']=='d3f4a21f81f26a0b2a5471c7737dda9fba5f8a4e'
assert len(freeze['files'])==941
changed=[];after={}
for name,before in freeze['files'].items():
 p=root/name;assert p.is_file() and not p.is_symlink() and not p.is_junction(),name
 raw=p.read_bytes();meta={'bytes':len(raw),'sha256':sha(raw)};after[name]=meta
 if meta!=before:changed.append(name)
assert not changed,changed
owned=freeze['owned'];assert len(owned)==5
git=lambda *args:subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,capture_output=True,check=True,timeout=30).stdout.decode().strip()
assert git('rev-parse','HEAD')==freeze['claim']
assert set(git('diff','--name-only').splitlines())==set(owned)
xml_raw=(here/'gate-hygiene-windows.xml').read_bytes();xml=ET.fromstring(xml_raw)
cases=xml.findall('.//testcase');outcomes=[c for c in cases if c.find('failure') is not None or c.find('error') is not None or c.find('skipped') is not None]
assert len(cases)==139 and not outcomes
assert all(c.get('classname') and c.get('name') for c in cases)
assert len({(c.get('classname'),c.get('name')) for c in cases})==139
raws={}
for p in [gate_dir/'summary.json',gate_dir/'observed-ledger.json',gate_dir/'tools.log',gate_dir/'pytest-A.log',gate_dir/'pytest-B.log',here/'gate-hygiene-windows.log',here/'gate-hygiene-windows.xml']:
 raw=p.read_bytes();raws[p.relative_to(root).as_posix()]={'bytes':len(raw),'sha256':sha(raw)}
receipt={'schema':'sync-boundary-final-runtime-review-v1','at':datetime.now(timezone.utc).isoformat(),'claim':freeze['claim'],'helper_sha256':sha(Path(__file__).read_bytes()),'freeze_sha256':sha(freeze_raw),'all941TrackedExactBeforeAfter':not changed,'changed':changed,'owned':{p:after[p] for p in owned},'actualGate':{'label':gate['label'],'verdict':gate['verdict'],'counts':gate['counts'],'findings':gate['findings'],'ledger_sha256':gate['ledger_sha256']},'windowsAffected':{'passed':139,'failed':0,'skipped':0,'distinctNamedCases':139},'rawReports':raws,'scope':'Current claimed five-path minimal repairs plus existing sync-boundary source; full authoritative gate acceptance is ledger-exact, not full R11 acceptance. Original Windows/INFRA/static RED reports remain preserved. Readback precedes late HANDOFF/shared-memory bookkeeping.'}
with (here/'sync-boundary-final-runtime-review.json').open('x',encoding='utf8',newline='\n') as f:json.dump(receipt,f,indent=2);f.write('\n')
print(json.dumps({'all941Exact':True,'verdict':gate['verdict'],'counts':gate['counts'],'receipt':str(here/'sync-boundary-final-runtime-review.json')}))
