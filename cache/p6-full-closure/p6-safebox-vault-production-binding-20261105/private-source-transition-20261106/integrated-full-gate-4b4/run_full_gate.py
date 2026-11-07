from pathlib import Path
import ast,hashlib,json,os,stat,subprocess,sys,zipfile,time
BASE=Path(__file__).parent.parent
FROZEN=BASE/'integrated-full-gate-4b4/frozen'
OUT=BASE/'full4b4'
W=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-private-vault-migration-source')
HEAD='4b4ca48c9195d0d222a80e2f6b122bfce725fbd8'
READY='683f75b7f1b6cd38c3b8b1d0a3fb1d45b6dbe0dc10783f959c8ac44bc5da4187'
FREEZE='2fe1ab8d2c37add297042e7d586ce914a7903a9a2dea61ed918a8a37e16f89ea'
ZIP='2515b4c36298bd6419114464bc49d621a4500721e94d436a0562d058d3d75568'
LABEL='P6-PRIVATE-SOURCE-INTEGRATED-FULL-4B4-X86'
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
# Full gate uses the unchanged runner's complete Tools/A/B scope, no selected nodes.
outer_head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',HEAD,outer_head).decode().splitlines() in ([],['docs/HANDOFF.md'])
index=Path(git('rev-parse','--git-path','index').decode().strip()).resolve();index_before=index.read_bytes();entries_before=git('ls-files','--stage','-z');(OUT/'index.before.bin').write_bytes(index_before);(OUT/'index.entries.before').write_bytes(entries_before)
image='trader-linux-test:c4c2f8cdce5c';image_before=subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}']).decode().strip();assert image_before=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba';assert not inventory()
def identity():
 errors=[];observed=set()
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
outer_physical_before={rel:sha(W/rel) for rel in actual}
(OUT/'outer-physical.before.json').write_bytes((json.dumps(outer_physical_before,sort_keys=True)+'\n').encode())
before=identity();assert not before,before
command=['C:/Python314/python.exe','-I','-B',str(source/'scripts/linux_gate.py'),'gate','--label',LABEL]
plan={'source_head':HEAD,'outer_docs_only_head':outer_head,'command':command,'full_scope':'Original Tools plus complete A/B; three original parallel jobs; original6slots/4g/budgets/policy unchanged','projection':'minimal .git/HEAD exact actualGit SHA; extra non-Git metadata excluded by original snapshot','image_before':image_before,'source_zip':ZIP,'before':before,'phase_accepted':False}
(OUT/'PLAN.json').write_bytes((json.dumps(plan,indent=2)+'\n').encode())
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
 qualified=failure is None and returned==0 and not check_errors and checks.get('source')==[] and checks.get('image')==image_before and checks.get('containers')=='' and summary is not None and summary.get('verdict')=='GREEN'
 result={'source_head':HEAD,'outer_docs_only_head':outer_head,'exit':returned,'failure_type':None if failure is None else type(failure).__name__,'checks':checks,'check_errors':check_errors,'summary_path':str(summaries[0]) if len(summaries)==1 else None,'gate_verdict':None if summary is None else summary.get('verdict'),'counts':None if summary is None else summary.get('counts'),'findings':None if summary is None else summary.get('findings'),'qualified':qualified,'duration_seconds':time.time()-started,'log_sha256':sha(OUT/'run.log'),'scope':'Integrated full source regression gate only; no automatic parent/main merge, target/deployment/factory or phase acceptance','phase_accepted':False}
 (OUT/'RESULT.json').write_bytes((json.dumps(result,indent=2)+'\n').encode());print(json.dumps(result),flush=True)
if failure is not None:raise failure
raise SystemExit(0 if qualified else 1)
