"""Current actual-main union: only15 concretely affected architecture/registration/ARM controls."""
from pathlib import Path
import argparse, ast, base64, dataclasses, hashlib, importlib.util, json, stat, sys, traceback, zipfile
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
 verify_inputs()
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

CLAIM_SHA='8bbabf576d0528700046723737da4cca3ea48271a69a007acf02de8f4a89fced'
RETENTION_SHA='b121b2c17155cc2eb36c2487e8a4443a6e7e433860bdad72ea3d5f7dc28a4963'
APPEND_SHA='090655fc08bba1b078bec5c87850c7afc2c61541bced64920f1affa5a28fe25a'
PLAN_SHA='3d8616334a0e6e0ebf778c8b51a27165e58312aa3f9ecd92aa6e18b75e6e8c82'
OLD_ANSWERS='987700f6cd500ad622bc5522c22bfdcc8cf448972efdd8b58200e46e71c22aac'
CURRENT_ANSWERS='e148acbfb9d7cb524b1588e684997e7604db09cbbacbe5700a99f594b7c2b5cc'
ANSWERS=Path('C:/Users/NSDAA/CRYPTO/docs/spec/readme-answers.md')
OLD_ANSWERS_PATH=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P6-SI4-APPROVAL-KEY-SOURCE-20261029/source/docs/spec/readme-answers.md')

def pinned(path,digest):
 require(stat.S_ISREG(path.lstat().st_mode)and not path.is_symlink()and not path.is_junction(),'nonregular input:'+str(path));raw=path.read_bytes();require(sha(raw)==digest,'exact pinned input differs:'+str(path));return raw

def verify_inputs():
 for root in [ARC,SOURCE]:require(stat.S_ISDIR(root.lstat().st_mode)and not root.is_symlink()and not root.is_junction(),'source/archive root type')
 claim=json.loads(pinned(HERE.parent.parent/'claim.json',CLAIM_SHA).decode('utf-8'));retained=json.loads(pinned(HERE.parent/'input-qualification.json',RETENTION_SHA).decode('utf-8'));append=json.loads(pinned(HERE.parent.parent/'mutation-preparation-v1/answers-append-input-qualification.json',APPEND_SHA).decode('utf-8'))
 require(retained['final_source']==HEAD and retained['old_source']=='64bb257d3ea32d244e86a3f21a1dc8c16d234d9c'and retained['runtime_import_closure_count']==27,'exact retained input proof source differs')
 for name,digest in retained['runtime_import_closure_all_old_bytes_exact'].items():pinned(SOURCE/name,digest)
 require(append['status']=='EXACT_ARM_FIXTURE_L1_REJECTION_APPEND_ONLY_NO_APPROVAL_RUNTIME_OR_ORACLE_CHANGE'and append['old_readme_sha256']==OLD_ANSWERS and append['current_readme_sha256']==CURRENT_ANSWERS and append['entire_old_byteprefix_held'],'exact append semantic proof differs')
 before=pinned(OLD_ANSWERS_PATH,OLD_ANSWERS);current=pinned(ANSWERS,CURRENT_ANSWERS);tail=base64.b64decode(append['appended_bytes_b64'],validate=True);require(sha(tail)==append['appended_bytes_sha256']and current==before+tail and current.startswith(before),'exact old answers prefix/new append differs')
 for name,value in append['actual_consumer_pins'].items():
  raw=pinned(SOURCE/name,value['sha256']);require(sha(ast.dump(ast.parse(raw.decode('utf-8')),include_attributes=False).encode())==value['module_AST_sha256']and b'readme-answers.md'not in raw,'actual unchanged approval doc consumer differs')
 actual={};amended=0;require(len(claim['effective_inputs'])==5,'original exact input inventory differs')
 for name,digest in claim['effective_inputs'].items():
  path=Path(name)
  if path==ANSWERS:require(digest==OLD_ANSWERS,'only original exact answers pin may be amended');amended+=1;actual[name]=CURRENT_ANSWERS
  else:pinned(path,digest);actual[name]=digest
 require(amended==1,'only one exact canonical answers bridge allowed');return actual

def preflight():
 m=identity();actual=verify_inputs();prepared_raw=(HERE/'prepared.json').read_bytes();prepared=json.loads(prepared_raw.decode('utf-8'));require(prepared['adapter_sha256']==control_sha,'prepared exact adapter differs');source=prepared['source']
 require(source['source_head']==HEAD and source['source_files']==1562 and source['source_zip_sha256']==ZIP and source['source_manifest_sha256']==MANIFEST,'prepared source differs')
 pinned(HERE.parent/'source-proof.json',source['sourceproof_sha256'])
 require(prepared['selection_plan_sha256']==PLAN_SHA and prepared['input_qualification_sha256']==RETENTION_SHA and prepared['append_input_qualification_sha256']==APPEND_SHA and prepared['original_claim_sha256']==CLAIM_SHA,'prepared exact input bindings differ')
 plan=json.loads(pinned(HERE.parent/'affected-check-plan.json',PLAN_SHA).decode('utf-8'));require(plan['selection_by_kind']==SELECTION_BY_KIND and plan['expected_counts']==ALL_COUNTS and plan['expected_each']==15,'prepared exact selection/count plan differs')
 for kind in ['A','B','ARM']:require(SELECTION_BY_KIND[kind]==SELECTION and sum(ALL_COUNTS[n]for n in SELECTION_BY_KIND[kind])==15,'exact affected15 scope differs')
 for selected in SELECTION:
  path,_,name=selected.partition('::');raw=(SOURCE/path).read_bytes();tree=ast.parse(raw.decode('utf-8'));node=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name==name.split('[',1)[0]);origin=plan['origins'][selected];require(sha(raw)==origin['source_sha256']and sha(ast.dump(node,include_attributes=False).encode())==origin['AST_sha256'],'exact selector source/AST differs')
  for item in ast.walk(tree):
   if isinstance(item,ast.Call)and isinstance(item.func,ast.Attribute)and item.func.attr=='parametrize':
    names=ast.literal_eval(item.args[0]);names=names.split(',')if isinstance(names,str)else names;require('request'not in[n.strip()for n in names],'reserved pytest parameter')
 for name in ['scripts/linux_gate.py','src/trader_domain/clock.py','scripts/linux_uid_peer_fixture.py']:pinned(SOURCE/name,m['files'][name])
 return {'status':'PURE_HOST_PREFLIGHT_CURRENT_EXACT_INPUTS_SOURCE_SELECTORS_VERIFIED_NO_DOCKER','source':source,'adapter_sha256':control_sha,'prepared_sha256':sha(prepared_raw),'selection_plan_sha256':PLAN_SHA,'retained_input_proof_sha256':RETENTION_SHA,'append_input_qualification_sha256':APPEND_SHA,'original_claim_sha256':CLAIM_SHA,'effective_inputs':actual,'expected_each':15,'expected_native_processes':3,'no_old17_42mutants_72intake_wholeARM_replay':True}

def authorize(path,release_sha,facts):
 require(len(release_sha)==64 and all(x in '0123456789abcdef'for x in release_sha),'exact ROOT release SHA required');release=json.loads(pinned(path,release_sha).decode('utf-8'));require(release['authority']=='ROOT'and release['status']=='RELEASED_ONLY_APPROVAL_CURRENT_AFFECTED15_A_B_ARM'and not release.get('template_only_not_a_release',False),'actual exact ROOT15 release required')
 for key in ['source','adapter_sha256','prepared_sha256','selection_plan_sha256','retained_input_proof_sha256','append_input_qualification_sha256','original_claim_sha256','effective_inputs','expected_each','expected_native_processes','no_old17_42mutants_72intake_wholeARM_replay']:require(release[key]==facts[key],'ROOT15 release binding differs:'+key)
 require(sha((HERE/'prepared.json').read_bytes())==facts['prepared_sha256'],'prepared bytes changed');return release

def execute(release_path,release_sha):
 global SELECTION
 facts=preflight();release=authorize(release_path,release_sha,facts)
 def check_release():require(preflight()==facts and authorize(release_path,release_sha,facts)==release,'ROOT15 source/input/prepared/release drift')
 require(not any((HERE/n).exists()for n in ['qualified.json','A.log','B.log','ARM.log','A-raw.json','B-raw.json','ARM-raw.json']),'original current15 already attempted; preserve evidence')
 check_release()
 module='si5_metadata_official_gate';spec=importlib.util.spec_from_file_location(module,SOURCE/'scripts/linux_gate.py');g=importlib.util.module_from_spec(spec);sys.modules[module]=g;spec.loader.exec_module(g)

 record={'status':'RUNNING','source_head':HEAD,'source_zip_sha256':ZIP,'source_manifest_sha256':MANIFEST,'source_files':1562,'adapter_sha256':control_sha,'selection':SELECTION,'native':[],'full_phase_acceptance':False,'acceptance_exit':1};record.update(ROOT_release_sha256=release_sha,prepared_sha256=facts['prepared_sha256'],append_input_qualification_sha256=APPEND_SHA);write(HERE/'qualified.json',record);code=1
 try:
  for kind in ['A','B','ARM']:
   SELECTION=SELECTION_BY_KIND[kind];EXPECTED_COUNTS={item:ALL_COUNTS[item]for item in SELECTION};expected_total=sum(EXPECTED_COUNTS.values())
   identity();check_release();tag,image=ARM if kind=='ARM'else AMD;require(g._image_exists(tag)and g._image_id(tag)==image,'qualified image differs')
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
   identity();check_release();require(g._image_id(tag)==image,'image drift after native');entry={'kind':kind,'passed':expected_total,'new_component_cases':0,'affected_registration_cases':15,'python':result['python'],'machine':machine,'image':image,'raw_sha256':sha((HERE/(kind+'-raw.json')).read_bytes()),'log_sha256':sha(log.read_bytes()),'junit_sha256':sha((HERE/(kind+'.xml')).read_bytes()),'all_source_ZIP_adapter_image_before_after_exact':True};record['native'].append(entry);write(HERE/'qualified.json',record);print(json.dumps(entry),flush=True)
  record['status']='QUALIFIED_APPROVAL_KEY_CURRENT_UNION_A_B_ARM15_AFFECTED_ONLY';code=0
 except BaseException as error:
  record.update(status='RED_OR_UNQUALIFIED',failure_type=type(error).__name__,failure=str(error));(HERE/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
 finally:
  try:identity();check_release();record['all_source_ZIP_adapter_final_exact']=True
  except BaseException as error:record.update(status='RED_OR_UNQUALIFIED',identity_failure=str(error));code=1
  record['acceptance_exit']=code;write(HERE/'qualified.json',record)
 print(json.dumps(record),flush=True)
 return code

def main():
 parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['preflight','execute']);parser.add_argument('--release',type=Path);parser.add_argument('--release-sha');args=parser.parse_args()
 if args.mode=='preflight':print(json.dumps(preflight()),flush=True);return 0
 require(args.release is not None and args.release_sha is not None,'exact ROOT15 release path/SHA required');return execute(args.release,args.release_sha)
if __name__=='__main__':raise SystemExit(main())
