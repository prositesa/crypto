from pathlib import Path
import hashlib, importlib.util, json, re, subprocess, sys, time
root=Path('C:/Users/NSDAA/CRYPTO'); frozen=Path(sys.argv[1]).resolve(strict=True); label,phase=sys.argv[2:4]
assert frozen.is_relative_to(root/'.cache/p6-full-closure') and re.fullmatch('[A-Za-z0-9-]+',label) and phase in ('baseline','repair')
m=json.loads((frozen/'manifest.json').read_text(encoding='utf-8')); source=frozen/'source'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def identity(): return [n for n,p in m['files'].items() if sha(source/n)!=p]+([] if sha(frozen/'frozen.zip')==m['archive_sha256'] else ['ZIP'])
before=identity(); assert not before
out=frozen/label; out.mkdir(); image='trader-linux-test:c4c2f8cdce5c'
def image_id(): return subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],encoding='utf-8').strip()
pin=image_id(); assert pin=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location('p6_publication_crash_gate',source/'scripts/linux_gate.py'); assert spec and spec.loader
gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
code='''import runpy,sys,traceback
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
failed=[]
for module,flag in (
    ('tests.unit.deploy.test_brain_startup_coordinator','--root-native-installation-crash'),
    ('tests.unit.deploy.test_brain_runtime_policy','--root-native-runtime-policy-crash'),
):
    for case in ('recover','unknown-alias','corrupt'):
        sys.argv=[module,flag,case]
        try:
            runpy.run_module(module,run_name='__main__')
        except BaseException:
            failed.append((module,case))
            traceback.print_exc()
raise SystemExit(1 if failed else 0)
'''
command=(gate.VENV_PYTHON,'-I','-B','-c',code)
container=gate.ContainerSpec(image=image,command=gate.inner_command('run',rest=command),user='0:0',mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH)),labels=((gate.LABEL_KEY,'1'),(gate.LABEL_KEY+'.label',label),(gate.LABEL_KEY+'.step','root-publication-crash')))
result={k:v for k,v in m.items() if k!='files'}; result.update(label=label,phase=phase,state='RUNNING',before=before,image_before=pin,runner_sha256=sha(Path(__file__)),scope='Native x86 Linux Root killed publisher/restart over own synthetic fixtures only; no provider/P0/ROmount/ARM/release/wholephase acceptance')
receipt=out/'result.json'; receipt.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'label':label,'phase':phase,'state':'RUNNING','head':m['head']}),flush=True)
started=time.perf_counter(); done=gate.run_container(container,out/'raw.log',300); raw=(out/'raw.log').read_text(encoding='utf-8',errors='replace')
reports=[]
for line in raw.splitlines():
 if line.startswith('{'):
  try: value=json.loads(line)
  except ValueError: continue
  if isinstance(value,dict) and value.get('status','').startswith(('ROOT_INSTALLATION_CRASH_','ROOT_RUNTIME_POLICY_CRASH_')): reports.append(value)
native=done.result or {}; after=identity(); after_image=image_id()
provenance=(not done.timed_out and not after and pin==after_image and native.get('machine')=='x86_64' and native.get('python')=='3.14.8' and native.get('steps',{}).get('snapshot',{}).get('files')==m['file_count'] and native.get('steps',{}).get('snapshot',{}).get('skipped')==0)
expected=[]
for prefix in ('ROOT_INSTALLATION_CRASH_','ROOT_RUNTIME_POLICY_CRASH_'):
 for case in ('recover','unknown-alias','corrupt'): expected.append((prefix+('FAILED' if phase=='baseline' and case=='recover' else 'PASS'),case))
checks=bool(len(reports)==6 and [(r.get('status'),r.get('case')) for r in reports]==expected)
for r in reports:
 ev=r.get('evidence',{}); checks=bool(checks and r.get('fixture_removed') is True and len(r.get('controls',[]))==1 and all(r.get(k) is False for k in ('provider_executed','production_release_accepted','readonly_shared_mount_proven','P0_proven')) and ev.get('kill_wait_status')==9 and ev.get('killed_pid')!=ev.get('restart_pid'))
 if phase=='baseline': checks=bool(checks and ev.get('fault_event')=='L' and ev.get('after_kill_target',{}).get('nlink')==2 and ev.get('linked_temporary',{}).get('nlink')==2 and ev.get('restart_result',{}).get('outcome')=='HELD')
 else: checks=bool(checks and ev.get('fault_event')=='S' and ev.get('after_kill_target',{}).get('nlink')==1 and ev.get('restart_result',{}).get('outcome')==('COMPLETE' if r.get('case')=='recover' else 'HELD'))
expected_exit=1 if phase=='baseline' else 0
causal=bool(provenance and checks and done.exit_code==expected_exit and native.get('steps',{}).get('run',{}).get('exit')==expected_exit)
result.update(state=('RED_WITH_QUALIFIED_CAUSAL_PROOF' if phase=='baseline' else 'QUALIFIED_SUPPLEMENTAL_CRASH_REPAIR_ONLY') if causal else 'RED_OR_UNQUALIFIED',exit=done.exit_code,seconds=time.perf_counter()-started,causal_proof_qualified=causal,qualified=bool(causal and phase=='repair'),authoritative_gate='RED' if phase=='baseline' or not causal else 'SUPPLEMENTAL_ONLY',phase_ready=False,reports=reports,native=native,after=after,image_after=after_image,log_sha256=sha(out/'raw.log'))
receipt.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({k:result[k] for k in ('label','phase','state','exit','causal_proof_qualified','qualified','log_sha256')}),flush=True)
if not causal: print(raw[-3000:])
raise SystemExit(0 if causal else 1)
