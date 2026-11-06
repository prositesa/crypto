from pathlib import Path
import ast,hashlib,json,os,stat,subprocess,sys,zipfile,time
BASE=Path(__file__).parent.parent
FROZEN=BASE/'ordinary-first-red5-diagnosis/frozen'
OUT=BASE/'failed5-da998'
W=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-private-vault-migration-source')
HEAD='da998b45d734918cdb74ba72f49fe70e31fb90d0'
READY='28ac5703b333bd57efec0e404683a6d6c1fb6b6e026ef3dcf6408b7c695a3277'
FREEZE='9cc6ce2b44ad9014428f2c7e8e6eb982a624b0afcee241ac4b036fdff87f19c4'
ZIP='a72ab2decba87d402d22096fa618224989dedf1fda2ba53f9634a7ed588141aa'
LABEL='P6-PRIVATE-SOURCE-FAILED5-DA998-X86'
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
selectors=[]
assert sha(BASE/'ordinary-first-red5-diagnosis/FAILED5_SELECTORS.txt')=='cf1abda1c284c674a340fa16d13522de029c0323b77a93ddecec6c8aaed8b947'
selectors=(BASE/'ordinary-first-red5-diagnosis/FAILED5_SELECTORS.txt').read_text(encoding='utf-8').splitlines()
assert len(selectors)==len(set(selectors));count=0
for selector in selectors:
 filename,name=selector.split('::');parameter=None
 if '[' in name:name,parameter=name.removesuffix(']').split('[',1)
 tree=ast.parse((source/filename).read_text(encoding='utf-8'));node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name);cases=1;values=[]
 for dec in node.decorator_list:
  if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
   names=ast.literal_eval(dec.args[0]);names=names.split(',') if isinstance(names,str) else names;assert 'request' not in [v.strip() for v in names];assert isinstance(dec.args[1],(ast.List,ast.Tuple));cases*=len(dec.args[1].elts);values.extend(n.value for n in dec.args[1].elts if isinstance(n,ast.Constant))
 if parameter:assert parameter=='retire' and parameter in values;cases=1
 count+=cases
assert count==5,count
outer_head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',HEAD,outer_head).decode().splitlines()==['docs/HANDOFF.md']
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
 return errors
before=identity();assert not before,before
command=['C:/Python314/python.exe','-I','-B',str(source/'scripts/linux_gate.py'),'pytest','--leg','A','--label',LABEL,'--',*selectors]
plan={'source_head':HEAD,'outer_docs_only_head':outer_head,'command':command,'literal_cases':5,'previous_failed':5,'retained_not_replayed':55,'projection':'minimal .git/HEAD exact actualGit SHA; extra non-Git metadata excluded by original snapshot','image_before':image_before,'source_zip':ZIP,'before':before,'no_Root_privileged_execution':True};(OUT/'PLAN.json').write_bytes((json.dumps(plan,indent=2)+'\n').encode())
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
 qualified=failure is None and returned==0 and not check_errors and checks.get('source')==[] and checks.get('image')==image_before and checks.get('containers')=='' and summary is not None and summary.get('verdict')=='GREEN' and passed==5 and not skips
 result={'source_head':HEAD,'outer_docs_only_head':outer_head,'exit':returned,'failure_type':None if failure is None else type(failure).__name__,'checks':checks,'check_errors':check_errors,'summary_path':str(summaries[0]) if len(summaries)==1 else None,'passed':passed,'skips':skips,'qualified':qualified,'duration_seconds':time.time()-started,'log_sha256':sha(OUT/'run.log'),'scope':'ordinary native x86 DATA/FileVault/process only; no Root3/private migration/factory/router/deployment/phase acceptance','phase_accepted':False};(OUT/'RESULT.json').write_bytes((json.dumps(result,indent=2)+'\n').encode());print(json.dumps(result),flush=True)
if failure is not None:raise failure
raise SystemExit(0 if qualified else 1)
