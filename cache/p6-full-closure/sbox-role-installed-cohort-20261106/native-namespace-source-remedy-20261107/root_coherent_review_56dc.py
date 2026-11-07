import ast
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
OLD='859dd2cfff3fb5925b99cfb1a58686af33fd8a19'
HEAD='56dc0bb0edeed822e3e54732cf77e7acbd966e71'
def raw(ref,path):return subprocess.check_output(['git','show',ref+':'+path],cwd=ROOT)
def tree(ref,path):return ast.parse(raw(ref,path).decode('utf-8'))
def dump(n):return ast.dump(n,include_attributes=False)
gate_before=tree(OLD,'scripts/linux_gate.py'); gate_after=tree(HEAD,'scripts/linux_gate.py')
role=next(n for n in gate_after.body if isinstance(n,ast.FunctionDef) and n.name=='router_role_inner_main')
loads=[n for n in ast.walk(role) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='load_job']
assert len(loads)==1
arg=loads[0].args[0];assert isinstance(arg,ast.BinOp) and isinstance(arg.op,ast.Div) and isinstance(arg.right,ast.Name) and arg.right.id=='ROUTER_JOB'
loads[0].args[0]=arg.left
assert dump(gate_after)==dump(gate_before)
rt_before=tree(OLD,'tests/unit/scaffold/test_linux_gate_router.py'); rt_after=tree(HEAD,'tests/unit/scaffold/test_linux_gate_router.py')
assert len(rt_after.body)==len(rt_before.body)+1
assert isinstance(rt_after.body[-1],ast.FunctionDef) and rt_after.body[-1].name=='test_installed_role_data_job_leaf_reaches_real_closed_job_refusal'
rt_after.body.pop();assert dump(rt_after)==dump(rt_before)
kb=tree(OLD,'deploy/router/supervisor.py');ka=tree(HEAD,'deploy/router/supervisor.py')
def raises(module,message):
    return [n for n in ast.walk(module) if isinstance(n,ast.If) and n.body and isinstance(n.body[0],ast.Raise)
      and isinstance(n.body[0].exc,ast.Call) and n.body[0].exc.args and isinstance(n.body[0].exc.args[0],ast.Constant)
      and n.body[0].exc.args[0].value==message]
for message in ('IMAGE role boot file refused','IMAGE role boot file changed'):
    old=raises(kb,message);new=raises(ka,message);assert len(old)==len(new)==1
    new[0].test=copy.deepcopy(old[0].test)
assert dump(ka)==dump(kb)
kernel=raw(HEAD,'deploy/router/supervisor.py'); digest=hashlib.sha256(kernel).hexdigest()
image=raw(HEAD,'deploy/router/supervisor_image.py');oldimage=raw(OLD,'deploy/router/supervisor_image.py')
assert image.replace(digest.encode(),b'7fcd9178e68b048ed5ab704f7b6c52a823101e4c5d04990377b8b4a25efc3407')==oldimage
archive=subprocess.check_output(['git','archive','--format=zip',HEAD],cwd=ROOT)
with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
    files={item.filename:zipped.read(item) for item in zipped.infolist() if not item.is_dir()}
assert len(files)==2410
inventory={'head':HEAD,'files':{name:hashlib.sha256(data).hexdigest() for name,data in files.items()},'archive_sha256':hashlib.sha256(archive).hexdigest()}
packet=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/packet-arm-namespace-current-v1/ARTIFACT_PACKET.json'
packet_raw=packet.read_bytes();body=json.loads(packet_raw)
assert set(body)=={'format','source_head','source_zip_sha256','source_inventory_sha256','source_files','inputs','target','files'}
assert body['source_head']==HEAD and body['source_files']==len(files)
assert body['source_zip_sha256']==inventory['archive_sha256']
assert body['source_inventory_sha256']==hashlib.sha256(json.dumps(inventory,indent=2).encode('utf-8')).hexdigest()
assert body['target']=={'python':'cp314','platform':'manylinux_2_41_aarch64'}
assert len(body['inputs'])==164 and all(hashlib.sha256(files[name]).hexdigest()==value for name,value in body['inputs'].items())
assert len(body['files'])==7
for name,row in body['files'].items():
    data=(packet.parent/name).read_bytes();assert len(data)==row['size'] and hashlib.sha256(data).hexdigest()==row['sha256']
assert packet.read_bytes()==packet_raw
equivalent=['tests/unit/scaffold/test_root_namespace_view.py','tests/conftest.py','conftest.py','pyproject.toml','requirements.lock','requirements-dev.lock']
equivalence={}
for path in equivalent:
    old=subprocess.run(['git','show',OLD+':'+path],cwd=ROOT,capture_output=True)
    new=subprocess.run(['git','show',HEAD+':'+path],cwd=ROOT,capture_output=True)
    assert old.returncode==new.returncode
    if old.returncode==0:
        assert old.stdout==new.stdout,path;equivalence[path]=hashlib.sha256(new.stdout).hexdigest()
    else:equivalence[path]='absent on both exact commits'
for path in ('deps','src/trader_domain','src/trader_safebox'):
    a=subprocess.check_output(['git','rev-parse',OLD+':'+path],cwd=ROOT)
    b=subprocess.check_output(['git','rev-parse',HEAD+':'+path],cwd=ROOT);assert a==b,path
    equivalence[path]=b.decode().strip()
result={'status':'COHERENT_INSTALLED_COMPONENT_SOURCE_REVIEW_CLOSED_ZERO_FINDINGS',
 'reviewer':'Root01a187fc nonauthor / win-naji','head':HEAD,
 'source_pins':{p:hashlib.sha256(raw(HEAD,p)).hexdigest() for p in ['scripts/linux_gate.py','deploy/router/supervisor.py','deploy/router/supervisor_image.py','tests/unit/scaffold/test_linux_gate_router.py','tests/unit/deploy/test_image_role_kernel_view.py']},
 'proof':'Entire Gate AST exact859 after only restoring fixed authenticated job leaf; entire old router tests exact plus one causal real-loader control. Entire kernel AST exact after restoring only two public boot predicates; actual Root process/PID/birth/namespace/pidfd/cleanup code unchanged. IMAGE bytes exact except actual coupled kernel SHA.',
 'manual_review':'Actual public kernel ownership is observed and stable, never Root authority. Native procfs/anchored nofollow/type/read-only/single-link/named-held checks remain. Job leaf uses original authenticated constant and original closed job validator before privileges. DATA30 and real-loader1 are meaningful bounded controls, not native Root approval.',
 'native35_reuse':'Original859 ARM35 remains its actual original raw receipt, including outer false. Its namespace/command code, whole old tests and actual package/config/lock inputs are unchanged by this coherent remedy. Reuse actual35 as bounded platform evidence; no repeat and no relabelled current-head receipt. New actual installed case must authenticate current56dc kernel/source/payload and native lifetime independently.',
 'ordinary35_input_equivalence':equivalence,
 'packet_sha256':hashlib.sha256(packet_raw).hexdigest(), 'source_zip_sha256':inventory['archive_sha256'],
 'source_inventory_sha256':body['source_inventory_sha256'],'actual_source_files':len(files),'actual_inputs':164,'actual_artifacts':7,
 'new_installed_run_released':False,'old_namespaces_retired':False,'whole_PR_or_phase_accepted':False,
 'next':'Pin and review one new fixed caller against actual current source/payload and held old native35 relation before one installed component run. Preserve all earlier failures and unknown retirements.'}

census=Q/'child-census-remedy-v1/ROOT_CENSUS_SOURCE_REVIEW.json'
assert hashlib.sha256(census.read_bytes()).hexdigest()=='5847998c9b1c48405207c53150f5df58283659a2a5bc2d65a8396e50cdeda40a'
assert hashlib.sha256(raw(HEAD,'scripts/linux_si9_root_control.py')).hexdigest()=='9911ab69801d453fd330f0674c2a3a802251a1cf603689b7f0d30b2ce683043a'
assert subprocess.check_output(['git','diff','--name-only','0ee9d5b22',HEAD],cwd=ROOT).decode().splitlines()==['docs/HANDOFF.md']
assert subprocess.check_output(['git','diff','--name-only','252423760',HEAD],cwd=ROOT).decode().splitlines()==['docs/HANDOFF.md','scripts/linux_si9_root_control.py','tests/unit/scaffold/test_linux_si9_root_control.py']
arm=json.loads((Q/'child-census-remedy-v1/native-arm-current-17e86-v1/RESULT.json').read_text(encoding='utf-8'))
assert arm['exit']==0 and arm['findings']==[] and arm['source_before']==arm['source_after'] and arm['projection_before']==arm['projection_after']
assert arm['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':9} and arm['summary']['router']['removed'] is True
result['census_review_sha256']=hashlib.sha256(census.read_bytes()).hexdigest()
result['census_native_evidence']='Actual strict9 each on x86 original0ee and ARM17e86, raw46c0bd75/ab0e2932; current56 differs from source0ee only in HANDOFF. Native selection changed only in this reviewed census; original waitpid-before-signal/finalECHILD/subreaper/timer/pidfd/ownedretirement remain exact. No Root/Role acceptance from ordinary evidence.'
result['source_pins']['scripts/linux_si9_root_control.py']=hashlib.sha256(raw(HEAD,'scripts/linux_si9_root_control.py')).hexdigest()
result['source_pins']['tests/unit/scaffold/test_linux_si9_root_control.py']=hashlib.sha256(raw(HEAD,'tests/unit/scaffold/test_linux_si9_root_control.py')).hexdigest()
result['historical_25242_relation']='17c87b9b retained only as the old252 relation, never relabelled current56. This receipt independently rederives actual current Git ZIP/ordered inventory/164inputs/seven payloads and relates new census through dedicated review plus native9each.'
out=Q/'ROOT_COHERENT_SOURCE_REVIEW_56DC.json';assert not out.exists();out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':result['status'],'head':HEAD,'packet_sha256':result['packet_sha256'],'review_sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
