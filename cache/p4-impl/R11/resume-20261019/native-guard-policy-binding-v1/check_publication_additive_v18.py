"""Read only additive finalized source/proof bytes at confirmed remote refs."""
from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
remote=subprocess.check_output(['git','ls-remote','--heads','origin','refs/heads/main','refs/heads/sync-state'],cwd=root).decode()
refs={line.split()[1]:line.split()[0] for line in remote.splitlines()}
assert set(refs)=={'refs/heads/main','refs/heads/sync-state'}
assert refs['refs/heads/main']=='2c60f302057233557032ed53651d1e42e0efdd94'
selected={}
def cache(file):
    assert file.is_file(),str(file)
    selected[('state','cache/'+file.relative_to(root/'.cache').as_posix())]=file
for rel in ['docs/HANDOFF.md','docs/spec/readme-answers.md',
 'src/trader/risk/paper_guard.py','src/trader/risk/memory_store.py','src/trader/admin/ctl/virtual_account.py',
 'tests/unit/ctl/test_native_risk_policy_binding.py','tests/unit/ctl/test_paper_fee_wiring.py',
 'tests/unit/ctl/test_stage_a_wiring.py','tests/unit/ctl/test_native_guard_policy_binding.py']:
    selected[('code',rel)]=root/rel
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ['MEMORY.md','project_ai-trader-desktop.md']:
    selected[('state','claude-memory/'+name)]=memory/name
for name in ['candidate-bundle-v18-pinned.json','candidate-v18-LF-only-full-AST-bytecode-proof-v1.json',
 'guard-v18-final-cache-peer-01a16039.json','cache-v18-root-completed-review-01a16039.json',
 'cache-v17-union211-completed-audit-v1.json','cache-v17-oldsource-causal1-audit-v1.json',
 'cache-v14-terminal-RED-preserved-v1.json','actual-adoption-seven-v18.json',
 'actual211-before-v18.json','actual211-host-v18-result.json','actual211-root-completed-audit-v18.json',
 'actual211-independent-completed-audit-v18.json','actual211-checkpoint-root-v18.json']:
    cache(here/name)
for folder in ['statics-v18-final-five','actual-statics-v18','final-five-ruff-v17']:
    for file in (here/folder).iterdir():
        if file.is_file():
            cache(file)
for file in (root/'.cache/linux-gate/R11-GUARD-BINDING-ACTUAL211/run-0001').iterdir():
    if file.is_file():
        cache(file)
security=root/'.cache/si-design/linux-vault-key-20261021'
for folder,runs in [('entry-payload-v1',['run0007','run0008','run0009']),('index-codec-v1',['run0003','run0004','run0005'])]:
    base=security/folder
    packet=json.loads((base/'packet.json').read_text())
    for name in ['packet.json','root-review-01a16039.json',packet['source'],packet['tests']]:
        cache(base/('source/'+name if name in [packet['source'],packet['tests']] else name))
    for run in runs:
        for file in (base/'runs'/run).iterdir():
            if file.is_file() and (file.suffix=='.txt' or file.name=='receipt.json'):
                cache(file)
    cache(base/'mutation-run0001/receipt.json')
cache(security/'index-codec-v1/index-codec-peer-review-worker-01a16039.json')
provider=root/'.cache/ai-tools/provider-subscription-audit-20261021'
for name in ['v6-next-wchan-diagnostic-proposal-01a16039.json','v6-diagnostic-root-disposition-01a16039.json']:
    cache(provider/name)
for file in [security/'entry-payload-root-scope-01a16039.json',security/'index-codec-root-scope-01a16039.json']:
    cache(file)
rows=[]
for (kind,name),file in selected.items():
    local=file.read_bytes()
    ref=refs['refs/heads/main' if kind=='code' else 'refs/heads/sync-state']
    got=subprocess.run(['git','show',ref+':'+name],cwd=root,capture_output=True)
    remote=got.stdout if got.returncode==0 else None
    rows.append({'path':name,'sha256':sha(local),'present':remote is not None,'raw_exact':local==remote})
out=here/'selected-additive-publication-v18.json'
assert not out.exists()
result={'remote_main':refs['refs/heads/main'],'remote_state':refs['refs/heads/sync-state'],
 'selected':len(rows),'raw_exact':sum(r['raw_exact'] for r in rows),'rows':rows,
 'scope':'Only additive finalized9code+SAME2+newproof bytes, actual ls-remote refs followed by immutable Git object raw readback. Does not repeat unchanged410/422 earlier check or claim allcache mirrored. Existing fixture recovery recipe still covers blocked public fixture bytes. In-progress composition/quality proposals not selected.'}
out.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out.read_bytes()),**{k:v for k,v in result.items() if k not in ['rows','scope']},'not_exact':[r for r in rows if not r['raw_exact']]}))
