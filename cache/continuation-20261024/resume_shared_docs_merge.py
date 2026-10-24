from pathlib import Path
import json
import re
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-phase4-integration'
out=root/'.cache/continuation-20261024/pr-auto-merge-policy/shared-docs-integration'
allowed={'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'}
def run(*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=tree,check=True,capture_output=True).stdout
def git(*args):return run(*args).decode('utf-8').strip()
def resolve(target):
    conflicts=set(git('diff','--name-only','--diff-filter=U').splitlines())
    assert conflicts<= {'docs/HANDOFF.md','docs/spec/readme-answers.md'},conflicts
    if 'docs/HANDOFF.md' in conflicts:
        ours=run('show','HEAD:docs/HANDOFF.md').decode('utf-8')
        marker=next(line for line in ours.splitlines() if line.startswith('## Now ('))+'\n'
        note=f'\n- 2026-10-24, Codex01a16a93 / win-naji: ordinary merge preserves shared\n  coordination history {target}. Current PR9 Now entries remain authoritative;\n  the complete incoming HANDOFF is preserved in this merge parent and in\n  shared-docs-integration evidence. This docs merge changes no source/test blobs.\n'
        (tree/'docs/HANDOFF.md').write_text(ours.replace(marker,marker+note,1),encoding='utf-8',newline='\n')
    if 'docs/spec/readme-answers.md' in conflicts:
        path=tree/'docs/spec/readme-answers.md'
        content=path.read_text(encoding='utf-8')
        pattern=re.compile(r'^<<<<<<< [^\n]+\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]+\n',re.M|re.S)
        chunks=list(pattern.finditer(content));assert chunks
        assert all(not m.group(1).strip() for m in chunks),'non-additive decision conflict'
        content=pattern.sub(lambda m:m.group(2),content)
        assert not any(s in content for s in ['<<<<<<<','=======','>>>>>>>'])
        path.write_text(content,encoding='utf-8',newline='\n')
    run('add','--',*sorted(allowed))
    assert not git('diff','--name-only','--diff-filter=U')
    assert set(git('diff','--cached','--name-only').splitlines())<=allowed

records=[]
pending=git('rev-parse','MERGE_HEAD')
assert pending=='dabab80f01698952d373bfe041487af26f8d5b23',pending
for target,pending_first in [(pending,True),(git('rev-parse','origin/main'),False)]:
    before=git('rev-parse','HEAD')
    if not pending_first:
        if subprocess.run(['git','merge-base','--is-ancestor',target,before],cwd=tree).returncode==0:
            records.append({'target':target,'already_included':True});continue
        base=git('merge-base',before,target)
        assert set(git('diff','--name-only',base,target).splitlines())<=allowed
        (out/(target+'-HANDOFF.md')).write_bytes(run('show',target+':docs/HANDOFF.md'))
        result=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit','--no-edit',target],cwd=tree,capture_output=True)
        assert result.returncode in [0,1],result.stderr.decode('utf-8',errors='replace')
    resolve(target)
    run('commit','--allow-empty','-m','Merge preserved shared coordination and main history into phase4 review')
    after=git('rev-parse','HEAD')
    assert set(git('diff','--name-only',before,after).splitlines())<=allowed
    run('merge-base','--is-ancestor',target,after)
    records.append({'target':target,'before':before,'merge':after,'source_test_blobs_unchanged':True})
run('push','origin','codex/phase4-integration')
(out/'receipt.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
