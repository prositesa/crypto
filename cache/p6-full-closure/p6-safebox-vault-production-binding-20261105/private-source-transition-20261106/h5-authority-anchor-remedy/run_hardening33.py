from pathlib import Path
import ast,hashlib,json,os,stat,subprocess,sys,zipfile,time
BASE=Path(__file__).parent.parent
FROZEN=BASE/'h5-authority-anchor-remedy/frozen'
OUT=BASE/'hardening33-8364'
W=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-private-vault-migration-source')
HEAD='8364e47accd69877e64e6f1d377309c40947a287'
READY='81db20907fc6196a6dfeab5b6c52bf6e4086149bc77e725db2fafff6d222de3e'
FREEZE='5ffa495000470e8716c3beee9217f0c7b5e9609fdaba8428ff119bb5f173d9f2'
ZIP='f7f0675022cb2af5a5676531a998432360ce92dcb6d68fd7d2f14263a4106af7'
LABEL='P6-PRIVATE-SOURCE-CURRENT-H1-H5-8364-X86'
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
selector_file=BASE/'h5-authority-anchor-remedy/HARDENING33_SELECTORS.txt'
assert sha(selector_file)=='be81296e61ba6e763be916bc9b03089e607adf89902d0de27c42e854041e6242'
selectors=selector_file.read_text(encoding='utf-8').splitlines()
assert len(selectors)==len(set(selectors))==33
for rel in selectors:
 assert rel.startswith('tests/hardening/') and Path(rel).name.startswith('test_') and rel.endswith('.py')
 tree=ast.parse((source/rel).read_text(encoding='utf-8'))
 assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in ast.walk(tree))
 for node in ast.walk(tree):
  if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
   names=ast.literal_eval(node.args[0]);names=names.split(',') if isinstance(names,str) else names
   assert 'request' not in [n.strip() for n in names]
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
command=['C:/Python314/python.exe','-I','-B',str(source/'scripts/linux_gate.py'),'pytest','--leg','A','--label',LABEL,'--',*selectors]
plan={'source_head':HEAD,'outer_docs_only_head':outer_head,'command':command,'literal_files':33,'dynamic_case_count':'UNRUN; actual pytest count only','includes_exact_CF02_CF03_mutation_rounds':True,'projection':'minimal .git/HEAD exact actualGit SHA; extra non-Git metadata excluded by original snapshot','image_before':image_before,'source_zip':ZIP,'before':before,'no_Root_privileged_execution':True};(OUT/'PLAN.json').write_bytes((json.dumps(plan,indent=2)+'\n').encode())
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
 qualified=failure is None and returned==0 and not check_errors and checks.get('source')==[] and checks.get('image')==image_before and checks.get('containers')=='' and summary is not None and summary.get('verdict')=='GREEN' and isinstance(passed,int) and passed>0 and report.get("deselected",0)==0 and not report.get("failures") and not skips
 result={'source_head':HEAD,'outer_docs_only_head':outer_head,'exit':returned,'failure_type':None if failure is None else type(failure).__name__,'checks':checks,'check_errors':check_errors,'summary_path':str(summaries[0]) if len(summaries)==1 else None,'passed':passed,'skips':skips,'qualified':qualified,'duration_seconds':time.time()-started,'log_sha256':sha(OUT/'run.log'),'scope':'Current H1-H5 actual native round on inherited assembly; no full gate/parent/deployment/phase acceptance','phase_accepted':False};(OUT/'RESULT.json').write_bytes((json.dumps(result,indent=2)+'\n').encode());print(json.dumps(result),flush=True)
if failure is not None:raise failure
raise SystemExit(0 if qualified else 1)
