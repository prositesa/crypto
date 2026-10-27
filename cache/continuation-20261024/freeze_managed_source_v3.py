"""Archive only the four registered continuation trees; reject stale HEAD or pins."""
from pathlib import Path
import sys,subprocess,json,hashlib,zipfile
ROOT=Path('C:/Users/NSDAA/CRYPTO').resolve()
PREFIX=Path('C:/Users/NSDAA/.codex/worktrees')
ALLOW={str((PREFIX/(name)/'CRYPTO').resolve()):branch for name,branch in [('p7-claude-provider','codex/p7-claude-provider'),('p8-gemini-provider','codex/p8-gemini-provider'),('p9-ensemble','codex/p9-ensemble'),('p10-opportunity','codex/p10-opportunity'),('p6-supervisor-runtime','codex/p6-supervisor-runtime'),('p11-position-management','codex/p11-position-management'),('p6-safebox-vault-recovery','codex/p6-safebox-vault-recovery'),('p6-si2-allowlist-recovery','codex/p6-si2-allowlist-recovery'),('p6-si4-signing-keys','codex/p6-si4-signing-keys')]}
tree=Path(sys.argv[1]).resolve(); expected=sys.argv[2]; label=sys.argv[3]; request=Path(sys.argv[4])
assert str(tree) in ALLOW and label.replace('-','').isalnum()
assert request.resolve().is_relative_to(ROOT/'.cache/continuation-20261024')
def git(*args): return subprocess.check_output(['git',*args],cwd=tree,text=True).strip()
assert Path(git('rev-parse','--show-toplevel')).resolve()==tree
assert Path(git('rev-parse','--path-format=absolute','--git-common-dir')).resolve()==ROOT/'.git'
assert git('branch','--show-current')==ALLOW[str(tree)]
assert git('rev-parse','HEAD')==expected and not git('status','--porcelain','--untracked-files=no')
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
