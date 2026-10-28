"""Exact SI5 source: official tools and focused legs; no whole-SI5 acceptance."""
from pathlib import Path, PurePosixPath
import ast, dataclasses, hashlib, importlib.util, json, stat, sys, traceback, zipfile
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ARC=HERE.parent.parent.parent/'linux-archives/P6-SI5-UID-FIXTURE-SOURCE-20261028'
SOURCE=ARC/'source'
HEAD='9b73a3a880c409986b260b3b0dab029d75bcc68c'
ZIP='84dad4f9ce283c121f5904f85513e3c27c55efccf2801c5375fd24a91522f5f3'
MANIFEST='57043d565d48bea114ccb12e03f1abf16aff02572acf8c25893a48df39d8bfe9'
IMAGE='sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e'
TAG='trader-linux-test-arm64:844f8d0b8a3b'
SELECTION=['tests/safebox/gate', 'tests/unit/scaffold/test_linux_gate.py::test_a_leg_gets_an_ext4_basetemp_volume_and_its_own_hypothesis_volume', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_preserves_every_original_spec_field_except_bootstrap', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_leaves_tools_at_original_uid_and_command', 'tests/unit/scaffold/test_linux_gate.py::test_a_container_is_removed_initialised_never_pulled_offline_uid_1000_and_bounded', 'tests/unit/scaffold/test_linux_gate.py::test_the_tools_container_uses_the_shared_cache_volume', 'tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256']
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
 require(m['head']==HEAD and len(m['files'])==1523 and m['archive_sha256']==ZIP,'source header drift')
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
   names=ast.literal_eval(node.args[0]);values=names.split(',')if isinstance(names,str)else names;require('request'not in[x.strip()for x in values],'reserved pytest parameter')
require(len(new_functions)==30,'new selector inventory differs')
for name in SELECTION:
 file,sep,suffix=name.partition('::');require((SOURCE/file).exists(),'unknown selected path')
 if sep:
  tree=ast.parse((SOURCE/file).read_text(encoding='utf-8'));require(any(isinstance(n,ast.FunctionDef)and n.name==suffix.split('[',1)[0]for n in tree.body),'unknown selected function')
prior_path=HERE.parent/'native-r1/qualified.json'
require(sha(prior_path.read_bytes())=='021a2a9e8cae777122f15bdb2f8f221ae03072f25e03323810890a7a58def744','required tools/A57 receipt drift')
prior=json.loads(prior_path.read_text(encoding='utf-8'))
require(prior['acceptance_exit']==0 and prior['all_source_ZIP_adapter_image_final_exact']is True and prior['source_head']==HEAD and prior['source_zip_sha256']==ZIP,'actual required tools/A57 prerequisite differs')
require([(x['kind'],x.get('passed'))for x in prior['native']]==[('tools',None),('A',57)],'tools/A57 incomplete')
B_SHA='97828aba8bb5f3e5ec6f88c36b3e8ea3dd8a61872a128a2069b2687cb9a4f57f'
bpath=HERE.parent/'native-b1/qualified.json'
require(sha(bpath.read_bytes())==B_SHA,'actual firstB receipt not yet bound')
bproof=json.loads(bpath.read_text(encoding='utf-8'))
require(bproof['acceptance_exit']==0 and bproof['source_head']==HEAD and bproof['source_zip_sha256']==ZIP and bproof['native'][0]['passed']==1844,'actual B prerequisite differs')
record={'status':'RUNNING','source_head':HEAD,'source_files':1523,'source_zip_sha256':ZIP,'source_manifest_sha256':MANIFEST,'adapter_sha256':control_sha,'image':{'tag':TAG,'id':IMAGE},'selection':SELECTION,'native':[],'retained_required_tools_and_A57_sha256':sha(prior_path.read_bytes()),'full_SI5_P6_acceptance':False,'acceptance_exit':1}
write(HERE/'qualified.json',record)
code=1
try:
 for kind in ['ARM']:
  identity();label='P6-SI5-UID-FIXTURE-'+kind+'-20261028';log=HERE/(kind+'.log')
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
  require(steps['snapshot']['files']==1523 and steps['snapshot']['skipped']==0,'snapshot differs')
  entry={'kind':kind,'exit':0,'python':result['python'],'machine':result['machine'],'steps':list(steps),'log_sha256':sha(log.read_bytes()),'raw_sha256':sha((HERE/(kind+'-raw.json')).read_bytes())}
  if kind!='tools':
   report=steps['pytest-B']['report'];require(report['deselected']==0 and not report['skips']and not report['failures'],'not all cases ran')
   cases=ET.parse(HERE/(kind+'.xml')).findall('.//testcase');ids=[(x.attrib['classname'],x.attrib['name'])for x in cases]
   require(len(ids)==len(set(ids))and all(not any(child.tag in {'failure','error','skipped'}for child in x)for x in cases),'JUnit duplicate or nonpass case')
   require(report['outcomes']=={'passed':len(cases)},'official/JUnit outcome parity differs')
   new_ids=[x for x in ids if x[0].startswith('tests.safebox.gate.')]
   require(len(cases)==85 and len(new_ids)==77 and{(c,n.split('[',1)[0])for c,n in new_ids}==new_functions,'ARM85/new77 actual cases incomplete')
   entry.update(passed=len(cases),new_passed=len(new_ids),affected_passed=len(cases)-len(new_ids),junit_sha256=sha((HERE/(kind+'.xml')).read_bytes()))
  identity();require(g._image_id(TAG)==IMAGE,'image drift after native');entry['full_source_ZIP_adapter_image_before_after_exact']=True
  record['native'].append(entry);write(HERE/'qualified.json',record);print(json.dumps(entry),flush=True)
 record['status']='QUALIFIED_ARM85_WITH_NEW77_PENDING_INTEGRATED_REVIEW';code=0
except BaseException as error:
 record.update(status='RED_OR_UNQUALIFIED',failure_type=type(error).__name__,failure=str(error));(HERE/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
finally:
 try:identity();require(g._image_id(TAG)==IMAGE,'final image drift');record['all_source_ZIP_adapter_image_final_exact']=True
 except BaseException as error:record.update(status='RED_OR_UNQUALIFIED',identity_failure=str(error));code=1
 record['acceptance_exit']=code;write(HERE/'qualified.json',record)
print(json.dumps(record),flush=True)
raise SystemExit(code)
