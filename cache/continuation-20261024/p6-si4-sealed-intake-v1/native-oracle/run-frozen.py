"""Only final new8 causal oracle cases plus changed manifest1 on each leg; retain all old88."""
from pathlib import Path
import ast, dataclasses, hashlib, importlib.util, json, stat, sys, traceback, zipfile
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ARC=Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\linux-archives\\P6-SI4-SEALED-INTAKE-ORACLE-SOURCE-20261028')
SOURCE=ARC/'source'
HEAD='092e7ec2f4b8c5d72ddd0cc28d9db8aa17b09384'
ZIP='ec372feb3b1ed87df1e5543d9a835262c7540bb85962e199aec2ed72bd560891'
MANIFEST='6f97111df8f4e326fc59cfe898092de4028f976fdcd0f35c662d00fcc267e502'
AMD=('trader-linux-test:c4c2f8cdce5c','sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba')
ARM=('trader-linux-test-arm64:844f8d0b8a3b','sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e')
SELECTION=['tests/safebox/vault/test_intake.py::test_public_webcrypto_acceptance_has_an_explicit_assertion_witness', 'tests/safebox/vault/test_intake.py::test_authenticated_local_refusal_zeroizes_both_actual_owned_buffers', 'tests/safebox/vault/test_intake.py::test_sdk_valid_authenticated_inputs_still_obey_exact_wire_contract', 'tests/safebox/vault/test_intake.py::test_cancel_releases_the_actual_ephemeral_private_reference', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256']
SELECTION_BY_KIND={'A': ['tests/safebox/vault/test_intake.py::test_public_webcrypto_acceptance_has_an_explicit_assertion_witness', 'tests/safebox/vault/test_intake.py::test_authenticated_local_refusal_zeroizes_both_actual_owned_buffers', 'tests/safebox/vault/test_intake.py::test_sdk_valid_authenticated_inputs_still_obey_exact_wire_contract', 'tests/safebox/vault/test_intake.py::test_cancel_releases_the_actual_ephemeral_private_reference', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256'], 'B': ['tests/safebox/vault/test_intake.py::test_public_webcrypto_acceptance_has_an_explicit_assertion_witness', 'tests/safebox/vault/test_intake.py::test_authenticated_local_refusal_zeroizes_both_actual_owned_buffers', 'tests/safebox/vault/test_intake.py::test_sdk_valid_authenticated_inputs_still_obey_exact_wire_contract', 'tests/safebox/vault/test_intake.py::test_cancel_releases_the_actual_ephemeral_private_reference', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256'], 'ARM': ['tests/safebox/vault/test_intake.py::test_public_webcrypto_acceptance_has_an_explicit_assertion_witness', 'tests/safebox/vault/test_intake.py::test_authenticated_local_refusal_zeroizes_both_actual_owned_buffers', 'tests/safebox/vault/test_intake.py::test_sdk_valid_authenticated_inputs_still_obey_exact_wire_contract', 'tests/safebox/vault/test_intake.py::test_cancel_releases_the_actual_ephemeral_private_reference', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256']}
ALL_COUNTS={'tests/safebox/vault/test_intake.py::test_public_webcrypto_acceptance_has_an_explicit_assertion_witness': 2, 'tests/safebox/vault/test_intake.py::test_authenticated_local_refusal_zeroizes_both_actual_owned_buffers': 2, 'tests/safebox/vault/test_intake.py::test_sdk_valid_authenticated_inputs_still_obey_exact_wire_contract': 3, 'tests/safebox/vault/test_intake.py::test_cancel_releases_the_actual_ephemeral_private_reference': 1, 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256': 1}
sha=lambda b:hashlib.sha256(b).hexdigest()
control_sha=sha(Path(__file__).read_bytes())
def require(ok,message):
 if not ok:raise ValueError(message)
def default(value):
 if isinstance(value,Path):return str(value)
 raise TypeError('unexpected raw metadata type')
def write(path,value):path.write_text(json.dumps(value,indent=2,default=default)+'\n',encoding='utf-8')
def identity():
 require(sha(Path(__file__).read_bytes())==control_sha,'adapter drift')
 require(sha((ARC/'manifest.json').read_bytes())==MANIFEST,'manifest drift')
 m=json.loads((ARC/'manifest.json').read_text(encoding='utf-8'));require(m['head']==HEAD and len(m['files'])==1549 and m['archive_sha256']==ZIP,'source header drift')
 require(stat.S_ISDIR(SOURCE.lstat().st_mode)and not SOURCE.is_symlink(),'source root type')
 files={}
 for p in SOURCE.rglob('*'):
  require(not p.is_symlink(),'source symlink');mode=p.lstat().st_mode
  if stat.S_ISREG(mode):files[p.relative_to(SOURCE).as_posix()]=sha(p.read_bytes())
  else:require(stat.S_ISDIR(mode),'nonregular source')
 require(files==m['files'],'all source inventory differs');require(sha((ARC/'source.zip').read_bytes())==ZIP,'ZIP drift')
 with zipfile.ZipFile(ARC/'source.zip')as z:require({i.filename:sha(z.read(i))for i in z.infolist()if not i.is_dir()}==files,'ZIP members differ')
 return m
m=identity()
for name in ['scripts/linux_gate.py','src/trader_domain/clock.py']:require(sha((SOURCE/name).read_bytes())==m['files'][name],'consumed control drift')
for selected in SELECTION:
 path,_,name=selected.partition('::');tree=ast.parse((SOURCE/path).read_text(encoding='utf-8'));require(any(isinstance(n,ast.FunctionDef)and n.name==name for n in tree.body),'unknown selector')
 for node in ast.walk(tree):
  if isinstance(node,ast.Call)and isinstance(node.func,ast.Attribute)and node.func.attr=='parametrize':
   names=ast.literal_eval(node.args[0]);values=names.split(',')if isinstance(names,str)else names;require('request'not in[x.strip()for x in values],'reserved pytest parameter')
module='si5_metadata_official_gate';spec=importlib.util.spec_from_file_location(module,SOURCE/'scripts/linux_gate.py');g=importlib.util.module_from_spec(spec);sys.modules[module]=g;spec.loader.exec_module(g)
record={'status':'RUNNING','source_head':HEAD,'source_zip_sha256':ZIP,'source_manifest_sha256':MANIFEST,'source_files':1549,'adapter_sha256':control_sha,'selection':SELECTION,'native':[],'full_phase_acceptance':False,'acceptance_exit':1};write(HERE/'qualified.json',record);code=1
try:
 for kind in ['A','B','ARM']:
  SELECTION=SELECTION_BY_KIND[kind];EXPECTED_COUNTS={item:ALL_COUNTS[item]for item in SELECTION};expected_total=sum(EXPECTED_COUNTS.values())
  identity();tag,image=ARM if kind=='ARM'else AMD;require(g._image_exists(tag)and g._image_id(tag)==image,'qualified image differs')
  leg='B'if kind=='ARM'else kind;machine='aarch64'if kind=='ARM'else'x86_64';label='P6-SI4-SEALED-ORACLE-'+kind+'-20261028';log=HERE/(kind+'.log')
  container=g.leg_spec(image,label,leg,['-c','pyproject.toml',*SELECTION,'--junitxml=/si4-evidence/'+kind+'.xml']);container=dataclasses.replace(container,platform='linux/arm64'if kind=='ARM'else'linux/amd64',mounts=(*container.mounts,g.Mount(target='/si4-evidence',source=str(HERE),kind='bind')))
  require(not container.network,'native network enabled');outcome=g.run_container(container,log,g.PYTEST_TIMEOUT_S,echo=False);write(HERE/(kind+'-raw.json'),dataclasses.asdict(outcome))
  require(not outcome.timed_out and outcome.exit_code==0 and outcome.result is not None,'native failed/incomplete:'+kind);result=outcome.result;steps=result['steps']
  require(set(steps)=={'snapshot','install','pytest-'+leg}and all(v['exit']==0 for v in steps.values())and not g.single_findings(steps),'official steps/judge differs')
  require(result['python']=='3.14.8'and result['machine']==machine and steps['snapshot']['files']==1549 and steps['snapshot']['skipped']==0,'runtime/source snapshot differs')
  report=steps['pytest-'+leg]['report'];require(report['outcomes']=={'passed':expected_total}and report['deselected']==0 and not report['skips']and not report['failures'],'exactaffected/noother report differs')
  cases=ET.parse(HERE/(kind+'.xml')).findall('.//testcase');ids=[(x.attrib['classname'],x.attrib['name'])for x in cases];require(len(ids)==len(set(ids))==expected_total and all(not any(c.tag in{'failure','error','skipped'}for c in x)for x in cases),'JUnit parity differs');require(all(any(c==s.partition('::')[0][:-3].replace('/','.')and v.split('[',1)[0]==s.partition('::')[2]for c,v in ids)for s in SELECTION),'literal selector coverage incomplete')
  actual_counts={}
  for class_name,case_name in ids:
   key=class_name.replace('.','/')+'.py::'+case_name.split('[',1)[0];actual_counts[key]=actual_counts.get(key,0)+1
  require(actual_counts==EXPECTED_COUNTS,'exact per-selector native count differs')
  identity();require(g._image_id(tag)==image,'image drift after native');entry={'kind':kind,'passed':expected_total,'new_cases':8,'affected_cases':1,'python':result['python'],'machine':machine,'image':image,'raw_sha256':sha((HERE/(kind+'-raw.json')).read_bytes()),'log_sha256':sha(log.read_bytes()),'junit_sha256':sha((HERE/(kind+'.xml')).read_bytes()),'all_source_ZIP_adapter_image_before_after_exact':True};record['native'].append(entry);write(HERE/'qualified.json',record);print(json.dumps(entry),flush=True)
 record['status']='QUALIFIED_FINAL_ORACLE_A9_B9_ARM9_PENDING_INTEGRATED_REVIEW';code=0
except BaseException as error:
 record.update(status='RED_OR_UNQUALIFIED',failure_type=type(error).__name__,failure=str(error));(HERE/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
finally:
 try:identity();record['all_source_ZIP_adapter_final_exact']=True
 except BaseException as error:record.update(status='RED_OR_UNQUALIFIED',identity_failure=str(error));code=1
 record['acceptance_exit']=code;write(HERE/'qualified.json',record)
print(json.dumps(record),flush=True)
raise SystemExit(code)
