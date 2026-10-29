"""Current actual-main union: only15 concretely affected architecture/registration/ARM controls."""
from pathlib import Path
import ast, dataclasses, hashlib, importlib.util, json, stat, sys, traceback, zipfile
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ARC=Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\linux-archives\\P6-SI4-APPROVAL-KEY-UNION-SOURCE-20261029')
SOURCE=ARC/'source'
HEAD='ab84768914b0b3120daced38d6c08e8e6b8527da'
ZIP='ed90c7c7add8e086b1a71ccb46ce8ee6ed5b895c21ab1ca350a517a669706bbd'
MANIFEST='dedf766a7f5f82713ef56a57f4a2fb6e18572a93d884dd35128005abef21fe33'
AMD=('trader-linux-test:c4c2f8cdce5c','sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba')
ARM=('trader-linux-test-arm64:844f8d0b8a3b','sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e')
SELECTION=['tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256', 'tests/safebox/frozen/test_boundary.py::test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock', 'tests/safebox/frozen/test_boundary.py::test_importing_every_safe_box_module_loads_no_trader_and_no_other_package', 'tests/safebox/frozen/test_boundary.py::test_ar_sb_01_keeps_the_safe_box_off_every_trader_package', 'tests/safebox/frozen/test_boundary.py::test_ar_sb_02_keeps_every_trader_package_off_the_safe_box', 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src', 'tests/architecture/test_tripwires.py::test_the_safe_box_grants_name_a_file_that_exists_and_the_plan', 'tests/architecture/test_tripwires.py::test_the_safe_box_adds_exactly_its_pinned_restricted_grants', 'tests/architecture/test_tripwires.py::test_the_safe_box_package_is_new_exists_and_names_the_plan', 'tests/unit/scaffold/test_linux_gate.py::test_the_arm64_spot_tests_exist', 'tests/unit/scaffold/test_linux_gate.py::test_arm64_spot_list_pins_atomic_batch_keys_and_signers', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_preserves_every_original_spec_field_except_bootstrap', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_leaves_tools_at_original_uid_and_command', 'tests/unit/scaffold/test_linux_gate.py::test_leg_a_is_strict_ascii_and_leg_b_is_the_router_environment']
SELECTION_BY_KIND={'A': ['tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256', 'tests/safebox/frozen/test_boundary.py::test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock', 'tests/safebox/frozen/test_boundary.py::test_importing_every_safe_box_module_loads_no_trader_and_no_other_package', 'tests/safebox/frozen/test_boundary.py::test_ar_sb_01_keeps_the_safe_box_off_every_trader_package', 'tests/safebox/frozen/test_boundary.py::test_ar_sb_02_keeps_every_trader_package_off_the_safe_box', 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src', 'tests/architecture/test_tripwires.py::test_the_safe_box_grants_name_a_file_that_exists_and_the_plan', 'tests/architecture/test_tripwires.py::test_the_safe_box_adds_exactly_its_pinned_restricted_grants', 'tests/architecture/test_tripwires.py::test_the_safe_box_package_is_new_exists_and_names_the_plan', 'tests/unit/scaffold/test_linux_gate.py::test_the_arm64_spot_tests_exist', 'tests/unit/scaffold/test_linux_gate.py::test_arm64_spot_list_pins_atomic_batch_keys_and_signers', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_preserves_every_original_spec_field_except_bootstrap', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_leaves_tools_at_original_uid_and_command', 'tests/unit/scaffold/test_linux_gate.py::test_leg_a_is_strict_ascii_and_leg_b_is_the_router_environment'], 'B': ['tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256', 'tests/safebox/frozen/test_boundary.py::test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock', 'tests/safebox/frozen/test_boundary.py::test_importing_every_safe_box_module_loads_no_trader_and_no_other_package', 'tests/safebox/frozen/test_boundary.py::test_ar_sb_01_keeps_the_safe_box_off_every_trader_package', 'tests/safebox/frozen/test_boundary.py::test_ar_sb_02_keeps_every_trader_package_off_the_safe_box', 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src', 'tests/architecture/test_tripwires.py::test_the_safe_box_grants_name_a_file_that_exists_and_the_plan', 'tests/architecture/test_tripwires.py::test_the_safe_box_adds_exactly_its_pinned_restricted_grants', 'tests/architecture/test_tripwires.py::test_the_safe_box_package_is_new_exists_and_names_the_plan', 'tests/unit/scaffold/test_linux_gate.py::test_the_arm64_spot_tests_exist', 'tests/unit/scaffold/test_linux_gate.py::test_arm64_spot_list_pins_atomic_batch_keys_and_signers', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_preserves_every_original_spec_field_except_bootstrap', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_leaves_tools_at_original_uid_and_command', 'tests/unit/scaffold/test_linux_gate.py::test_leg_a_is_strict_ascii_and_leg_b_is_the_router_environment'], 'ARM': ['tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256', 'tests/safebox/frozen/test_boundary.py::test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock', 'tests/safebox/frozen/test_boundary.py::test_importing_every_safe_box_module_loads_no_trader_and_no_other_package', 'tests/safebox/frozen/test_boundary.py::test_ar_sb_01_keeps_the_safe_box_off_every_trader_package', 'tests/safebox/frozen/test_boundary.py::test_ar_sb_02_keeps_every_trader_package_off_the_safe_box', 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src', 'tests/architecture/test_tripwires.py::test_the_safe_box_grants_name_a_file_that_exists_and_the_plan', 'tests/architecture/test_tripwires.py::test_the_safe_box_adds_exactly_its_pinned_restricted_grants', 'tests/architecture/test_tripwires.py::test_the_safe_box_package_is_new_exists_and_names_the_plan', 'tests/unit/scaffold/test_linux_gate.py::test_the_arm64_spot_tests_exist', 'tests/unit/scaffold/test_linux_gate.py::test_arm64_spot_list_pins_atomic_batch_keys_and_signers', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_preserves_every_original_spec_field_except_bootstrap', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_leaves_tools_at_original_uid_and_command', 'tests/unit/scaffold/test_linux_gate.py::test_leg_a_is_strict_ascii_and_leg_b_is_the_router_environment']}
ALL_COUNTS={'tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files': 1, 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256': 1, 'tests/safebox/frozen/test_boundary.py::test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock': 1, 'tests/safebox/frozen/test_boundary.py::test_importing_every_safe_box_module_loads_no_trader_and_no_other_package': 1, 'tests/safebox/frozen/test_boundary.py::test_ar_sb_01_keeps_the_safe_box_off_every_trader_package': 1, 'tests/safebox/frozen/test_boundary.py::test_ar_sb_02_keeps_every_trader_package_off_the_safe_box': 1, 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src': 1, 'tests/architecture/test_tripwires.py::test_the_safe_box_grants_name_a_file_that_exists_and_the_plan': 1, 'tests/architecture/test_tripwires.py::test_the_safe_box_adds_exactly_its_pinned_restricted_grants': 1, 'tests/architecture/test_tripwires.py::test_the_safe_box_package_is_new_exists_and_names_the_plan': 1, 'tests/unit/scaffold/test_linux_gate.py::test_the_arm64_spot_tests_exist': 1, 'tests/unit/scaffold/test_linux_gate.py::test_arm64_spot_list_pins_atomic_batch_keys_and_signers': 1, 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_preserves_every_original_spec_field_except_bootstrap': 1, 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_leaves_tools_at_original_uid_and_command': 1, 'tests/unit/scaffold/test_linux_gate.py::test_leg_a_is_strict_ascii_and_leg_b_is_the_router_environment': 1}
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
 claim_path=Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\p6-si4-approval-key-v1\\claim.json');require(sha(claim_path.read_bytes())=='8bbabf576d0528700046723737da4cca3ea48271a69a007acf02de8f4a89fced','claim drift')
 for path,digest in json.loads(claim_path.read_text(encoding='utf-8'))['effective_inputs'].items():require(sha(Path(path).read_bytes())==digest,'effective input drift')
 require(stat.S_ISDIR(ARC.lstat().st_mode)and not ARC.is_symlink()and not ARC.is_junction(),'archive root type')
 for name in ['manifest.json','source.zip']:require(stat.S_ISREG((ARC/name).lstat().st_mode)and not(ARC/name).is_symlink(),'archive file type')
 require(sha((ARC/'manifest.json').read_bytes())==MANIFEST,'manifest drift')
 m=json.loads((ARC/'manifest.json').read_text(encoding='utf-8'));require(m['head']==HEAD and len(m['files'])==1562 and m['archive_sha256']==ZIP,'source header drift')
 require(stat.S_ISDIR(SOURCE.lstat().st_mode)and not SOURCE.is_symlink()and not SOURCE.is_junction(),'source root type')
 files={};dirs=set()
 for p in SOURCE.rglob('*'):
  require(not p.is_symlink()and not p.is_junction(),'source link');mode=p.lstat().st_mode
  if stat.S_ISREG(mode):files[p.relative_to(SOURCE).as_posix()]=sha(p.read_bytes())
  else:require(stat.S_ISDIR(mode),'nonregular source');dirs.add(p.relative_to(SOURCE).as_posix())
 require(files==m['files']and dirs==set(m['directories']),'all source file/directory inventory differs');require(sha((ARC/'source.zip').read_bytes())==ZIP,'ZIP drift')
 with zipfile.ZipFile(ARC/'source.zip')as z:
  entries=z.infolist();require(len({i.filename for i in entries})==len(entries),'ZIP duplicate member')
  require({i.filename.rstrip('/')for i in entries if i.is_dir()}==dirs,'ZIP directory inventory')
  for i in entries:require(not i.flag_bits&1 and stat.S_IFMT(i.external_attr>>16)in(0,stat.S_IFDIR if i.is_dir()else stat.S_IFREG),'ZIP member type')
  require({i.filename:sha(z.read(i))for i in entries if not i.is_dir()}==files,'ZIP members differ')
 return m
m=identity()
for name in ['scripts/linux_gate.py','src/trader_domain/clock.py','scripts/linux_uid_peer_fixture.py']:require(sha((SOURCE/name).read_bytes())==m['files'][name],'consumed control drift')
for selected in SELECTION:
 path,_,name=selected.partition('::');tree=ast.parse((SOURCE/path).read_text(encoding='utf-8'));require(any(isinstance(n,ast.FunctionDef)and n.name==name.split('[',1)[0] for n in tree.body),'unknown selector')
 for node in ast.walk(tree):
  if isinstance(node,ast.Call)and isinstance(node.func,ast.Attribute)and node.func.attr=='parametrize':
   names=ast.literal_eval(node.args[0]);values=names.split(',')if isinstance(names,str)else names;require('request'not in[x.strip()for x in values],'reserved pytest parameter')
module='si5_metadata_official_gate';spec=importlib.util.spec_from_file_location(module,SOURCE/'scripts/linux_gate.py');g=importlib.util.module_from_spec(spec);sys.modules[module]=g;spec.loader.exec_module(g)
record={'status':'RUNNING','source_head':HEAD,'source_zip_sha256':ZIP,'source_manifest_sha256':MANIFEST,'source_files':1562,'adapter_sha256':control_sha,'selection':SELECTION,'native':[],'full_phase_acceptance':False,'acceptance_exit':1};write(HERE/'qualified.json',record);code=1
try:
 for kind in ['A','B','ARM']:
  SELECTION=SELECTION_BY_KIND[kind];EXPECTED_COUNTS={item:ALL_COUNTS[item]for item in SELECTION};expected_total=sum(EXPECTED_COUNTS.values())
  identity();tag,image=ARM if kind=='ARM'else AMD;require(g._image_exists(tag)and g._image_id(tag)==image,'qualified image differs')
  leg='B'if kind=='ARM'else kind;machine='aarch64'if kind=='ARM'else'x86_64';label='P6-SI4-APPROVAL-UNION-PRECHECK-'+kind+'-20261029';log=HERE/(kind+'.log')
  container=g.leg_spec(image,label,leg,['-c','pyproject.toml',*SELECTION,'--junitxml=/si4-evidence/'+kind+'.xml']);container=dataclasses.replace(container,platform='linux/arm64'if kind=='ARM'else'linux/amd64',mounts=(*container.mounts,g.Mount(target='/si4-evidence',source=str(HERE),kind='bind')))
  require(not container.network,'native network enabled');outcome=g.run_container(container,log,g.PYTEST_TIMEOUT_S,echo=False);write(HERE/(kind+'-raw.json'),dataclasses.asdict(outcome))
  require(not outcome.timed_out and outcome.exit_code==0 and outcome.result is not None,'native failed/incomplete:'+kind);result=outcome.result;steps=result['steps']
  require(set(steps)=={'snapshot','install','pytest-'+leg}and all(v['exit']==0 for v in steps.values())and not g.single_findings(steps),'official steps/judge differs')
  require(result['python']=='3.14.8'and result['machine']==machine and steps['snapshot']['files']==1562 and steps['snapshot']['skipped']==0,'runtime/source snapshot differs')
  report=steps['pytest-'+leg]['report'];require(report['outcomes']=={'passed':expected_total}and report['deselected']==0 and not report['skips']and not report['failures'],'exactaffected/noother report differs')
  cases=ET.parse(HERE/(kind+'.xml')).findall('.//testcase');ids=[(x.attrib['classname'],x.attrib['name'])for x in cases];require(len(ids)==len(set(ids))==expected_total and all(not any(c.tag in{'failure','error','skipped'}for c in x)for x in cases),'JUnit parity differs');require(all(any(c==s.partition('::')[0][:-3].replace('/','.')and (v==s.partition('::')[2] if '['in s.partition('::')[2] else v.split('[',1)[0]==s.partition('::')[2])for c,v in ids)for s in SELECTION),'literal selector coverage incomplete')
  actual_counts={}
  for class_name,case_name in ids:
   key=class_name.replace('.','/')+'.py::'+case_name;actual_counts[key]=actual_counts.get(key,0)+1
  require(actual_counts==EXPECTED_COUNTS,'exact per-selector native count differs')
  identity();require(g._image_id(tag)==image,'image drift after native');entry={'kind':kind,'passed':expected_total,'new_component_cases':0,'affected_registration_cases':15,'python':result['python'],'machine':machine,'image':image,'raw_sha256':sha((HERE/(kind+'-raw.json')).read_bytes()),'log_sha256':sha(log.read_bytes()),'junit_sha256':sha((HERE/(kind+'.xml')).read_bytes()),'all_source_ZIP_adapter_image_before_after_exact':True};record['native'].append(entry);write(HERE/'qualified.json',record);print(json.dumps(entry),flush=True)
 record['status']='QUALIFIED_APPROVAL_KEY_CURRENT_UNION_A_B_ARM15_AFFECTED_ONLY';code=0
except BaseException as error:
 record.update(status='RED_OR_UNQUALIFIED',failure_type=type(error).__name__,failure=str(error));(HERE/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
finally:
 try:identity();record['all_source_ZIP_adapter_final_exact']=True
 except BaseException as error:record.update(status='RED_OR_UNQUALIFIED',identity_failure=str(error));code=1
 record['acceptance_exit']=code;write(HERE/'qualified.json',record)
print(json.dumps(record),flush=True)
raise SystemExit(code)
