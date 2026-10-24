from pathlib import Path
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
def git(where,*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=where,text=True,encoding='utf-8').strip()
records=[]
for tree,branch in [(root/'.claude/worktrees/codex-phase4-integration','codex/phase4-integration'),(root,'claude/project-status-remaining-dd262f')]:
    assert git(tree,'branch','--show-current')==branch and not git(tree,'status','--porcelain=v1')
    path=tree/'docs/HANDOFF.md';text=path.read_text(encoding='utf-8')
    title='R12 public boundary repair CLAIM BEFORE EDIT'
    assert title not in text
    marker=next(line for line in text.splitlines() if line.startswith('## Now ('))+'\n'
    block='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: R12 public boundary repair CLAIM BEFORE EDIT.
  Exclusive PR9 paths: src/trader/admin/ctl/risk_wiring.py,
  tests/unit/ctl/test_risk_command.py, tests/unit/ctl/risk_support.py. Original public
  checkEXIT4 ValueError remains unresolved; diagnostic actual MarketRestError confirms a
  separate declared-public-read boundary failure. Correct optional reads to remain missing
  for genuine native dry_run refusals, and skip depth on nontrading records. No synthesized
  verdict, timestamp, success, weight or exit3; no-verdict/internal faults remain4.
  Existing 299 focused cases retained. First reproduce new concrete boundaries, then minimal
  fixes/affected checks, independent review and one current-source public command.
  KR12 agent's13 paths are disjoint; no main merge or router/LIVE authorization inferred.
'''
    text=text.replace(marker,marker+block,1)
    old=next(line for line in text.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
    row='| P4 R12 public boundary repair | win-naji; Codex01a16a93 ROOT / kr4_review; PR9 | CLAIMED risk_wiring.py + tests/unit/ctl/test_risk_command.py/risk_support.py only. PubliccheckEXIT4; concrete declared-read/nontrading-depth boundaries. Real native verdict required; no generic catch/exit relaxation. |'
    text=text.replace(old,old+'\n'+row,1)
    path.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
    assert git(tree,'diff','--cached','--name-only')=='docs/HANDOFF.md'
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim actual public risk-check boundary repair'],cwd=tree,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
    records.append({'branch':branch,'head':git(tree,'rev-parse','HEAD')})
(root/'.cache/continuation-20261024/r12-public-smoke/repair-claim.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
