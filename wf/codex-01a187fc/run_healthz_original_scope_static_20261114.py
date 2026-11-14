"""Original raw scanner on immutable source4; no product import/test/grant."""
from pathlib import Path
from datetime import UTC,datetime
import hashlib,json,subprocess,os
R=Path('C:/Users/NSDAA/CRYPTO');H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1';S=H/'public-healthz-author-v1/source4-review-snapshot-v1';E=H/'healthz-original-scope-scan-v1';F=E/'input-tree';T=R/'_wf/codex-01a187fc/scan_http_scope_original_linux_20261114.py';IMAGE='sha256:d91606a560efe3c4bcbb520caf2a32bfbf815255ec4d563f9faab4e96cec201d';NAME='p6-healthz-scope-static-20261114-v1';HEAD='c45f75fd13a6b00afd2342fd8751a53c3cadf8a4';sha=lambda b:hashlib.sha256(b).hexdigest()
cp=S/'CHECKPOINT.json';assert sha(cp.read_bytes())=='38fa732c16d7f7ff40a24f1e242bba873e97f06bcfb3fbe1b2d1ea038661c3e2';d=json.loads(cp.read_text(encoding='utf-8'));assert len(d['source_paths'])==4
prior=json.loads((H/'original-http-scope-scan-v1/actual-v1/INPUTS.json').read_text(encoding='utf-8'));assert sha(T.read_bytes())==prior['inner_script_sha256']
def git(*a):return subprocess.run(['git',*a],cwd=R,capture_output=True,check=True).stdout
names=git('ls-tree','-r','--name-only',HEAD).decode('utf-8').splitlines();helpers=[n for n in names if n in ('tests/__init__.py','tests/conftest.py','tests/architecture/__init__.py') or n.startswith('tests/architecture/rules/') and n.endswith('.py')];assert len(helpers)>20 and 'deploy/router/bootstrap.toml' not in helpers
assert not E.exists();F.mkdir(parents=True)
for name in helpers:
 p=F/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(git('show',HEAD+':'+name))
for name,pin in d['source_paths'].items():
 raw=(S/name).read_bytes();assert sha(raw)==pin;p=F/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
allnames=sorted(set(helpers)|set(d['source_paths']));pins={n:sha((F/n).read_bytes()) for n in allnames};assert pins['tests/architecture/rules/scope.py']=='23119c6a25726528ecd37e6d07f1d96af8ad9008930910e5fbb1acd8392b8527'
targets={n:pin for n,pin in d['source_paths'].items() if n.startswith('src/trader_dash/')};assert len(targets)==3
inputs={'source_pins':pins,'target_sha256':targets,'source4_checkpoint_sha256':sha(cp.read_bytes()),'inner_script_sha256':sha(T.read_bytes()),'scope':'ORIGINAL_RAW_SCANNER_3_DASH_TARGETS_PLUS_WIRE_PIN_NO_TEST_PRODUCT_IMPORT_OR_GRANT'};(E/'INPUTS.json').write_text(json.dumps(inputs,indent=2)+'\n',encoding='utf-8',newline='\n')
def call(label,command):
 with (E/(label+'.stdout.log')).open('xb') as out,(E/(label+'.stderr.log')).open('xb') as err:
  p=subprocess.Popen(command,cwd=R,stdout=out,stderr=err);(E/(label+'.PROCESS.json')).write_text(json.dumps({'pid':p.pid,'workflow_pid':os.getpid(),'command':command},indent=2)+'\n',encoding='utf-8',newline='\n');code=p.wait(timeout=120)
 return subprocess.CompletedProcess(command,code,(E/(label+'.stdout.log')).read_bytes(),(E/(label+'.stderr.log')).read_bytes())
image=call('image-identity',['docker','image','inspect','--format','{{.Id}} {{.Architecture}} {{.Os}}',IMAGE]);assert image.returncode==0 and image.stdout.decode().strip()==IMAGE+' amd64 linux'
command=['docker','run','--name',NAME,'--rm','--init','--pull=never','--platform','linux/amd64','--network','none','--user','1000:1000','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','512m','--cpus','1','--workdir','/tmp','--tmpfs','/tmp:rw,nosuid,nodev,size=64m','--mount','type=bind,source='+str(F)+',target=/src,readonly','--mount','type=bind,source='+str(E)+',target=/input,readonly','--mount','type=bind,source='+str(T)+',target=/task.py,readonly',IMAGE,'/opt/venv/bin/python','-I','-B','-X','utf8','-X','pycache_prefix=/tmp/scan-pycache','/task.py']
run=call('actual-original-scope-scan',command);after={n:sha((F/n).read_bytes()) for n in pins};result={'utc':datetime.now(UTC).isoformat(),'exit':run.returncode,'source_inputs_before':pins,'source_inputs_after':after,'source_before_after_exact':pins==after,'inner_script_before_after_exact':sha(T.read_bytes())==inputs['inner_script_sha256'],'source4_checkpoint_sha256':sha(cp.read_bytes()),'image':IMAGE,'stdout_sha256':sha(run.stdout),'stderr_sha256':sha(run.stderr),'scope':'ACTUAL_ORIGINAL_RAW_SCANNER_ONLY_NO_TEST_GRANT_OR_PRODUCT_IMPORT'}
if run.returncode==0:
 actual=json.loads(run.stdout);assert actual['source_pins_before']==actual['source_pins_after']==pins and actual['targets']==targets and actual['uid']==1000 and actual['machine']=='x86_64' and actual['python']=='3.14.8';result['actual_findings']=actual['findings'];result['actual_finding_count']=actual['finding_count'];(E/'FINDINGS.json').write_bytes(run.stdout)
else:result['failure']='Original raw scanner failed; no inferred findings; raw stderr retained'
(E/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps({k:result.get(k) for k in ['exit','actual_finding_count','actual_findings','source_before_after_exact']}));print('RESULT_SHA256',sha((E/'RESULT.json').read_bytes()));assert pins==after and result['inner_script_before_after_exact'];raise SystemExit(run.returncode)
