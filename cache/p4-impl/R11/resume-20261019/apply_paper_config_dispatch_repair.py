from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3];sha=lambda b:hashlib.sha256(b).hexdigest()
p=argparse.ArgumentParser();p.add_argument('adoption');p.add_argument('sha');a=p.parse_args();adpath=HERE/a.adoption;raw=adpath.read_bytes();assert sha(raw)==a.sha;ad=json.loads(raw)
def git(*x):return subprocess.check_output(['git','-c','core.fsmonitor=false',*x],cwd=ROOT).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==ad['claimHead'];assert not git('status','--porcelain')
fr=json.loads((HERE/'paper-config-full-gate-freeze.json').read_bytes());assert len(fr['files'])==945
changed=[]
for n,r in fr['files'].items():
 if sha((ROOT/n).read_bytes())!=r['sha256']:changed.append(n)
assert changed==['docs/HANDOFF.md'],changed
for r in ad['pins']:
 p=(ROOT if r['base']=='repository' else HERE)/r['path'];b=p.read_bytes();assert sha(b)==r['sha256'] and len(b)==r['bytes'],r['path']
backup=HERE/('paper-config-dispatch-root-preimages-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));backup.mkdir()
for r in ad['apply']:
 dest=ROOT/r['target'];old=dest.read_bytes();new=(HERE/r['candidate']).read_bytes();assert sha(old)==r['before'] and sha(new)==r['after'];(backup/r['backup']).write_bytes(old)
 assert dest.read_bytes()==old;dest.write_bytes(new)
actual={}
for n in fr['files']:
 b=(ROOT/n).read_bytes();actual[n]={'bytes':len(b),'sha256':sha(b)}
expectedchanges={'docs/HANDOFF.md',*(r['target'] for r in ad['apply'])};assert {n for n,r in fr['files'].items() if actual[n]!=r}==expectedchanges
freeze={'schema':'same-r11-paper-config-dispatch-actual-freeze-v1','at':datetime.now(timezone.utc).isoformat(),'head':git('rev-parse','HEAD'),'originMain':git('rev-parse','origin/main'),'count':945,'adoption_sha256':a.sha,'knownRedSha256':'91cdbce1d3ec3aec93ddf8e2f4dad34dddaecf266f5f228c6f9667d68f067bdb','files':actual}
for name,obj in [('paper-config-dispatch-actual-freeze.json',freeze),('paper-config-dispatch-canonical945.json',{n:r['sha256'] for n,r in actual.items()})]:
 with (HERE/name).open('x',encoding='utf8') as s:json.dump(obj,s,indent=2);s.write('\n')
print(json.dumps({'applied':ad['apply'],'frozen':945,'featureAccepted':False}))
