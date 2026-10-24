from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-p5-e0-guardrails'
out=root/'.cache/continuation-20261024/phase5-continuation/E0/linter-seam-claim'
out.mkdir()
name='tests/architecture/rules/linter.py'
data=(tree/name).read_bytes()
(out/'linter.py.before').write_bytes(data)
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
block='''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: E0 repair extends exact ownership
  by ONE path tests/architecture/rules/linter.py. Native048321PASS/7FAIL established Grimp**
  one-or-more; exact optional-source customcontract in ownedexec_static replaces two failed
  futureleaf patterns, keeping original ForbiddenContract forbidden/indirect behavior and all
  seven BROKEN oracles. No productplaceholder or widerroot exception.
  The linter fixture seam may append PROJECT_ROOT AFTER fixture/src in childPYTHONPATH solely
  to load the actual pinned testpolicyplugin (never PROJECT_ROOT/src). Everyproducer root stays
  regular mirroredfixture first; add origin/graph controls in ownedtest_import_contracts.
  Also cover TRADEFACE parent__init__ correctly without admitting adapters or banning the exact
  allowedsys.servicecomposition. Native produceredge/origin proof required, not syntax alone.
  Prior9paths stay owned except releasedE0test_tripwires stays frozen7ed9d6a0; ROOTPaperdoconly.
  Original linter preimage pinned in cache; afterclaim+sync allow this exacttest-infrastructure
  seam, no lockbreak or timeoutoverride. OriginalRED/removalmutants0 are preserved.
'''
heads={}
for place,branch in [(tree,'codex/p5-e0-guardrails'),(root,'claude/project-status-remaining-dd262f')]:
 assert git(place,'branch','--show-current')==branch
 assert not git(place,'diff','--cached','--name-only')
 assert 'docs/HANDOFF.md' not in git(place,'diff','--name-only').splitlines()
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
 assert 'E0 repair extends exact ownership' not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 assert p.read_text(encoding='utf-8')==before
 p.write_text(before.replace(marker,marker+block,1),encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert git(place,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim exact E0 policy plugin fixture seam'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
with (out/'receipt.json').open('x',encoding='utf-8') as f:json.dump({'heads':heads,'new_path':name,'preimage_sha256':hashlib.sha256(data).hexdigest(),'release':'WAIT_SUCCESSFUL_SYNC_AFTER_CLAIM'},f,indent=2)
print(json.dumps(heads),flush=True)
