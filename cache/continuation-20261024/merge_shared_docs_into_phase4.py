from pathlib import Path
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration';out=root/'.cache/continuation-20261024/pr-auto-merge-policy/shared-docs-integration';out.mkdir(exist_ok=True)
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert not git('status','--porcelain=v1')
subprocess.run(['git','fetch','origin','main','claude/project-status-remaining-dd262f'],cwd=tree,check=True)
records=[]
for reference in ['origin/claude/project-status-remaining-dd262f','origin/main']:
    target=git('rev-parse',reference);before=git('rev-parse','HEAD');base=git('merge-base',before,target)
    delta=set(git('diff','--name-only',base,target).splitlines())
    assert delta<= {'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'},('unexpected source delta',reference,delta)
    if subprocess.run(['git','merge-base','--is-ancestor',target,before],cwd=tree).returncode==0:
        records.append({'ref':reference,'head':target,'already_included':True});continue
    ours=(tree/'docs/HANDOFF.md').read_text(encoding='utf-8')
    (out/(target+'-HANDOFF.md')).write_bytes(subprocess.check_output(['git','show',target+':docs/HANDOFF.md'],cwd=tree))
    result=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit','--no-edit',target],cwd=tree)
    assert result.returncode in [0,1]
    conflicts=git('diff','--name-only','--diff-filter=U').splitlines();assert set(conflicts)<={'docs/HANDOFF.md'},conflicts
    if conflicts:
        marker=next(l for l in ours.splitlines() if l.startswith('## Now ('))+'\n'
        note=f'\n- 2026-10-24, Codex01a16a93 / win-naji: preserved complete shared coordination/main history\n  {reference} {target} in this ordinary merge. Source/test blobs unchanged;\n  current PR9 Now entries govern over older HANDOFF statuses. Complete original HANDOFF\n  remains in exact merge parent and shared-docs-integration evidence. No gate rerun for docs.\n'
        (tree/'docs/HANDOFF.md').write_text(ours.replace(marker,marker+note,1),encoding='utf-8',newline='\n')
        subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
    assert not git('diff','--name-only','--diff-filter=U')
    assert set(git('diff','--cached','--name-only').splitlines())<= {'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'}
    message=out/(target+'-message.txt');message.write_text('Merge preserved shared coordination and main history into phase4 review\n',encoding='utf-8')
    subprocess.run(['git','-c','core.fsmonitor=false','commit','--allow-empty','-F',str(message)],cwd=tree,check=True)
    after=git('rev-parse','HEAD');assert set(git('diff','--name-only',before,after).splitlines())<= {'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'}
    subprocess.run(['git','merge-base','--is-ancestor',target,after],cwd=tree,check=True)
    records.append({'ref':reference,'included_head':target,'merge':after,'source_test_blobs_unchanged':True})
subprocess.run(['git','push','origin','codex/phase4-integration'],cwd=tree,check=True)
(out/'receipt.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
