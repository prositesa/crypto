from pathlib import Path
from datetime import datetime,timezone
import json,os,subprocess,sys
R=Path('C:/Users/NSDAA/CRYPTO'); F=R/'.claude/worktrees/p56-final-integration'; E=R/'.cache/p6-full-closure/final-train-foundation-20261112'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args,raw=False):
    out=subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=F,env=env)
    return out if raw else out.decode('utf-8').strip()
assert len(sys.argv)==2 and sys.argv[1] in {'170','171','172'}
number=int(sys.argv[1]); d=E/f'merge-{number}'; state=json.loads((d/'STATE.json').read_bytes()); head=state['head']
assert git('rev-parse','HEAD')==state['before']
assert git('rev-parse','MERGE_HEAD')==head
missing=json.loads((d/'MISSING_DOC_BLOCKS.json').read_bytes())
docs={'AGENTS.md','docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
assert set(git('diff','--name-only','--diff-filter=U').splitlines())<=docs
for n in docs:
    text=(d/('before-'+n.replace('/','_'))).read_text(encoding='utf-8')
    if n=='docs/HANDOFF.md':
        stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
        note=f'\n- **Foundation integration {stamp}, Root/final_train_prepare:** Ordinary merge PR{number} exact head `{head}` onto `{state["before"]}`. Its source paths are byte-identical Git blobs to the supplier; only documentation union required resolution. Current main/claim HANDOFF retained, incoming historical status is in the supplier history. Qualification evidence is reused only for its exact supplier; this combined candidate has NO current gate/review/runtime acceptance yet. Next remaining suppliers, then exact inclusion/dependency packet to Root.\n\n'
        i=text.index('\n',text.index('## Now'))+1;text=text[:i]+note+text[i:]
    else:
        blocks=missing[n]
        if blocks:
            if n=='docs/spec/mistakes-ledger.md':
                text+='\n\n## Historical supplier preparation records retained by final foundation\n\nThe following source-preparation checkpoints are historical; later qualified results remain in current HANDOFF and the foundation evidence manifest.\n'
            text+='\n\n'+'\n\n'.join(blocks).strip()+'\n'
    assert not any(x in text for x in ['<<<<<<< HEAD','>>>>>>> '+head])
    (F/n).write_text(text,encoding='utf-8')
git('add',*sorted(docs))
assert not git('diff','--name-only','--diff-filter=U')
for n in state['source_names']:
    assert git('rev-parse',':'+n)==git('rev-parse',head+':'+n)
assert not git('ls-files','--stage','--','deploy/router/bootstrap.toml')
git('commit','-m',f'Merge PR{number} source into final phase5 and phase6 foundation')
after=git('rev-parse','HEAD');parents=git('show','-s','--format=%P',after).split()
assert parents==[state['before'],head]
result={**state,'merge_commit':after,'parents':parents,'source_blobs':{n:git('rev-parse',after+':'+n) for n in state['source_names']},'source_equal_supplier':True,'status':'ORDINARY_MERGE_SOURCE_ONLY_UNQUALIFIED_COMPOSITION','tests_run':False,'docs_preserved':'Own current docs plus verbatim missing supplier rule/ledger blocks; stale supplier HANDOFF kept in history'}
(d/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
