from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,re,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';D=TA/'router-selector-priority-20261117-v1';H='bbeffa526fff2daa0fa624097fb6529c1cdf1573';BASE='0a063a6629feb3bd5148e29b2c4b449602d4a766';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env)
subprocess.run(['git','-c','core.fsmonitor=false','merge-base','--is-ancestor',BASE,H],cwd=R,env=env,check=True)
entries={}
for v in git('ls-tree','-r','-z',H).split(b'\0'):
    if not v:continue
    fields,name=v.split(b'\t',1);mode,kind,oid=fields.decode('ascii').split();name=name.decode('utf-8');assert kind=='blob' and mode in ('100644','100755');entries[name]={'mode':mode,'oid':oid}
assert 'deploy/router/bootstrap.toml' not in entries and not any(row['oid']=='007735c8c2f6a76bc7e5788597dbf8b32228b47f' for row in entries.values())
names=('scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py');changed=set(git('diff','--name-only','--no-renames',BASE,H).decode('utf-8').splitlines());assert changed==set(names)
assert not D.exists();D.mkdir();files={}
for n in names:
    row=entries[n];assert row['oid']!='007735c8c2f6a76bc7e5788597dbf8b32228b47f';b=git('cat-file','blob',row['oid']);assert hashlib.sha1(b'blob '+str(len(b)).encode('ascii')+b'\0'+b).hexdigest()==row['oid'];p=D/'source'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);files[n]={**row,'sha256':sha(b),'bytes':len(b),'frozen_public_copy':str(p)}
b=(D/'source/scripts/linux_gate.py').read_bytes();logins=sorted(set(re.findall(r'(?:root|trader)@172\.31\.0\.[345]',b.decode('utf-8'))))
packet={'at':datetime.now(timezone.utc).isoformat(),'head':H,'base':BASE,'tree':git('rev-parse',H+'^{tree}').decode().strip(),'metadata_count':len(entries),'no_protected_name_or_oid_alias_before_source_IO':True,'scope3':files,'observed_literal_test_logins':logins,'required_scope_disposition':'Original2path claim plus necessary21line test_linux_gate companion qualified now for current3path integrated review; no SI9 source copied. User latest requests immediate selector3 merge, pause7-20, first fullP5 native,6support.','current_checks':'Old authorPGexit0 has historical-input debt; current qualifiedPG/newaffected A+B and integrated source review pending, no merge-readiness claim','phase5':'OPEN'}
(D/'SOURCE_METADATA.json').write_bytes(json.dumps(packet,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
body=('Enable the closed test-container selector for trader-test, trader-test2 and trader-test3 so Phase 5/6 jobs can use the three existing router containers. Keep the original default target and reject the production container.\n\n'
      'The change includes scripts/linux_gate.py and both affected scaffold test files. Source is frozen at bbeffa526fff2daa0fa624097fb6529c1cdf1573 on the independently reauthored public bootstrap prerequisite. Current integrated review and qualified Linux acceptance are pending; previous results remain source-specific. No unfinished auto-merge is queued.\n')
(D/'PR_BODY.md').write_bytes(body.encode('utf-8'))
print(json.dumps({'head':H,'metadata_sha256':sha((D/'SOURCE_METADATA.json').read_bytes()),'body_file':str(D/'PR_BODY.md'),'literal_test_logins':logins}),flush=True)
