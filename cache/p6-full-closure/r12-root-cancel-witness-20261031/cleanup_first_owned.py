from pathlib import Path
import json
import re
import subprocess

HERE=Path(__file__).resolve().parent/'files/bound-pure/P6-IR26-ROOT-FIRST';container=json.loads((HERE/'owned-container.json').read_text(encoding='utf-8'));volume=json.loads((HERE/'owned-volume.json').read_text(encoding='utf-8'))
cid=container['owned_id'];name=volume['name'];assert re.fullmatch('[0-9a-f]{64}',cid) and cid=='7e3291ff1bf435d36dc02d8b9737fa8b574d036516ca3a42f9c8ec67ff5b677c';assert name=='trader-p6-ir26-21b274d8246dd78becc771cd'
def docker(*args):return subprocess.run(['docker',*args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',check=True).stdout.strip()
fmt='{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},"state":{{json .State}},"owner":{{json (index .Config.Labels "trader.root-audit.owner")}},"label":{{json (index .Config.Labels "trader.linux-gate.label")}},"step":{{json (index .Config.Labels "trader.linux-gate.step")}},"network":{{json .HostConfig.NetworkMode}},"privileged":{{json .HostConfig.Privileged}},"mounts":{{json .Mounts}}}'
observed=json.loads(docker('inspect','--format',fmt,cid))
assert observed['id']==cid and observed['owner']==observed['label']==container['owner']=='P6-IR26-ROOT-FIRST'
assert observed['name']=='/'+container['slot'] and observed['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
assert observed['step']=='native-root-status-cancel-retention' and observed['network']=='none' and observed['privileged'] is False
assert observed['state']['Status']=='exited' and observed['state']['Running'] is False and observed['state']['ExitCode']==1 and observed['state']['OOMKilled'] is False
mounts={x['Destination']:x for x in observed['mounts']};assert len(observed['mounts'])==len(mounts)==4 and set(mounts)=={'/src','/scratch','/run/trader-brain-context','/root-clock-frozen-manifest.json'}
for path in ['/scratch','/run/trader-brain-context']:assert mounts[path]['Type']=='volume' and mounts[path]['Name']==name
assert mounts['/scratch']['RW'] is True and mounts['/run/trader-brain-context']['RW'] is False and mounts['/src']['RW'] is False and mounts['/root-clock-frozen-manifest.json']['RW'] is False
vfmt='{"name":{{json .Name}},"driver":{{json .Driver}},"scope":{{json .Scope}},"labels":{{json .Labels}},"mountpoint":{{json .Mountpoint}},"options":{{json .Options}}}'
v=json.loads(docker('volume','inspect','--format',vfmt,name));assert v['name']==name and v['labels']==volume['labels'] and v['driver']=='local' and v['scope']=='local' and v['options'] in (None,{})
before=dict(container=observed,volume=v,original_failure_receipts_unchanged=True)
(HERE/'external-cleanup-before.json').write_text(json.dumps(before,indent=2)+'\n',encoding='utf-8')
assert docker('rm',cid)==cid
assert not docker('ps','-a','--no-trunc','--filter','id='+cid,'--format','{{.ID}}')
assert not docker('ps','-a','--no-trunc','--filter','volume='+name,'--format','{{.ID}}')
assert json.loads(docker('volume','inspect','--format',vfmt,name))==v
assert docker('volume','rm',name)==name
assert not docker('volume','ls','--filter','name=^'+name+'$','--format','{{.Name}}')
result=dict(format='p6.IR26-owned-cleanup-external-bridge.v1',container_id=cid,volume_name=name,verified_stopped_own_failed_container=True,container_removed=True,volume_removed=True,both_absence_proved=True,foreign_touches=0,original_qualified=False,actual_native_result='IR26 case AssertionError, NOT PASS; inner children/FD/stage/context-volume cleanup reported true, original outer cleanup false retained.',phase_closed=False)
(HERE/'external-cleanup-result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result),flush=True)
