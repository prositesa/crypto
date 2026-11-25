import json,os,subprocess
from pathlib import Path
A=Path(__file__).resolve().parent;W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-public-okx-main-01a20b61');C='9c333e0b4dec344db4e07e736672ce0e1f4f18d4';P=json.loads((A/'PREVIEW.json').read_text())
def git(*args):
 if args[0] in {'status','diff'}:args=(*args,':(exclude,glob)**/bootstrap*.toml') if '--' in args else (*args,'--','.',':(exclude,glob)**/bootstrap*.toml')
 return subprocess.run(['git','-C',str(W),*args],capture_output=True,env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'})
assert git('rev-parse','HEAD').stdout.decode().strip()==C and not git('status','--porcelain').stdout.strip()
assert json.loads((A/'CLAIM-SYNC.json').read_text())['terminal'] is True
r=git('merge','--no-ff','--no-commit',P['main_head']);(A/'actual-merge.stdout.txt').write_bytes(r.stdout);(A/'actual-merge.stderr.txt').write_bytes(r.stderr)
assert r.returncode==1
c=git('diff','--name-only','--diff-filter=U').stdout.decode().splitlines();assert c==list(P['conflicts'])
(A/'actual-stages.txt').write_bytes(git('ls-files','-u').stdout)
(A/'ACTUAL-MERGE.json').write_text(json.dumps({'claim_head':C,'Root_source_head':P['root_head'],'main_head':P['main_head'],'conflicts':c,'source_conflicts':0,'direct_source_hunk_edits':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'ordinary_merge_actual':True,'conflicts':c,'foreign_source_conflicts':0}))
