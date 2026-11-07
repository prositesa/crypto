from pathlib import Path
import ast,hashlib,json,os,stat,subprocess,sys,zipfile,time
BASE=Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-foundation-2b46')
FROZEN=BASE
OUT=BASE/'affected24'
W=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-private-vault-migration-source')
HEAD='2b46f7642703b12dc522384efe35a4d1cae73207'
READY='942b1b851085269944f41c08f3af86830836164fd4cf4eeb57526cf6988396bc'
FREEZE='ce2739e4037fe757af3059d658f372b054bbf120866d3cd8fefd8d6f14c14c53'
ZIP='387f40bca1fcdc7e228c9767655a602b4943ba4b1adb44426de20ef6cd7ef635'
LABEL='P6-CURRENT-FOUNDATION-AFFECTED24-2B46-X86'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git','--no-optional-locks',*args],cwd=W)
def inventory():return subprocess.check_output(['docker','ps','-a','--filter','label=trader.linux-gate.label='+LABEL,'--format','{{.ID}} {{.State}}']).decode().strip()
assert sha(FROZEN/'SOURCE_READY.json')==READY and sha(FROZEN/'FREEZE.json')==FREEZE and sha(FROZEN/'source.zip')==ZIP
f=json.loads((FROZEN/'FREEZE.json').read_text(encoding='utf-8'));assert f['head']==HEAD
actual={}
for row in git('ls-tree','-r','-z',HEAD).split(b'\0'):
 if row:
  info,name=row.split(b'\t',1);mode,kind,oid=info.decode().split();assert kind=='blob' and mode in {'100644','100755'};actual[name.decode()]=oid
assert actual==f['git_blob_oids'] and set(actual)==set(f['manifest'])
OUT.mkdir(exist_ok=False);source=OUT/'source';source.mkdir()
with zipfile.ZipFile(FROZEN/'source.zip') as archive:
 names=archive.namelist();assert len(names)==len(set(names));assert {n for n in names if not n.endswith('/')}==set(actual)
 for name,oid in actual.items():
  data=archive.read(name);assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==oid;assert hashlib.sha256(data).hexdigest()==f['manifest'][name];p=source/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
(source/'.git').mkdir();(source/'.git/HEAD').write_bytes((HEAD+'\n').encode())
selectors=['tests/unit/deploy/test_image_channel_profile.py::test_data_normal_core_captures_policy_before_single_constructor_and_retires_after_serve', 'tests/unit/deploy/test_image_channel_profile.py::test_data_image_held_graphs_never_publish_transport_policy', 'tests/unit/deploy/test_image_channel_profile.py::test_data_policy_refusal_uses_one_maintenance_constructor_without_reusing_closed_keys', 'tests/unit/deploy/test_image_channel_profile.py::test_data_failed_native_constructor_still_retires_owned_publication', 'tests/unit/deploy/test_image_channel_profile.py::test_data_serve_and_policy_retirement_failures_both_survive', 'tests/unit/deploy/test_image_channel_profile.py::test_data_source_intent_holds_metadata_before_admission_and_keeps_real_binding', 'tests/unit/deploy/test_image_channel_profile.py::test_data_normal_source_and_metadata_share_one_constructor_and_independent_retirement', 'tests/unit/scaffold/test_hypothesis.py::test_a_bounded_run_past_its_limit_is_killed_with_every_process_it_started', 'tests/unit/scaffold/test_hypothesis.py::test_the_seeded_run_reports_a_failing_property', 'tests/unit/scaffold/test_hypothesis.py::test_the_seeded_run_keeps_properties_and_excludes_ordinary_and_external_tests', 'tests/architecture/test_source_text.py::test_no_code_file_holds_text_damaged_by_a_windows_code_page', 'tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module', 'tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8', 'tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files', 'tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256', 'tests/unit/deploy/test_image_context.py::test_pure_context_has_only_reviewed_router_and_exact_locked_arm_wheels', 'tests/unit/deploy/test_image_context.py::test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels', 'tests/unit/deploy/test_image_context.py::test_reordering_inputs_and_two_real_directory_copies_have_identical_bytes', 'tests/unit/deploy/test_safebox_bootstrap_context.py::test_every_package_byte_is_in_the_wheel_and_explicit_census_without_source_size_hiding', 'tests/unit/deploy/test_safebox_bootstrap_context.py::test_changed_source_changes_both_artifacts_and_nothing_outside_the_package_is_shipped']
outer_head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',HEAD,outer_head).decode().splitlines() in ([],['docs/HANDOFF.md'])
index=Path(git('rev-parse','--git-path','index').decode().strip()).resolve();index_before=index.read_bytes();entries_before=git('ls-files','--stage','-z');(OUT/'index.before.bin').write_bytes(index_before);(OUT/'index.entries.before').write_bytes(entries_before)
image='trader-linux-test:c4c2f8cdce5c';image_before=subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}']).decode().strip();assert image_before=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba';assert not inventory()
def identity():
 errors=[];observed=set()
 if 'caller_before' in globals() and sha(Path(__file__))!=caller_before:errors.append('caller')
 for p in source.rglob('*'):
  rel=p.relative_to(source).as_posix()
  # Original host runner writes only its declared output cache here. It is
  # excluded by the original inner snapshot PRUNED_DIRECTORIES, not an input.
  if rel=='.cache' or rel.startswith('.cache/'):continue
  info=p.lstat()
  if stat.S_ISLNK(info.st_mode):errors.append('symlink:'+rel)
  elif stat.S_ISREG(info.st_mode):
   observed.add(rel)
   if info.st_nlink!=1:errors.append('hardlink:'+rel)
  elif not stat.S_ISDIR(info.st_mode):errors.append('special:'+rel)
 if observed!=set(f['manifest'])|{'.git/HEAD'}:errors.append('exact-input-set')
 for rel,digest in f['manifest'].items():
  if sha(source/rel)!=digest:errors.append('source:'+rel)
 if (source/'.git/HEAD').read_bytes()!=(HEAD+'\n').encode():errors.append('projection')
 if sha(FROZEN/'source.zip')!=ZIP or sha(FROZEN/'FREEZE.json')!=FREEZE or sha(FROZEN/'SOURCE_READY.json')!=READY:errors.append('basis')
 if git('rev-parse','HEAD').decode().strip()!=outer_head or git('status','--porcelain'):errors.append('outer-head/status')
 if index.read_bytes()!=index_before:errors.append('raw-index')
 if git('ls-files','--stage','-z')!=entries_before:errors.append('index-entries')
 if 'outer_physical_before' in globals() and {rel:sha(W/rel) for rel in actual}!=outer_physical_before:errors.append('outer-ALLphysical')
 return errors
caller_before=sha(Path(__file__))
outer_physical_before={rel:sha(W/rel) for rel in actual}
(OUT/'outer-physical.before.json').write_bytes((json.dumps(outer_physical_before,sort_keys=True)+'\n').encode())
before=identity();assert not before,before
command=['C:/Python314/python.exe','-I','-B',str(source/'scripts/linux_gate.py'),'pytest','--leg','A','--label',LABEL,'--',*selectors]
plan={'source_head':HEAD,'outer_docs_only_head':outer_head,'command':command,'literal_cases':24,'old_native27_metadata15_ordinary20_hardening1320_not_replayed':True,'projection':'minimal .git/HEAD exact actualGit SHA; extra non-Git metadata excluded by original snapshot','image_before':image_before,'source_zip':ZIP,'before':before,'no_Root_privileged_execution':True};(OUT/'PLAN.json').write_bytes((json.dumps(plan,indent=2)+'\n').encode())
failure=None;returned=None;started=time.time()
try:
 with (OUT/'run.log').open('wb') as log:
  returned=subprocess.run(command,cwd=source,stdout=log,stderr=subprocess.STDOUT,env=os.environ|{'GIT_OPTIONAL_LOCKS':'0'}).returncode
except BaseException as error:failure=error
finally:
 checks={};check_errors=[]
 for name,callback in [('source',identity),('image',lambda:subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}']).decode().strip()),('containers',inventory)]:
  try:checks[name]=callback()
  except BaseException as error:check_errors.append({'check':name,'type':type(error).__name__})
 summaries=list((source/'.cache/linux-gate'/LABEL).glob('run-*/summary.json')) if (source/'.cache/linux-gate'/LABEL).exists() else []
 summary=json.loads(summaries[0].read_text(encoding='utf-8')) if len(summaries)==1 else None
 passed=None;skips=None
 if summary:
  report=summary.get('steps',{}).get('pytest-A',{}).get('report',{});passed=report.get('outcomes',{}).get('passed');skips=report.get('skips')
 qualified=failure is None and returned==0 and not check_errors and checks.get('source')==[] and checks.get('image')==image_before and checks.get('containers')=='' and summary is not None and summary.get('verdict')=='GREEN' and passed==24 and report.get("deselected",0)==0 and not report.get("failures") and not skips
 result={'source_head':HEAD,'outer_docs_only_head':outer_head,'exit':returned,'failure_type':None if failure is None else type(failure).__name__,'checks':checks,'check_errors':check_errors,'summary_path':str(summaries[0]) if len(summaries)==1 else None,'passed':passed,'skips':skips,'qualified':qualified,'duration_seconds':time.time()-started,'log_sha256':sha(OUT/'run.log'),'scope':'Current source affected24 only; no whole architecture/full gate/parent/deployment/phase acceptance','phase_accepted':False};(OUT/'RESULT.json').write_bytes((json.dumps(result,indent=2)+'\n').encode());print(json.dumps(result),flush=True)
if failure is not None:raise failure
raise SystemExit(0 if qualified else 1)
