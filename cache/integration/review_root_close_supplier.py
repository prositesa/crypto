from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
w = root/'.claude/worktrees/p5-native-order-machine'
q = root/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-close-supplier-v1'
def run(where, *args):
    return subprocess.check_output(['git', *args], cwd=where, text=True, encoding='utf-8').strip()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
assert run(w,'status','--porcelain') == ''
head = run(w,'rev-parse','HEAD')
source = '2471c62d49cff6512ea9b31ce780b5f389190ade'
assert run(w,'diff','--name-only',source,head) in ('', 'docs/HANDOFF.md')
proof = json.loads((q/'CLOSE_SUPPLIER_SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert sha(w/'src/trader/execution/protection.py') == proof['source_sha256']
assert sha(w/'tests/unit/execution/test_native_trade_close.py') == proof['test_sha256']
host = json.loads((q/'HOST_MODEL_RESULT.json').read_text(encoding='utf-8'))
result = {
    'utc': datetime.now(timezone.utc).isoformat(),
    'reviewer': 'Root01a187fc, nonauthor of new close supplier and MODEL tests',
    'status': 'CLOSED_0_BLOCKING_FINDINGS_SOURCE_ONLY',
    'source': source, 'current_carrier': head,
    'product_sha256': proof['source_sha256'], 'test_sha256': proof['test_sha256'],
    'scope': 'Entire additive close supplier product diff, all new MODEL test code, original held-parent and caller ABI boundary; not physical Source implementation or phase review',
    'evidence_reused': {'CLOSE_SUPPLIER_SOURCE_PROOF.json':sha(q/'CLOSE_SUPPLIER_SOURCE_PROOF.json'), 'HOST_MODEL_RESULT.json':sha(q/'HOST_MODEL_RESULT.json')},
    'disposition': [
        'Concrete registered parent/owner/task/Cover/lock remain the same; no second acquisition; actual parent predecessor/image checked again after context validation.',
        'Original trade_step handles optional real fills then original reconcile, exact signed ledger join and CLOSED plus TRADE_COMPLETED mandatory; absence is not a reported zero.',
        'Preparation is RAM staging only. Bound Source context/physical commit validators remain mandatory; Protocol conformance itself is never native authority.',
        'One composed final B install keeps registry and lock. Retirement requires actual final B image plus revalidated Source receipt, then deletes both maps and releases once. Prior parent installation was not a lock-release defect.',
        'Whole new model tests distinguish MODEL receipt/context from native Source/FULL, assert untouched RAM/lock on refusal, cover all four parent variants and real original SimExchange reducing fills.',
        'Preserved original module inverse and static/import/pregate results are reused; no old routines moved, no tests or gates rerun for this read-only review.'
    ],
    'native_status': 'ALL_10_UNRUN; Windows host diagnostic refused before target collection at original Linux-only fcntl import; no model assertions ran.',
    'remaining': ['Native MODEL10 and all current affected Linux/ARM/gates', 'Actual Source issued context and same FULL A/B/final-marker/financial integration', 'Upstream native SYSTEM order query/fill producer', 'Integrated complete-source review, verified merges, default factory and phase/release acceptance'],
    'merge_ack': False, 'phase_acceptance': False,
}
assert run(w,'rev-parse','HEAD') == head and run(w,'status','--porcelain') == ''
out = q/'ROOT_CLOSE_SUPPLIER_SOURCE_REVIEW.json'
assert not out.exists(), 'Preserve prior review; do not overwrite'
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert run(root,'status','--porcelain') == ''
h = root/'docs/HANDOFF.md'
before = h.read_bytes()
s = before.decode('utf-8')
now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {now} TO CLAUDE/UID/RECON: SAME134 actual2471/current{head[:9]} Root independent whole additive supplier+allMODEL source review CLOSED0_SOURCE_ONLY {sha(out)}. Concrete parent/task/Cover/lock retained, original fill/reconcile reducers/exactledger/no missingrow-as-zero, ONE composedfinalB install then Sourcephysicalproof+actualfinalB retirement/once-release. Reused original moduleinverse/static159/import32, no repeat native or broadgate. Hostfcntl failedBEFORETARGET/noMODELassertions; all10nativeUNRUN. Source156 nowconsumes exact2471 andowns actualissuedcontext/Bcodec/sameFULL causalreceiver; nativeSYSTEMquery/fill and wholedefault/gates/release/phase OPEN. Docker/router remain Claudeexclusive; no mergeACK.'
anchor='## Now (current entries only)'
assert s.count(anchor)==1
s=s.replace(anchor,anchor+'\n\n'+line,1)
old = next(x for x in s.splitlines() if x.startswith('| P5 native Guard work supplier |'))
new = '| P5 native Guard work supplier | UID successor uid_peer_causal_repair / Root01a187fc / win-naji / SAME134 | Existing Guard32/e740 review retained. New close supplier source2471/current35f2c76d0 additive held-parent/finalB-only wrapper source review Root CLOSED0_SOURCE_ONLY '+sha(out)+'; original AST/static159/import32 retained. MODEL10 all nativeUNRUN; Windows hostfcntl BEFORETARGET, zero assertions. Source156 consumes2471 and owns genuine issuedcontext/Bcodec/sameFULL physical receiver; nativeSYSTEMquery/fill/default/fullgates/ARM/phase OPEN. |'
s=s.replace(old,new,1)
assert h.read_bytes()==before and run(root,'status','--porcelain')==''
h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=root,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','Record independent native close supplier source review'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
print(json.dumps({'review':str(out),'sha256':sha(out),'main':run(root,'rev-parse','HEAD')}))
