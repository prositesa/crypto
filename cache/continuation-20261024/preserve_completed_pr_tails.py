from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration';out=root/'.cache/continuation-20261024/pr-auto-merge-policy/preserved-tails';out.mkdir(exist_ok=True)
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert not git('status','--porcelain=v1')
records=[]
for number,head in [(11,'bdeb7d867b4cc732eaa4301ff02d3d969686fb59'),(12,'0e475029b7b7898c24277d47de6111c4983aaccb')]:
    before=git('rev-parse','HEAD')
    assert git('rev-list',head,'--not',before)==head
    parent=git('rev-parse',head+'^')
    subprocess.run(['git','merge-base','--is-ancestor',parent,before],cwd=tree,check=True)
    assert git('diff','--name-only',parent,head)=='docs/HANDOFF.md'
    patch=subprocess.check_output(['git','diff',parent,head,'--','docs/HANDOFF.md'],cwd=tree)
    (out/f'pr{number}-original-handoff.patch').write_bytes(patch)
    original=subprocess.check_output(['git','show',head+':docs/HANDOFF.md'],cwd=tree)
    (out/f'pr{number}-original-HANDOFF.md').write_bytes(original)
    handoff=tree/'docs/HANDOFF.md';ours=handoff.read_text(encoding='utf-8')
    result=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit','--no-edit',head],cwd=tree)
    assert result.returncode in [0,1]
    conflicts=git('diff','--name-only','--diff-filter=U').splitlines()
    assert set(conflicts)<= {'docs/HANDOFF.md'},conflicts
    # All product changes were already merged; preserve current truth in HANDOFF.
    # The full original tail and file remain reachable through this merge's exact parent.
    block=f'''\n- 2026-10-24, Codex01a16a93 / win-naji: PR{number} FULL DELIVERY HISTORY PRESERVED IN PR9.
  Included final HANDOFF-only head {head} by ordinary merge; all product/test
  blobs unchanged. Original complete HANDOFF and exact39addition/3replacement tail are
  retained in this merge parent and pr-auto-merge-policy/preserved-tails; no update lost.
  Current facts supersede that historical checkpoint's running-gate/user-only-merge wording.
  Focused proof remains bounded: PR11 three properties exactly10000each, PR12 H3native177.
  This permits closing duplicate delivery PR{number} asSUPERSEDED intoPR9, notmain acceptance.
  Current guardrepairf6a2364 native174PASS/cfbff546/full1272pinsunchanged; KR12/INDEP02 and
  H4/finalV remain open. Preserve all producer-scoped evidence; do not rerun for docs-only merge.
'''
    marker=next(l for l in ours.splitlines() if l.startswith('## Now ('))+'\n'
    handoff.write_text(ours.replace(marker,marker+block,1),encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
    assert not git('diff','--name-only','--diff-filter=U')
    assert set(git('diff','--cached','--name-only').splitlines())=={'docs/HANDOFF.md'}
    message=out/f'pr{number}-merge-message.txt';message.write_text(f'Merge PR{number} preserved delivery handoff into phase4 integration\n',encoding='utf-8')
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=tree,check=True)
    after=git('rev-parse','HEAD');assert git('diff','--name-only',before,after)=='docs/HANDOFF.md'
    subprocess.run(['git','merge-base','--is-ancestor',head,after],cwd=tree,check=True)
    records.append({'pr':number,'included_head':head,'merge':after,'original_handoff_sha256':hashlib.sha256(original).hexdigest(),'product_blobs_unchanged':True})
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=tree,check=True)
(out/'receipt.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
