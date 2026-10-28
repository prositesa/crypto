"""Exact SI5 source: official tools and focused legs; no whole-SI5 acceptance."""
from pathlib import Path, PurePosixPath
import ast, dataclasses, hashlib, importlib.util, json, stat, sys, traceback, zipfile
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ARC=HERE.parent.parent/'linux-archives/P6-SI5-PEER-FRAME-SOURCE-20261028'
SOURCE=ARC/'source'
HEAD='84374ed4e5b3032f33b45d5cec805518dfbf5798'
ZIP='8042d85d6237413d9a44868cbe6ef2866380d7190eed1a30c3bb4de0236b3fe4'
MANIFEST='08b670e7f6bb365fdd25b00c7e0dcca470fb13a2dde30dea14cd5504759bd596'
IMAGE='sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
TAG='trader-linux-test-arm64:844f8d0b8a3b'
SELECTION=['tests/safebox/gate','tests/safebox/frozen/test_boundary.py']
sha=lambda b:hashlib.sha256(b).hexdigest()
control_sha=sha(Path(__file__).read_bytes())
def json_default(value):
 if isinstance(value,Path):return str(value)
 raise TypeError('unexpected raw metadata type')
def write(path,value):path.write_text(json.dumps(value,indent=2,default=json_default)+'\n',encoding='utf-8')
def require(value,message):
 if not value:raise ValueError(message)
def identity():
 require(sha(Path(__file__).read_bytes())==control_sha,'adapter bytes drift')
 require(sha((ARC/'manifest.json').read_bytes())==MANIFEST,'manifest drift')
 m=json.loads((ARC/'manifest.json').read_text(encoding='utf-8'))
 require(m['head']==HEAD and len(m['files'])==1522 and m['archive_sha256']==ZIP,'source header drift')
 require(stat.S_ISDIR(SOURCE.lstat().st_mode)and not SOURCE.is_symlink(),'source root type')
 files={};dirs={'.'}
 for path in SOURCE.rglob('*'):
  require(not path.is_symlink(),'source symlink')
  mode=path.lstat().st_mode;name=path.relative_to(SOURCE).as_posix()
  if stat.S_ISREG(mode):files[name]=sha(path.read_bytes())
  else:require(stat.S_ISDIR(mode),'nonregular source');dirs.add(name)
 require(files==m['files'],'full source inventory differs')
 data=(ARC/'source.zip').read_bytes();require(sha(data)==ZIP,'ZIP drift')
 with zipfile.ZipFile(ARC/'source.zip')as z:
  require({i.filename:sha(z.read(i))for i in z.infolist()if not i.is_dir()}==files,'ZIP members differ')
 return m
m=identity()
for name in ['scripts/linux_gate.py','src/trader_domain/clock.py']:
 require(sha((SOURCE/name).read_bytes())==m['files'][name],'consumed gate input drift')
module_name='si5_frozen_official_gate';spec=importlib.util.spec_from_file_location(module_name,SOURCE/'scripts/linux_gate.py')
g=importlib.util.module_from_spec(spec);sys.modules[module_name]=g;spec.loader.exec_module(g)
require(g._image_exists(TAG)and g._image_id(TAG)==IMAGE,'existing qualified image missing or changed')
new_functions=set()
for file in (SOURCE/'tests/safebox/gate').glob('test_*.py'):
 tree=ast.parse(file.read_text(encoding='utf-8'))
 for node in ast.walk(tree):
  if isinstance(node,ast.FunctionDef)and node.name.startswith('test_'):new_functions.add(('tests.safebox.gate.'+file.stem,node.name))
  if isinstance(node,ast.Call)and isinstance(node.func,ast.Attribute)and node.func.attr=='parametrize':
   names=ast.literal_eval(node.args[0]);require('request'not in[x.strip()for x in names.split(',')],'reserved pytest parameter')
require(len(new_functions)==24,'new selector inventory differs')
for name in SELECTION:require((SOURCE/name).exists(),'unknown selected source path')
AB_SHA='PENDING_AB_RESULT_BINDING'
abpath=HERE.parent/'native-v2/qualified.json'
require(sha(abpath.read_bytes())==AB_SHA,'actual A/B result not bound')
ab=json.loads(abpath.read_text(encoding='utf-8'))
require(ab['status']=='QUALIFIED_BOUNDED_PEER_FRAME_TOOLS_AND_AB_PENDING_INTEGRATED_REVIEW'and ab['acceptance_exit']==0 and ab['all_source_ZIP_adapter_image_final_exact']is True,'A/B prerequisite incomplete')
require(ab['source_head']==HEAD and ab['source_zip_sha256']==ZIP and[(x['kind'],x['new_passed'])for x in ab['native']]==[('A',60),('B',60)],'source/new60 A/B prerequisite differs')
record={'status':'RUNNING','source_head':HEAD,'source_files':1522,'source_zip_sha256':ZIP,'source_manifest_sha256':MANIFEST,'adapter_sha256':control_sha,'image':{'tag':TAG,'id':IMAGE},'selection':SELECTION,'native':[],'full_SI5_P6_acceptance':False,'acceptance_exit':1}
retained_path=HERE.parent/'native-v1/retained-tools-actual.json'
require(sha(retained_path.read_bytes())=='53b37c28fd5ca642e3a75fbf8dde18562b45fc61188160b1b60228f17fdfaa97','retained tools receipt drift')
retained=json.loads(retained_path.read_text(encoding='utf-8'))
require(retained['actual_docker_die_event_exit']==0 and retained['original_host_all_source_identity_final_exact']is True,'retained tools not qualified')
require(sha((HERE.parent/'native-v1/tools.log').read_bytes())==retained['log_sha256'],'retained tools raw drift')
require(set(retained['result']['steps'])=={'snapshot','install',*g.TOOL_STEPS}and not g.single_findings(retained['result']['steps']),'retained official tools judge differs')
require(retained['result']['steps']['snapshot']['files']==1522 and retained['result']['steps']['snapshot']['skipped']==0,'retained source snapshot differs')
record['retained_required_tools']={'receipt_sha256':sha(retained_path.read_bytes()),'native_result':retained['result'],'container_id':retained['container_id'],'actual_docker_exit':0,'native_replay':False}
write(HERE/'qualified.json',record)
code=1
try:
 for kind in ['ARM']:
  identity();label='P6-SI5-PEER-FRAME-'+kind+'-20261028';log=HERE/(kind+'.log')
  if kind=='tools':container=g.tools_spec(IMAGE,label,g.TOOL_STEPS);timeout=g.TOOLS_TIMEOUT_S
  else:
   container=g.leg_spec(IMAGE,label,'B',['-c','pyproject.toml',*SELECTION,'--junitxml=/si5-evidence/'+kind+'.xml'])
   container=dataclasses.replace(container,platform='linux/arm64',mounts=(*container.mounts,g.Mount(target='/si5-evidence',source=str(HERE),kind='bind')))
   timeout=g.PYTEST_TIMEOUT_S
  require(not container.network,'native network must be disabled')
  outcome=g.run_container(container,log,timeout,echo=False)
  raw=dataclasses.asdict(outcome);write(HERE/(kind+'-raw.json'),raw)
  require(not outcome.timed_out and outcome.exit_code==0 and outcome.result is not None,'native failed or incomplete:'+kind)
  result=outcome.result;steps=result['steps'];expected={'snapshot','install',*g.TOOL_STEPS}if kind=='tools'else{'snapshot','install','pytest-B'}
  require(set(steps)==expected and all(x['exit']==0 for x in steps.values()),'required official steps incomplete')
  require(not g.single_findings(steps),'official judge findings:'+kind)
  require(result['python']=='3.14.8'and result['machine']=='aarch64','runtime differs')
  require(steps['snapshot']['files']==1522 and steps['snapshot']['skipped']==0,'snapshot differs')
  entry={'kind':kind,'exit':0,'python':result['python'],'machine':result['machine'],'steps':list(steps),'log_sha256':sha(log.read_bytes()),'raw_sha256':sha((HERE/(kind+'-raw.json')).read_bytes())}
  if kind!='tools':
   report=steps['pytest-B']['report'];require(report['deselected']==0 and not report['skips']and not report['failures'],'not all cases ran')
   cases=ET.parse(HERE/(kind+'.xml')).findall('.//testcase');ids=[(x.attrib['classname'],x.attrib['name'])for x in cases]
   require(len(ids)==len(set(ids))and all(not any(child.tag in {'failure','error','skipped'}for child in x)for x in cases),'JUnit duplicate or nonpass case')
   require(report['outcomes']=={'passed':len(cases)},'official/JUnit outcome parity differs')
   new_ids=[x for x in ids if x[0].startswith('tests.safebox.gate.')]
   require(len(new_ids)==60 and{(c,n.split('[',1)[0])for c,n in new_ids}==new_functions,'new60 actual cases incomplete')
   entry.update(passed=len(cases),new_passed=len(new_ids),affected_passed=len(cases)-len(new_ids),junit_sha256=sha((HERE/(kind+'.xml')).read_bytes()))
  identity();require(g._image_id(TAG)==IMAGE,'image drift after native');entry['full_source_ZIP_adapter_image_before_after_exact']=True
  record['native'].append(entry);write(HERE/'qualified.json',record);print(json.dumps(entry),flush=True)
 record['status']='QUALIFIED_BOUNDED_PEER_FRAME_ARM_PENDING_INTEGRATED_REVIEW';code=0
except BaseException as error:
 record.update(status='RED_OR_UNQUALIFIED',failure_type=type(error).__name__,failure=str(error));(HERE/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
finally:
 try:identity();require(g._image_id(TAG)==IMAGE,'final image drift');record['all_source_ZIP_adapter_image_final_exact']=True
 except BaseException as error:record.update(status='RED_OR_UNQUALIFIED',identity_failure=str(error));code=1
 record['acceptance_exit']=code;write(HERE/'qualified.json',record)
print(json.dumps(record),flush=True)
raise SystemExit(code)
