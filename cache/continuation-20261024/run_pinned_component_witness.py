"""Explicit component witnesses on a frozen archive; never whole-gate acceptance."""
from pathlib import Path
import base64,hashlib,importlib.util,json,re,sys
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent
arch=Path(sys.argv[1]).resolve(strict=True);label=sys.argv[2];payload=Path(sys.argv[3]).resolve(strict=True);user=sys.argv[4]
assert arch.is_relative_to(BASE/'linux-archives') and re.fullmatch(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*',label)
allowed={'1000:1000':BASE/'linux-l6-nonce-10000','0:0':BASE/'p6-image-native-diagnostic'}
assert user in allowed and payload.is_relative_to(allowed[user]) and payload.suffix=='.py'
data=payload.read_bytes();assert 0<len(data)<=16384
source=(arch/'source').resolve(strict=True);mp=arch/'manifest.json';zp=arch/'source.zip';m=json.loads(mp.read_text(encoding='utf-8'));pins=m['files']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def inventory():return {p.relative_to(source).as_posix():sha(p) for p in sorted(source.rglob('*')) if p.is_file() and p.relative_to(source).parts[0]!='.cache'}
def save(p,v):p.write_text(json.dumps(v,indent=2,sort_keys=True)+'\n',encoding='utf-8')
initial=inventory();assert initial==pins and sha(zp)==m['archive_sha256'];msha,zsha,psha=sha(mp),sha(zp),sha(payload)
assert pins['scripts/linux_gate.py'] in {'447923da0a2fc5f306e0e4cd4f0c234fde0e2388acdd77b4f23d36e9e9695f4e','a01f90bc9b835033b50db3c74d33c92b1b4328fad7a0983bac1c122fe34ecc24'}
out=arch/label;out.mkdir(exist_ok=False);(out/'witness-source.py').write_bytes(data);save(out/'source-before.json',initial)
result={'head':m['head'],'pins':len(pins),'archive_sha256':zsha,'manifest_sha256':msha,'payload_sha256':psha,'harness_sha256':sha(Path(__file__)),'user':user,'kind':'PINNED_COMPONENT_WITNESS_NOT_FULL_GATE','autoretry':False,'status':'INFRA'};code=3
try:
 spec=importlib.util.spec_from_file_location('_pinned_component_gate',source/'scripts/linux_gate.py');assert spec and spec.loader;g=importlib.util.module_from_spec(spec);sys.modules[spec.name]=g;spec.loader.exec_module(g);assert g.ROOT.resolve()==source
 tag,key=g.runner_tag('amd64');image_id=g._image_id(tag);assert re.fullmatch(r'sha256:[0-9a-f]{64}',image_id),'Existing locked image required; no pull/build'
 command_text="import base64; exec(compile(base64.b64decode('"+base64.b64encode(data).decode('ascii')+"'),'/scratch/source-bound-witness.py','exec'),{'__name__':'__main__'})"
 command=g.inner_command('run',rest=(g.VENV_PYTHON,'-I','-c',command_text));cs=g.ContainerSpec(image=image_id,command=command,user=user,network=False,mounts=(g.source_mount(source),g.Mount(target=g.SCRATCH)),labels=g._labels(label,'component-witness'))
 selection={'head':m['head'],'payload_source':str(payload),'payload_sha256':psha,'image_id':image_id,'tag':tag,'key':key,'gate_sha256':pins['scripts/linux_gate.py'],'memory':g.MEMORY_LIMIT,'slots':g.SLOT_COUNT,'timeout_s':g.PYTEST_TIMEOUT_S,'network':'none','user':user,'create_args':g.create_args(cs,'SLOT_ASSIGNED_BY_UNCHANGED_GATE'),'command':command,'no_build_pull_accounts_router':True};save(out/'selection.json',selection)
 print(json.dumps({'started':label,'head':m['head'],'pins':len(pins),'payload_sha256':psha,'user':user}),flush=True)
 r=g.run_container(cs,out/'run.log',g.PYTEST_TIMEOUT_S,echo=False);problems=g._infra_problems({'component-witness':r});result.update({'container_exit':r.exit_code,'timed_out':r.timed_out,'inner_result':r.result,'image_id':image_id,'infra_findings':problems});code=3 if problems else (0 if r.exit_code==0 else 1);result['status']='TERMINAL_COMPONENT_EXIT_ZERO_REQUIRES_WITNESS_AUDIT' if code==0 else ('INFRA' if code==3 else 'TERMINAL_COMPONENT_RED')
except Exception as error:
 result['exception_type']=type(error).__name__;code=3
finally:
 try:
  final=inventory();save(out/'source-after.json',final);intact=(final==initial==pins and sha(mp)==msha and sha(zp)==zsha and sha(payload)==psha)
 except Exception:
  intact=False
 result['all_source_archive_manifest_payload_unchanged']=intact
 if not intact:code=3;result['status']='INFRA_SOURCE_OR_PAYLOAD_CHANGED'
 if (out/'run.log').exists():result['log_sha256']=sha(out/'run.log')
 result['exit']=code;save(out/'result.json',result);print(json.dumps(result),flush=True)
 if (out/'run.log').exists():print((out/'run.log').read_text(encoding='utf-8')[-4500:],flush=True)
raise SystemExit(code)