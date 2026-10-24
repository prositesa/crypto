from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-phase4-integration'
base=root/'.cache/continuation-20261024'
manifest=json.loads((base/'linux-archives/P4-CLOSE-97E/manifest.json').read_text(encoding='utf-8'))
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
assert git(tree,'branch','--show-current')=='codex/phase4-integration'
assert git(tree,'rev-parse','HEAD')=='3bc1572ba05ef020090270cdf0a56e8a3e15bf76'
assert not git(tree,'status','--porcelain=v1')
canonical=git(root,'rev-parse','HEAD')
assert canonical=='ad9cf22be8dd7f9da2bd3b99d78d613756e2eb49'
assert not git(root,'status','--porcelain=v1')
merge_base=git(root,'merge-base',canonical,'codex/phase4-integration')
assert set(git(root,'diff','--name-only',merge_base,canonical).splitlines())=={'docs/HANDOFF.md','docs/spec/readme-answers.md'}
allowed={'docs/HANDOFF.md','docs/spec/readme-answers.md','docs/evidence/phase-4/report.md'}
for name,digest in manifest['files'].items():
 if name not in allowed:assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest,name
r=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit',canonical],cwd=tree)
print(json.dumps({'merge_exit':r.returncode,'canonical':canonical,'unmerged':git(tree,'diff','--name-only','--diff-filter=U').splitlines(),'status':git(tree,'status','--short')}),flush=True)
if r.returncode:raise SystemExit(r.returncode)
for name,digest in manifest['files'].items():
 if name not in allowed:assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest,name
assert set(git(tree,'diff','--name-only','HEAD').splitlines())<={'docs/HANDOFF.md','docs/spec/readme-answers.md'}
out=base/'phase4-acceptance-97e'
out.mkdir(exist_ok=True)
with (out/'docs-merge-preparation.json').open('x',encoding='utf-8') as f:json.dump({'canonical':canonical,'tested_head':manifest['head'],'uncommitted_merge':True,'nondoc_files_unchanged':len(manifest['files'])-len(allowed),'phase_acceptance':False},f,indent=2)
print('Non-document source remains exactly 97e; candidate report is next.',flush=True)
