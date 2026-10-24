from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024'
out = base/'linux-runtime-reconciliation/core16-source-checkpoint'
assert not out.exists()
out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
format_ready = base/'windows-runtime-audit/linux-vault-recovery/format-key-candidate/proof/source-ready.json'
format_peer = format_ready.parent/'handoff-independent-review.json'
writer_ready = base/'windows-runtime-audit/linux-vault-recovery/transaction-owner-candidate-v2/proof/source-ready.json'
writer_peer = writer_ready.parent/'kr4-independent-review.json'
assert sha(format_ready) == '356235687054edb6d62a1f62795ad85188b4b8893c811cc17130a1fd33d230f1'
assert sha(format_peer) == '971061ea85c6630adcafd6a0e4a62b4d6c4913d616e929910d2778ec27801f3b'
assert sha(writer_ready) == 'e4567a8e891632722228958eb5ece5255fa0b7b8e2d87c454c79f9bebd9a454b'
assert sha(writer_peer) == 'ec58c2b5431cb0e4aa603431dd2d858a711c991dc95d7cb5b5039c90c34cda69'
fmt = json.loads(format_ready.read_text())
wr = json.loads(writer_ready.read_text())
sources = {}
for name,row in fmt['files'].items():
    digest = row['sha256'] if isinstance(row,dict) else row
    sources[name] = (Path(fmt['cache_source'])/name,digest)
assert len(sources) == 12
for row in wr['files']:
    assert row['path'] not in sources
    sources[row['path']] = (Path(wr['candidate_root'])/row['path'],row['sha256'])
assert len(sources) == 16
assert not git(tree,'status','--porcelain')
preimages = {}
for name,(source,digest) in sources.items():
    assert sha(source) == digest,name
    if name.endswith('.py'): ast.parse(source.read_text(encoding='utf-8'))
    target = tree/name
    preimages[name] = sha(target) if target.exists() else None
    if name == 'src/trader/admin/vault/errors.py':
        assert preimages[name] == 'ef412390d06e43cb4af8c6a652c9f89dca58d8d64ac487b582abb91dd99c1100'
        (out/'errors.before.py').write_bytes(target.read_bytes())
    else:
        assert preimages[name] is None,(name,preimages[name])
qual = base/'windows-runtime-audit/linux-vault-recovery/transaction-owner-candidate/proof/errors-pin-qualification.json'
assert sha(qual) == 'cd64bc00002e1e6733697e28d1643ae1723423d68c0b8ef560acc557af4b2747'
for name,(source,digest) in sources.items():
    target = tree/name
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(source.read_bytes())
    assert sha(target) == digest
updates = []
for number,t in enumerate((tree,root)):
    p = t/'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8')
    (out/f'{number}.HANDOFF.before.md').write_bytes(raw)
    a = text.index('## Now (')
    b = text.index('## Work board (',a)
    now = text[a:b]
    old = ('  KR4 exact12 candidate35623568 is frozen, Ruff/format GREEN; actual-worktree mypy/native0.\n'
           '  Handoff_audit owns exact4 transaction/error/IO/state files, candidate under review, not accepted.\n')
    new = ('  Coherent CORE16 is now source-checkpointed: format12/35623568 independently reviewed\n'
           '  by handoff_audit/971061ea; writerV2four/e4567a8e independently reviewed by KR4/ec58c2b5.\n'
           '  Exact32 original IO kernels and94 mapped format nodes are preserved. Ruff/format GREEN;\n'
           '  actualWT typecheck/new native tests PENDING; no oldSI3/1429 pass donation.\n')
    assert now.count(old) == 1
    now = now.replace(old,new,1)
    now = now.replace('  Public writer3\n  bounded review findings require minimal v2 repairs before application. FullL6/L7,','  Public writer3\n  review findings are fixed in reviewedV2; functional checks remain PENDING. FullL6/L7,')
    now = now.replace('  old argument/exit/zero-request/private-export controls preserved. Public writer3\n  bounded review findings require minimal v2 repairs before application. FullL6/L7,','  old argument/exit/zero-request/private-export controls preserved. Public writer3\n  findings are source-fixed in reviewedV2; native checks PENDING. FullL6/L7,')
    now = now.replace('  coherent reviewed writerV2/errors pins; original b2f21df8 and rejected pins retained.','  native proof of coherent reviewed CORE16; original b2f21df8 and rejected pins retained.')
    text = text[:a]+now+text[b:]
    rows = {
      'Linux L6 CORE format/key reuse (A3)': ' SOURCE CHECKPOINT exact12/35623568, independentpeer971061ea CLOSED. Combined with reviewed writerV2/errors86; olddcdb dependency doc-only qualificationcd64 retained.94mappednodes/399assertions retained; Ruff/format GREEN. ActualWT mypy/newCOREnative PENDING, no old1429 replay or fullL6 claim. ',
      'Linux L6 public transaction owner (A3)': ' SOURCE CHECKPOINT exact4/e4567a8e, independentpeer ec58c2b5 CLOSED; producer f63c0ef0/errors86/IO4373/states624f. Three bounded fixes plus2 private tmp_path fixture corrections;32oldkernels/alloldtests retained. Ruff/format GREEN. ActualWT typecheck/native CRUD/5s/twofork/50kill/restore/rotation proofs PENDING; fullL6 OPEN. ',
    }
    lines = text.splitlines()
    for task,state in rows.items():
        found = [i for i,line in enumerate(lines) if line.startswith('| '+task+' |')]
        assert len(found) == 1
        parts = lines[found[0]].split('|')
        parts[3] = state
        lines[found[0]] = '|'.join(parts)
    text = '\n'.join(lines)+'\n'
    assert p.read_bytes() == raw
    p.write_text(text,encoding='utf-8',newline='\n')
    paths = [*sources,'docs/HANDOFF.md'] if t == tree else ['docs/HANDOFF.md']
    subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*paths],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','vault: adopt reviewed Linux file format and bounded transaction owner'],cwd=t,check=True)
    branch = git(t,'branch','--show-current')
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
    updates.append({'branch':branch,'head':git(t,'rev-parse','HEAD')})
result = {'updates':updates,'files':{name:digest for name,(_,digest) in sources.items()},'preimages':preimages,'format_source_ready':sha(format_ready),'format_peer':sha(format_peer),'writer_source_ready':sha(writer_ready),'writer_peer':sha(writer_peer),'errors_dependency_qualification':sha(qual),'actualWT_mypy':'PENDING','new_native':0,'full_runtime_migration':'OPEN'}
(out/'receipt.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)
