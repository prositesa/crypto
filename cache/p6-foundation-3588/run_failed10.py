from pathlib import Path
import ast,hashlib,json,os,stat,subprocess,sys,zipfile,time
BASE=Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-foundation-3588')
FROZEN=BASE
OUT=BASE/'failed10'
W=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-private-vault-migration-source')
HEAD='35881adbfa05447974dccfcabb15b5b5491cce67'
READY='2a341a11ad7cf0ad448a0746d0717a7984c8bdb9ed55d7528de3cbc874bfad19'
FREEZE='265397c46e302dba13f68f0b3226667b415dbf9f06bcf2b68d1e13982086ba55'
ZIP='5606baa3c2941a455cf188a63d288c3d4d701c5eb299185fe5c033f2e08497dd'
LABEL='P6-CURRENT-FOUNDATION-FAILED-CHANGED10-3588-X86'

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
selectors=['tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8', 'tests/unit/deploy/test_image_context.py::test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels', 'tests/unit/deploy/test_safebox_proc_metadata.py::test_actual_native_public_boot_is_not_root_or_import_authority', 'tests/unit/deploy/test_safebox_proc_metadata.py::test_observed_public_owner_mapping_is_not_a_fixed_root_uid', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_role_proc_record_refuses_malformed_data']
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
plan={'source_head':HEAD,'outer_docs_only_head':outer_head,'command':command,'literal_cases':10,'old_native27_metadata15_ordinary20_hardening1320_not_replayed':True,'projection':'minimal .git/HEAD exact actualGit SHA; extra non-Git metadata excluded by original snapshot','image_before':image_before,'source_zip':ZIP,'before':before,'no_Root_privileged_execution':True};(OUT/'PLAN.json').write_bytes((json.dumps(plan,indent=2)+'\n').encode())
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
 qualified=failure is None and returned==0 and not check_errors and checks.get('source')==[] and checks.get('image')==image_before and checks.get('containers')=='' and summary is not None and summary.get('verdict')=='GREEN' and passed==10 and report.get("deselected",0)==0 and not report.get("failures") and not skips
 result={'source_head':HEAD,'outer_docs_only_head':outer_head,'exit':returned,'failure_type':None if failure is None else type(failure).__name__,'checks':checks,'check_errors':check_errors,'summary_path':str(summaries[0]) if len(summaries)==1 else None,'passed':passed,'skips':skips,'qualified':qualified,'duration_seconds':time.time()-started,'log_sha256':sha(OUT/'run.log'),'scope':'Failed2 plus changed proc3/census5 only; no whole architecture/full gate/parent/deployment/phase acceptance','phase_accepted':False};(OUT/'RESULT.json').write_bytes((json.dumps(result,indent=2)+'\n').encode());print(json.dumps(result),flush=True)
if failure is not None:raise failure
raise SystemExit(0 if qualified else 1)
