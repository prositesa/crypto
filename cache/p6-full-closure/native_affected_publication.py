from pathlib import Path
import hashlib, importlib.util, json, re, subprocess, sys, time
root=Path('C:/Users/NSDAA/CRYPTO'); frozen=Path(sys.argv[1]).resolve(strict=True); label=sys.argv[2]
assert frozen.is_relative_to(root/'.cache/p6-full-closure') and re.fullmatch('[A-Za-z0-9-]+',label)
m=json.loads((frozen/'manifest.json').read_text(encoding='utf-8')); source=frozen/'source'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def identity(): return [n for n,p in m['files'].items() if sha(source/n)!=p]+([] if sha(frozen/'frozen.zip')==m['archive_sha256'] else ['ZIP'])
before=identity(); assert not before
out=frozen/label; out.mkdir(); tag='trader-linux-test:c4c2f8cdce5c'
def image_id(): return subprocess.check_output(['docker','image','inspect',tag,'--format','{{.Id}}'],encoding='utf-8').strip()
pin=image_id(); assert pin=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
sys.dont_write_bytecode=True; spec=importlib.util.spec_from_file_location('p6_affected_publication_gate',source/'scripts/linux_gate.py'); assert spec and spec.loader
gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
code='''import runpy,sys,traceback
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
failed=[]
for module,flag,cases in (
 ('tests.unit.deploy.test_brain_startup_coordinator','--root-native-installation',('publish-refresh','custody','mutation','partial-write')),
 ('tests.unit.deploy.test_brain_runtime_policy','--root-native-runtime-policy',('publish','atomic')),
):
 for case in cases:
  sys.argv=[module,flag,case]
  try: runpy.run_module(module,run_name='__main__')
  except BaseException:
   failed.append((module,case))
   traceback.print_exc()
raise SystemExit(1 if failed else 0)
'''
container=gate.ContainerSpec(image=tag,command=gate.inner_command('run',rest=(gate.VENV_PYTHON,'-I','-B','-c',code)),user='0:0',mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH)),labels=((gate.LABEL_KEY,'1'),(gate.LABEL_KEY+'.label',label),(gate.LABEL_KEY+'.step','affected-publication')))
result={k:v for k,v in m.items() if k!='files'}; result.update(label=label,state='RUNNING',before=before,image_before=pin,runner_sha256=sha(Path(__file__)),scope='First native ROOT projection4 controls plus actually affected policy publication/atomic controls only; no provider/P0/ROmount/ARM/wholephase acceptance')
receipt=out/'result.json'; receipt.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'label':label,'state':'RUNNING','head':m['head']}),flush=True)
started=time.perf_counter(); done=gate.run_container(container,out/'raw.log',300); raw=(out/'raw.log').read_text(encoding='utf-8',errors='replace'); reports=[]
for line in raw.splitlines():
 if line.startswith('{'):
  try: r=json.loads(line)
  except ValueError: continue
  if isinstance(r,dict) and r.get('status') in ('ROOT_INSTALLATION_PASS','ROOT_RUNTIME_POLICY_PASS'): reports.append(r)
expected=[('ROOT_INSTALLATION_PASS','publish-refresh',2),('ROOT_INSTALLATION_PASS','custody',1),('ROOT_INSTALLATION_PASS','mutation',4),('ROOT_INSTALLATION_PASS','partial-write',1),('ROOT_RUNTIME_POLICY_PASS','publish',2),('ROOT_RUNTIME_POLICY_PASS','atomic',3)]
after=identity(); final_image=image_id(); native=done.result or {}
qualified=bool(done.exit_code==0 and not done.timed_out and not after and pin==final_image and native.get('machine')=='x86_64' and native.get('python')=='3.14.8' and native.get('steps',{}).get('snapshot',{}).get('files')==m['file_count'] and native.get('steps',{}).get('snapshot',{}).get('skipped')==0 and native.get('steps',{}).get('run',{}).get('exit')==0 and len(reports)==6)
if qualified:
 for r,(status,case,count) in zip(reports,expected,strict=True):
  qualified=bool(qualified and r.get('status')==status and r.get('case')==case and len(r.get('controls',[]))==count and r.get('fixture_removed') is True and r.get('production_release_accepted') is False)
result.update(state='QUALIFIED_SUPPLEMENTAL_PUBLICATION_ONLY' if qualified else 'RED_OR_UNQUALIFIED',exit=done.exit_code,qualified=qualified,phase_ready=False,seconds=time.perf_counter()-started,reports=reports,native=native,after=after,image_after=final_image,log_sha256=sha(out/'raw.log'))
receipt.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({k:result[k] for k in ('label','state','exit','qualified','log_sha256')}),flush=True)
if not qualified: print(raw[-3500:])
raise SystemExit(0 if qualified else 1)
