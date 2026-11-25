import json,subprocess
from pathlib import Path
A=Path(__file__).resolve().parent;W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-p5-final-union-01a20b61')
P=json.loads((A/'current-main-preview/PREVIEW.json').read_text())
def git(*args):return subprocess.run(['git','-C',str(W),*args],capture_output=True)
assert git('rev-parse','HEAD').stdout.decode().strip()==P['head']
assert not git('status','--porcelain').stdout.strip()
assert json.loads((A/'MAIN-CLAIM-SYNC.json').read_text())['terminal'] is True
r=git('merge','--no-ff','--no-commit',P['current_main'])
(A/'current-main-actual.stdout.txt').write_bytes(r.stdout);(A/'current-main-actual.stderr.txt').write_bytes(r.stderr)
assert r.returncode==1
c=git('diff','--name-only','--diff-filter=U').stdout.decode().splitlines()
assert c==P['conflicts'],c
(A/'current-main-actual-stages.txt').write_bytes(git('ls-files','-u').stdout)
(A/'CURRENT-MAIN-ACTUAL-MERGE.json').write_text(json.dumps({'head':P['head'],'main':P['current_main'],'conflicts':c,'foreign_source_conflicts':[],'exit':r.returncode,'owner11_overlay':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'actual_current_main_merge':True,'conflicts':c,'foreign_source_conflicts':0}))
