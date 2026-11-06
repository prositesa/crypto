from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
q=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/namespace-preflight-v1/v3'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(q/'SOURCE_READY.json')=='009ad4475d0715f5d100fd65fc652dc177655c6133feb211077d1f1cd9d07354'
assert sha(q/'probe_native.py')=='bf9245a6b0718e11a142357cddf73ea646cb9505549796dfffdb69b6357792fd'
assert sha(q/'run_probe_once.py')=='c9a995fa35c0ed390968f3e7854a4813a2083bb7868959f8ca1e498bbaf451cd'
review={'status':'ROOT_INDEPENDENT_METADATA_V3_DELTA_REVIEW_CLOSED0','reviewer':'Root independent of UID author','ready_sha256':sha(q/'SOURCE_READY.json'),'probe_sha256':sha(q/'probe_native.py'),'caller_sha256':sha(q/'run_probe_once.py'),'basis':'Full V2-to-V3 native and caller diff inspected. Earlier full source/transport and diagnostic reviews reused.','disposition':['Only four fixed kernel proc directories and boot_id/config.gz use new helpers. Each still requires native procfs magic, actual held/path identity, stable actual ownership/mode and non-group/world-writable access. Actual UID/GID is recorded without fallback/coercion.', 'Own PID/ns/stat/timens_offsets and namespace symlink ownership stay under the exact original Root0 checks. Every ordinary /, scratch/run and five physical artifact Root0/single-link/mode/size/hash guard is unchanged.', 'No new path/read/process/network/write/effect. Kernel row set is closed and typed; failure parser, timers, source capture, exclusive attempt and original adbd .3 transport unchanged.', 'Actual public proc ownership facts justify this observational classification only. They do not approve Root authority, time capability, UID-map cause or original retirement.'],'findings_remaining':[],'phase_accepted':False}
f=q/'INDEPENDENT_KERNEL_METADATA_REVIEW_ROOT.json';assert not f.exists();f.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
release={'status':'ROOT_RELEASED_ONE_FIXED_V3_METADATA_OBSERVATION','review_sha256':sha(f),'probe_sha256':sha(q/'probe_native.py'),'caller_sha256':sha(q/'run_probe_once.py'),'allowed_attempts':1,'scope':'Original fixed public/kernel metadata and held original staging census through adbd RouterLink/check_target/native -I-B-S/120s. No candidate run, cleanup, adoption, signal, product or RouterOS action.','phase_accepted':False}
f=q/'ROOT_ONE_V3_OBSERVATION_RELEASE.json';assert not f.exists();f.write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
done=subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(q/'run_probe_once.py')],cwd=R,capture_output=True)
log=q/'ROOT_ONE_EXECUTION_HOST.log';assert not log.exists();log.write_bytes(done.stdout+done.stderr)
result=q/'attempt-0001/RESULT.json'
body=json.loads(result.read_text(encoding='utf-8'))
if done.returncode==0:
 assert body['native_exit']==0 and body['qualified'] is False and body['phase_accepted'] is False
 obs=body['observation']
 compact={'native_exit':body['native_exit'],'raw_sha256':body['raw_sha256'],'namespaces':obs['namespaces'],'timens_offsets':obs['timens_offsets'],'config':obs['config'],'census_names':sorted(obs['census']),'phase_accepted':False}
 text=('The corrected V3 observer returned a strict metadata receipt (raw '+body['raw_sha256'][:16]+'). '
       'Native time observations: '+json.dumps({k:obs['namespaces'][k] for k in ('time','time_for_children')},separators=(',',':'))+'. '
       'Kernel configuration: '+json.dumps(obs['config'],separators=(',',':'))+'. '
       'The five original staging/upload files match their held identities and exact hashes. This is observation only; time capability and original process/namespace retirement are not approved. ')
else:
 fail=body.get('native_failure',{})
 compact={'native_exit':body.get('native_exit'),'raw_sha256':body.get('raw_sha256'),'failure':fail,'phase_accepted':False}
 text=('The corrected V3 observer remains unqualified: native exit '+str(body.get('native_exit'))+', stage '+str(fail.get('stage','UNKNOWN'))+', class '+str(fail.get('exception_class','UNKNOWN'))+'. Raw '+str(body.get('raw_sha256'))[:16]+'. No feature or census fact is inferred from this failure. ')
f=q/'ROOT_V3_TERMINAL_DISPOSITION.json';assert not f.exists();f.write_text(json.dumps({'host_exit':done.returncode,'result_sha256':sha(result),**compact,'process_retirement':'UNCONFIRMED','namespace_retirement':'UNCONFIRMED'},indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
text+=('The V3 source review is closed with no findings. Real process Root0, own PID/birth/ns checks and all physical staging/upload custody guards are retained. Evidence is namespace-preflight-v1/v3/ROOT_V3_TERMINAL_DISPOSITION.json. '
       'Earlier installed/V1/V2 failures stay intact. Next: choose the supported native namespace observation and a separate bounded historical artifact disposition without owner fabrication or guard waiver. Full role, IMAGE, startup, gates, merge and release acceptance remain open.')
m.update(R,head,'docs: record corrected kernel metadata observation and its limits',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / UID observer author / win-naji; PR140 DRAFT):** '+text),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / UID observer author / win-naji; PR140 DRAFT | V3 terminal disposition is saved. Metadata is not role or retirement acceptance; existing physical and process guards stay required. |'),
],'- ROOT قياس النواة المصحح انتهى وحُفظت نتيجته وحدودها. النتيجة تخص بيانات الفحص فقط؛ لا قبول لدور الخزنة أو لتقاعد العملية القديمة. مسار استعادة الطلب والفحوص الأخرى مستمران.',cleanup_root_summaries=True)
print(json.dumps(compact,ensure_ascii=False))
