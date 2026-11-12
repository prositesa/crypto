from pathlib import Path
from datetime import datetime,timezone
import json,os,subprocess,sys,hashlib
R=Path('C:/Users/NSDAA/CRYPTO'); F=R/'.claude/worktrees/p56-final-integration'; E=R/'.cache/p6-full-closure/final-train-foundation-20261112'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args,cwd=F,raw=False):
    out=subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=cwd,env=env)
    return out if raw else out.decode('utf-8').strip()
assert len(sys.argv)==2 and sys.argv[1] in {'170','171','172'}
number=int(sys.argv[1]); claim=json.loads((E/'CLAIM.json').read_bytes()); head=claim['supplier_heads'][str(number)]
assert git('branch','--show-current')==claim['branch']
assert not git('status','--porcelain')
target=E/f'merge-{number}'; target.mkdir(exist_ok=False)
before=git('rev-parse','HEAD')
base=git('merge-base',claim['main'],head)
names=git('diff','--name-only',base,head).splitlines()
docs={'AGENTS.md','docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
source_names=[n for n in names if n not in docs]
assert all(n in {'scripts/sync_state.py','tests/unit/scaffold/test_sync_state.py','scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/deploy/test_brain_worker_parent_death.py'} for n in source_names)
doc_before={n:git('show',before+':'+n,raw=True) for n in docs}
doc_base={n:git('show',base+':'+n,raw=True) for n in docs}
doc_incoming={n:git('show',head+':'+n,raw=True) for n in docs}
intent={'number':number,'head':head,'before':before,'base':base,'source_names':source_names,'utc':datetime.now(timezone.utc).isoformat()}
(target/'INTENT.json').write_text(json.dumps(intent,indent=2)+'\n',encoding='utf-8')
run=subprocess.run(['git','-c','core.fsmonitor=false','merge','--no-ff','--no-commit',head],cwd=F,env=env,capture_output=True)
(target/'stdout.txt').write_bytes(run.stdout);(target/'stderr.txt').write_bytes(run.stderr)
conflicts=git('diff','--name-only','--diff-filter=U').splitlines()
result={**intent,'merge_exit':run.returncode,'conflicts':conflicts,'status':'PENDING_DOC_RESOLUTION' if conflicts else 'MERGED_INDEX_PENDING_COMMIT'}
(target/'STATE.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
assert run.returncode in {0,1}
assert set(conflicts)<=docs,'Substantive source conflict; Root must disposition'
for n in source_names:
    assert git('rev-parse',':'+n)==git('rev-parse',head+':'+n),n+' differs from exact supplier'
missing={}
for n in docs-{'docs/HANDOFF.md'}:
    # Record complete incoming added blocks not already literal in our current doc.
    diff=git('diff','--unified=0',base,head,'--',n)
    blocks=[]; block=[]
    for line in diff.splitlines():
        if line.startswith('+') and not line.startswith('+++'):
            block.append(line[1:])
        elif block:
            blocks.append('\n'.join(block));block=[]
    if block: blocks.append('\n'.join(block))
    ours=doc_before[n].decode('utf-8').replace('\r\n','\n')
    missing[n]=[b for b in blocks if b.strip() and b not in ours]
(target/'MISSING_DOC_BLOCKS.json').write_text(json.dumps(missing,indent=2)+'\n',encoding='utf-8')
for n,raw in doc_before.items():
    (target/('before-'+n.replace('/','_'))).write_bytes(raw)
print(json.dumps(result))
print('MISSING_DOC_BLOCKS',json.dumps(missing))
