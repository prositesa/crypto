"""Archive only the four registered continuation trees; reject stale HEAD or pins."""
from pathlib import Path
import sys,subprocess,json,hashlib,zipfile
ROOT=Path('C:/Users/NSDAA/CRYPTO').resolve()
PREFIX=Path('C:/Users/NSDAA/.codex/worktrees')
ALLOW={str(Path('C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO').resolve()):'codex/p5-e15-paper-venue'}
tree=Path(sys.argv[1]).resolve(); expected=sys.argv[2]; label=sys.argv[3]; request=Path(sys.argv[4])
assert str(tree) in ALLOW and label.replace('-','').isalnum()
assert request.resolve().is_relative_to(ROOT/'.cache/continuation-20261024')
def git(*args): return subprocess.check_output(['git',*args],cwd=tree,text=True).strip()
assert Path(git('rev-parse','--show-toplevel')).resolve()==tree
assert Path(git('rev-parse','--path-format=absolute','--git-common-dir')).resolve()==ROOT/'.git'
assert git('branch','--show-current')==ALLOW[str(tree)]
assert git('cat-file','-t',expected)=='commit'
subprocess.run(['git','merge-base','--is-ancestor',expected,'HEAD'],cwd=tree,check=True)
allowed_live={'docs/HANDOFF.md','tests/unit/risk/test_paper_native_inputs.py','tests/unit/risk/test_paper_native_context.py'}
changed=set(git('diff','--name-only',expected,'--').splitlines())
changed.update(git('ls-files','--others','--exclude-standard').splitlines())
assert changed <= allowed_live, sorted(changed - allowed_live)
pins=json.loads(request.read_text(encoding='utf-8'))
for name,sha in pins.items():
 assert not Path(name).is_absolute() and '..' not in Path(name).parts
 assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==sha, name
 assert hashlib.sha256(subprocess.check_output(['git','show',expected+':'+name],cwd=tree)).hexdigest()==sha,name
out=ROOT/'.cache/continuation-20261024/linux-archives'/label
assert not out.exists(); out.mkdir(parents=True)
archive=out/'source.zip'; subprocess.run(['git','archive','--format=zip','--output='+str(archive),expected],cwd=tree,check=True)
source=out/'source'; source.mkdir(); allpins={}
with zipfile.ZipFile(archive) as z:
 for item in z.infolist():
  name=item.filename
  assert not name.startswith('/') and '..' not in Path(name).parts
  target=source/name
  if item.is_dir(): target.mkdir(parents=True,exist_ok=True)
  else:
   target.parent.mkdir(parents=True,exist_ok=True); data=z.read(item); target.write_bytes(data); allpins[name]=hashlib.sha256(data).hexdigest()
assert all(allpins[n]==h for n,h in pins.items())
record={'head':expected,'files':allpins,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'original_worktree':str(tree),'qualified_owned_pins':pins}
(out/'manifest.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps({'head':expected,'files':len(allpins),'archive_sha256':record['archive_sha256'],'out':str(out)}),flush=True)
