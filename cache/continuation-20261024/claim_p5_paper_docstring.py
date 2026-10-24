from pathlib import Path
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-p5-e0-guardrails'
def git(place,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: narrow E0 plan dependency claim.
  ROOT owns src/trader/adapters/paper/__init__.py DOCSTRING ONLY on existing E0 branch;
  apply P5 PLAN C07: PaperVenue v1 Phase5/internal validation, Phase13 calibrated realism,
  remove void SHADOW wording. No class, imports, grant or runtime behavior. kr4_review keeps
  its nine guardrail paths; no concurrent edit. Preserve original six-line preimage in Git.
  This reownership is an explicit plan change, not a new completed product or E0 acceptance.
'''
heads={}
for place,branch in [(tree,'codex/p5-e0-guardrails'),(root,'claude/project-status-remaining-dd262f')]:
 assert git(place,'branch','--show-current')==branch
 assert not git(place,'diff','--cached','--name-only')
 assert 'docs/HANDOFF.md' not in git(place,'diff','--name-only').splitlines()
 p=place/'docs/HANDOFF.md'
 before=p.read_text(encoding='utf-8')
 assert 'narrow E0 plan dependency claim.' not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert git(place,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim planned PaperVenue package reownership for E0'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
out=root/'.cache/continuation-20261024/phase5-continuation/e0-paper-docstring-claim.json'
with out.open('x',encoding='utf-8') as f:json.dump({'heads':heads,'owner':'ROOT','path':'src/trader/adapters/paper/__init__.py','scope':'DOCSTRING_ONLY_C07','release':'WAIT_SUCCESSFUL_SYNC'},f,indent=2)
print(json.dumps(heads),flush=True)
