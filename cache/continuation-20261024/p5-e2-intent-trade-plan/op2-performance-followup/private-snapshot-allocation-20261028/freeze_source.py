"""Scoped read-only Git archive of the exact reviewed P5 private-snapshot source."""
from pathlib import Path
import sys,subprocess,json,hashlib,zipfile,os
ROOT=Path('C:/Users/NSDAA/CRYPTO').resolve()
PREFIX=Path('C:/Users/NSDAA/.codex/worktrees')
ALLOW={str(Path('C:/Users/NSDAA/.codex/worktrees/p5-e2-cold-fixtures/CRYPTO').resolve()):'codex/p5-e2-cold-fixtures'}
tree=Path(sys.argv[1]).resolve(); expected=sys.argv[2]; label=sys.argv[3]; request=Path(sys.argv[4])
assert str(tree) in ALLOW and label == 'P5-E2-PRIVATE-SNAPSHOT-ALLOCATION-SOURCE-20261028'
assert expected == '3b13f7be9db898dde5c4efc4bc596c92f260a693'
assert request.resolve() == Path(__file__).resolve().parent/'owned-pins.json'
assert request.resolve().is_relative_to(ROOT/'.cache/continuation-20261024')
GIT_ENV={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args): return subprocess.check_output(['git',*args],cwd=tree,text=True,env=GIT_ENV).strip()
assert Path(git('rev-parse','--show-toplevel')).resolve()==tree
assert Path(git('rev-parse','--path-format=absolute','--git-common-dir')).resolve()==ROOT/'.git'
assert git('branch','--show-current')==ALLOW[str(tree)]
assert git('rev-parse','HEAD')==expected and not git('status','--porcelain','--untracked-files=no')
pins=json.loads(request.read_text(encoding='utf-8'))
for name,sha in pins.items():
 assert not Path(name).is_absolute() and '..' not in Path(name).parts
 assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==sha, name
 assert hashlib.sha256(subprocess.check_output(['git','show',expected+':'+name],cwd=tree,env=GIT_ENV)).hexdigest()==sha,name
out=ROOT/'.cache/continuation-20261024/linux-archives'/label
assert not out.exists(); out.mkdir(parents=True)
archive=out/'source.zip'; subprocess.run(['git','archive','--format=zip','--output='+str(archive),expected],cwd=tree,check=True,env=GIT_ENV)
source=out/'source'; source.mkdir(); allpins={}
with zipfile.ZipFile(archive) as z:
 for item in z.infolist():
  name=item.filename
  assert not name.startswith('/') and '..' not in Path(name).parts
  target=source/name
  if item.is_dir(): target.mkdir(parents=True,exist_ok=True)
  else:
   target.parent.mkdir(parents=True,exist_ok=True); data=z.read(item); target.write_bytes(data); allpins[name]=hashlib.sha256(data).hexdigest()
assert len(allpins)==1579
assert all(allpins[n]==h for n,h in pins.items())
assert git('rev-parse','HEAD')==expected and not git('status','--porcelain','--untracked-files=no')
for name,digest in allpins.items():
 assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest, 'worktree drift after freeze: '+name
 assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest, 'archive extraction drift: '+name
record={'head':expected,'files':allpins,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'original_worktree':str(tree),'qualified_owned_pins':pins,'source_and_worktree_before_after_held':True,'freezer_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'shared_freezer_pattern_sha256':'357e8217cc91e966e424db59b7b28c3a48a7580bbcc5c49b01463bdd83fd5873'}
(out/'manifest.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps({'head':expected,'files':len(allpins),'archive_sha256':record['archive_sha256'],'out':str(out)}),flush=True)
