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
IMAGE='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
TAG='trader-linux-test:c4c2f8cdce5c'
SELECTION=['tests/safebox/gate/test_admission.py::test_actual_kernel_uid_pid_and_admission_reads_zero_bytes', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1000]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1004]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1005]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1006]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1131]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1139]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1201]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1206]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1210]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1214]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1221]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1226]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[65534]', 'tests/safebox/gate/test_admission.py::test_core_quota_refuses_before_read_and_release_allows_next_connection', 'tests/safebox/gate/test_admission.py::test_twelve_actual_connections_and_independent_total_quota_guard', 'tests/safebox/gate/test_admission.py::test_context_error_releases_exactly_one_slot[RuntimeError]', 'tests/safebox/gate/test_admission.py::test_context_error_releases_exactly_one_slot[CancelledError]', 'tests/safebox/gate/test_conn.py::test_split_prefix_and_two_frames_never_prefetch_the_next_frame', 'tests/safebox/gate/test_conn.py::test_oversize_prefix_refuses_before_reading_or_allocating_body[0]', 'tests/safebox/gate/test_conn.py::test_oversize_prefix_refuses_before_reading_or_allocating_body[65537]', 'tests/safebox/gate/test_conn.py::test_oversize_prefix_refuses_before_reading_or_allocating_body[4294967295]', 'tests/safebox/gate/test_conn.py::test_eof_at_every_frame_phase_closes_and_releases[]', 'tests/safebox/gate/test_conn.py::test_eof_at_every_frame_phase_closes_and_releases[\\x00]', 'tests/safebox/gate/test_conn.py::test_eof_at_every_frame_phase_closes_and_releases[\\x00\\x00\\x00\\x10abc]', 'tests/safebox/gate/test_conn.py::test_deadline_starts_at_first_prefix_byte_and_never_resets_for_body', 'tests/safebox/gate/test_conn.py::test_allowed_noncore_peer_cannot_use_write_and_reads_zero_bytes', 'tests/safebox/gate/test_conn.py::test_invalid_body_closes_native_connection_and_releases_slot', 'tests/safebox/gate/test_conn.py::test_exact_64kib_body_is_accepted_without_raising_the_cap', 'tests/safebox/gate/test_conn.py::test_idle_wait_before_first_byte_does_not_spend_frame_deadline', 'tests/safebox/gate/test_conn.py::test_rewinding_or_exactly_expired_clock_refuses_and_releases[values0]', 'tests/safebox/gate/test_conn.py::test_rewinding_or_exactly_expired_clock_refuses_and_releases[values1]', 'tests/safebox/gate/test_admission.py::test_fixture_protocol_has_no_uid_path_or_resource_escape', 'tests/safebox/gate/test_admission.py::test_fixture_protocol_refuses_unknown_commands_and_arbitrary_programs', 'tests/safebox/gate/test_admission.py::test_live_broker_rejects_a_filesystem_target_without_a_sender', 'tests/safebox/gate/test_admission.py::test_forked_pytest_worker_finds_broker_and_cannot_regain_root', 'tests/safebox/gate/test_admission.py::test_fixture_caps_live_senders_at_sixteen_and_cleans_every_one', 'tests/safebox/gate/test_admission.py::test_fixture_protocol_accepts_the_exact_public_data_plan', 'tests/unit/scaffold/test_linux_gate.py::test_a_leg_gets_an_ext4_basetemp_volume_and_its_own_hypothesis_volume', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_preserves_every_original_spec_field_except_bootstrap', 'tests/unit/scaffold/test_linux_gate.py::test_uid_fixture_leaves_tools_at_original_uid_and_command', 'tests/unit/scaffold/test_linux_gate.py::test_a_container_is_removed_initialised_never_pulled_offline_uid_1000_and_bounded', 'tests/unit/scaffold/test_linux_gate.py::test_the_tools_container_uses_the_shared_cache_volume', 'tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256']
FAILED32=['tests/safebox/gate/test_admission.py::test_actual_kernel_uid_pid_and_admission_reads_zero_bytes', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1000]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1004]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1005]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1006]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1131]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1139]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1201]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1206]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1210]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1214]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1221]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[1226]', 'tests/safebox/gate/test_admission.py::test_unlisted_kernel_uid_is_closed_before_any_read[65534]', 'tests/safebox/gate/test_admission.py::test_core_quota_refuses_before_read_and_release_allows_next_connection', 'tests/safebox/gate/test_admission.py::test_twelve_actual_connections_and_independent_total_quota_guard', 'tests/safebox/gate/test_admission.py::test_context_error_releases_exactly_one_slot[RuntimeError]', 'tests/safebox/gate/test_admission.py::test_context_error_releases_exactly_one_slot[CancelledError]', 'tests/safebox/gate/test_conn.py::test_split_prefix_and_two_frames_never_prefetch_the_next_frame', 'tests/safebox/gate/test_conn.py::test_oversize_prefix_refuses_before_reading_or_allocating_body[0]', 'tests/safebox/gate/test_conn.py::test_oversize_prefix_refuses_before_reading_or_allocating_body[65537]', 'tests/safebox/gate/test_conn.py::test_oversize_prefix_refuses_before_reading_or_allocating_body[4294967295]', 'tests/safebox/gate/test_conn.py::test_eof_at_every_frame_phase_closes_and_releases[]', 'tests/safebox/gate/test_conn.py::test_eof_at_every_frame_phase_closes_and_releases[\\x00]', 'tests/safebox/gate/test_conn.py::test_eof_at_every_frame_phase_closes_and_releases[\\x00\\x00\\x00\\x10abc]', 'tests/safebox/gate/test_conn.py::test_deadline_starts_at_first_prefix_byte_and_never_resets_for_body', 'tests/safebox/gate/test_conn.py::test_allowed_noncore_peer_cannot_use_write_and_reads_zero_bytes', 'tests/safebox/gate/test_conn.py::test_invalid_body_closes_native_connection_and_releases_slot', 'tests/safebox/gate/test_conn.py::test_exact_64kib_body_is_accepted_without_raising_the_cap', 'tests/safebox/gate/test_conn.py::test_idle_wait_before_first_byte_does_not_spend_frame_deadline', 'tests/safebox/gate/test_conn.py::test_rewinding_or_exactly_expired_clock_refuses_and_releases[values0]', 'tests/safebox/gate/test_conn.py::test_rewinding_or_exactly_expired_clock_refuses_and_releases[values1]']
NEW_FIXTURE_FUNCTIONS=['test_fixture_protocol_has_no_uid_path_or_resource_escape', 'test_fixture_protocol_refuses_unknown_commands_and_arbitrary_programs', 'test_live_broker_rejects_a_filesystem_target_without_a_sender', 'test_forked_pytest_worker_finds_broker_and_cannot_regain_root', 'test_fixture_caps_live_senders_at_sixteen_and_cleans_every_one', 'test_fixture_protocol_accepts_the_exact_public_data_plan']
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
 file,_,suffix=name.partition('::');require((SOURCE/file).is_file(),'unknown selected file');tree=ast.parse((SOURCE/file).read_text(encoding='utf-8'));require(any(isinstance(n,ast.FunctionDef)and n.name==suffix.split('[',1)[0]for n in tree.body),'unknown selected function')
record={'status':'RUNNING','source_head':HEAD,'source_files':1523,'source_zip_sha256':ZIP,'source_manifest_sha256':MANIFEST,'adapter_sha256':control_sha,'image':{'tag':TAG,'id':IMAGE},'selection':SELECTION,'native':[],'full_SI5_P6_acceptance':False,'acceptance_exit':1}
write(HERE/'qualified.json',record)
code=1
try:
 for kind in ['tools','A']:
  identity();label='P6-SI5-UID-FIXTURE-'+kind+'-20261028';log=HERE/(kind+'.log')
  if kind=='tools':container=g.tools_spec(IMAGE,label,g.TOOL_STEPS);timeout=g.TOOLS_TIMEOUT_S
  else:
   container=g.leg_spec(IMAGE,label,kind,['-c','pyproject.toml',*SELECTION,'--junitxml=/si5-evidence/'+kind+'.xml'])
   container=dataclasses.replace(container,mounts=(*container.mounts,g.Mount(target='/si5-evidence',source=str(HERE),kind='bind')))
   timeout=g.PYTEST_TIMEOUT_S
  require(not container.network,'native network must be disabled')
  outcome=g.run_container(container,log,timeout,echo=False)
  raw=dataclasses.asdict(outcome);write(HERE/(kind+'-raw.json'),raw)
  require(not outcome.timed_out and outcome.exit_code==0 and outcome.result is not None,'native failed or incomplete:'+kind)
  result=outcome.result;steps=result['steps'];expected={'snapshot','install',*g.TOOL_STEPS}if kind=='tools'else{'snapshot','install','pytest-'+kind}
  require(set(steps)==expected and all(x['exit']==0 for x in steps.values()),'required official steps incomplete')
  require(not g.single_findings(steps),'official judge findings:'+kind)
  require(result['python']=='3.14.8'and result['machine']=='x86_64','runtime differs')
  require(steps['snapshot']['files']==1523 and steps['snapshot']['skipped']==0,'snapshot differs')
  entry={'kind':kind,'exit':0,'python':result['python'],'machine':result['machine'],'steps':list(steps),'log_sha256':sha(log.read_bytes()),'raw_sha256':sha((HERE/(kind+'-raw.json')).read_bytes())}
  if kind!='tools':
   report=steps['pytest-'+kind]['report'];require(report['deselected']==0 and not report['skips']and not report['failures'],'not all cases ran')
   cases=ET.parse(HERE/(kind+'.xml')).findall('.//testcase');ids=[(x.attrib['classname'],x.attrib['name'])for x in cases]
   require(len(ids)==len(set(ids))and all(not any(child.tag in {'failure','error','skipped'}for child in x)for x in cases),'JUnit duplicate or nonpass case')
   require(report['outcomes']=={'passed':len(cases)},'official/JUnit outcome parity differs')
   new_ids=[x for x in ids if x[0].startswith('tests.safebox.gate.')]
   canonical={c.replace('.','/')+'.py::'+n for c,n in ids}
   require(len(cases)==57 and len(new_ids)==49 and set(FAILED32)<=canonical,'failed32/new17/affected8 actual scope incomplete')
   observed_new={(c,n.split('[',1)[0])for c,n in new_ids if n.split('[',1)[0]in NEW_FIXTURE_FUNCTIONS}
   require(observed_new=={('tests.safebox.gate.test_admission',n)for n in NEW_FIXTURE_FUNCTIONS},'new fixture controls incomplete')
   entry.update(passed=len(cases),new_passed=len(new_ids),affected_passed=len(cases)-len(new_ids),junit_sha256=sha((HERE/(kind+'.xml')).read_bytes()))
  identity();require(g._image_id(TAG)==IMAGE,'image drift after native');entry['full_source_ZIP_adapter_image_before_after_exact']=True
  record['native'].append(entry);write(HERE/'qualified.json',record);print(json.dumps(entry),flush=True)
 record['status']='QUALIFIED_UID_FIXTURE_FAILED32_NEW17_AFFECTED8_AND_TOOLS_PENDING_B_ARM_REVIEW';code=0
except BaseException as error:
 record.update(status='RED_OR_UNQUALIFIED',failure_type=type(error).__name__,failure=str(error));(HERE/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
finally:
 try:identity();require(g._image_id(TAG)==IMAGE,'final image drift');record['all_source_ZIP_adapter_image_final_exact']=True
 except BaseException as error:record.update(status='RED_OR_UNQUALIFIED',identity_failure=str(error));code=1
 record['acceptance_exit']=code;write(HERE/'qualified.json',record)
print(json.dumps(record),flush=True)
raise SystemExit(code)
