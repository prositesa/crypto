from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024'
tree=root/'.claude/worktrees/codex-p5-e1-vocabulary';out=base/'phase5-continuation/E1-models-scope-checkpoint'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert not out.exists()
assert git('rev-parse','HEAD')=='7a1638c5bbe0f590f3348e2d8bf85790257641c4'
ready=base/'phase5-continuation/E1-ports-proposal/final-v2/source-ready.json'
assert sha(ready)=='9c14832ea5ce51519234e52b93648dd01a92583f46974703fd21e337c7812418'
data=json.loads(ready.read_text(encoding='utf-8'));pins={name:row['sha256'] for name,row in data['owned_pins'].items()}
peer=base/'phase5-continuation/E1-scope-implementation/mv14-source-review.json'
assert sha(peer)=='3d065af400689be717a2bc0131f412ab7f4fadda560283f8df8a2064fc6fc83d'
pdata=json.loads(peer.read_text(encoding='utf-8'));assert pdata['findings']==[]
pins.update({name:digest for name,digest in pdata['inputs']['current'].items() if name.startswith('tests/architecture/')})
assert len(pins)==6
for name,digest in pins.items():assert sha(tree/name)==digest,name
assert not git('diff','--cached','--name-only')
assert set(git('diff','--name-only').splitlines())=={name for name in pins if name.startswith('tests/architecture/')}
out.mkdir()
p=tree/'docs/HANDOFF.md';original=p.read_bytes();(out/'HANDOFF.branch-before.md').write_bytes(original)
# Coordination owns the single current state. Prior branch notes remain in its Git parent
# and the exact preserved preimage above, rather than appearing as conflicting current claims.
current=(root/'docs/HANDOFF.md').read_bytes();hand=current.decode('utf-8')
start=hand.index('- **PR15 / Phase5 active:**');end=hand.index('- **Other ownership preserved.**',start)
hand=hand[:start]+'''- **PR15 / Phase5 active:** IDs94/write vocabulary426 (2NEW OP4x10000) retained.
  Coherent6path models/scope checkpoint:4models/ports v2frozen9c14832e plus ROOT2metadata.
 18reads/7token-first writes, exact5Protocol-definition grants/literalpin/AST guard; no calls.
  Typed-copy repair preserves native InstrumentKey and all132assertions; peerbe7daf5a and
  metadata peer3d065af4 CLOSED/staticGREEN. Native132+affected controls NEXT on one archive.
  UserEvent/events member/finalE1/fullPhase5 remain OPEN; no runtime write authority.
'''+hand[end:]
updates={
    'P5 E1 models and ports':'SOURCE CHECKPOINT6paths in SAME PR15; source-ready9c14832e,4models/ports exact, peer0737+be7daf5a/staticGREEN.18reads/7token-first writes; native132+affected controls NEXT once on immutable archive. UserEvent/events/finalE1 remain OPEN.',
    'P5 E1 pure-protocol scope metadata':'SOURCE CHECKPOINT ROOT2metadata, independentpeer3d065af4/staticRuff/format/strictmypy GREEN. Exactly5Protocol-definition grants and independentliteralpins/7method AST guard plus5negative controls; old READ/identity/scanner AST exact. Nativeaffected controls NEXT; no runtime/network/call grant.',
}
lines=hand.splitlines()
for task,state in updates.items():
    hits=[i for i,line in enumerate(lines) if line.startswith('| '+task+' |')];assert len(hits)==1
    parts=lines[hits[0]].split('|');parts[3]=' '+state+' ';lines[hits[0]]='|'.join(parts)
hand='\n'.join(lines)+'\n'
summary='- 2026-10-25، PR15: حُفظت نماذج المنصات وواجهاتها وقاعدة تعريفاتها الستة مع مراجعتها؛ التالي فحص Linux المركز للنطاق الجديد والمتأثر فقط. قبول E1 والمرحلة الخامسة لم يكتمل.\n\n'
at=hand.index('دليل الإغلاق:');hand=hand[:at]+summary+hand[at:]
marker='## Historical checkpoints (superseded; not current claims or instructions)\n'
note='''
- PR15 models/scope checkpoint: parent7a163 branch HANDOFF retained byte-exact in
  E1-models-scope-checkpoint/HANDOFF.branch-before.md and Git parent. Canonical current
  HANDOFF adopted without losing task ownership/history; no stale source branch status reused.
'''
assert marker in hand;hand=hand.replace(marker,marker+note,1)
assert p.read_bytes()==original and (root/'docs/HANDOFF.md').read_bytes()==current
p.write_text(hand,encoding='utf-8',newline='\n')
files=[*pins,'docs/HANDOFF.md']
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*files],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(files)
subprocess.run(['git','-c','core.fsmonitor=false','diff','--cached','--check'],cwd=tree,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','feat: add typed venue models and token-first execution protocols'],cwd=tree,check=True)
head=git('rev-parse','HEAD');subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/p5-e1-vocabulary'],cwd=tree,check=True)
receipt={'head':head,'pins':pins,'source_peer':'be7daf5a139b71598d95e0a10a85e4655117b28d6505d0c8ee2de07c56ced850','metadata_peer':sha(peer),'native':'FIRST132_AND_AFFECTED_PENDING','prior_checks_replayed':0}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipt),flush=True)
