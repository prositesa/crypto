from pathlib import Path
import hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-async-publication';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1';Q.mkdir(exist_ok=True)
def out(a,cwd=R):return subprocess.check_output(a,cwd=cwd,text=True,encoding='utf-8').strip()
base=out(['git','rev-parse','b7670cddb']);proofbase='77e97161f982793c5f9586d00aedc9db070f5ea7'
changed=out(['git','diff','--name-only',proofbase,base]).splitlines();assert changed==['docs/HANDOFF.md'],changed
plan=R/'.cache/p5-design/PLAN.md';assert hashlib.sha256(plan.read_bytes()).hexdigest()=='a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
if W.exists():
 assert out(['git','rev-parse','HEAD'],W)==base and not out(['git','status','--porcelain'],W)
 assert out(['git','branch','--show-current'],W)=='codex/p5-native-async-publication'
 (Q/'CLAIM_PREPARATION_REFUSAL.json').write_text(json.dumps({'cause':'inherited HANDOFF has two Now headers; no product edited','base':base,'native':False},indent=2)+'\n',encoding='utf-8')
else:
 subprocess.run(['git','worktree','add','-b','codex/p5-native-async-publication',str(W),base],cwd=R,check=True)
payload=json.loads((R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/ROOT_PAYLOAD_V2_AND_ASYNC_SEAM_DISPOSITION.json').read_text(encoding='utf-8'))
pins={}
contract=json.loads((R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/NATIVE_PAPER_ASYNC_COMMIT_CONSUMED_CONTRACT_v2.json').read_text(encoding='utf-8'))
for path in ['src/trader/execution/engine.py','src/trader/execution/tools.py','src/trader/execution/system.py']:
 h=hashlib.sha256((W/path).read_bytes()).hexdigest();assert h==contract['source_pins'][path],path;pins[path]=h
body=payload['root_claim']+' Actualbranchbase'+base+' is docs-only successor of executedH1-H5source77e9 (1305P19F, guarded); exactthreeproductinputs match UIDcontract sourcepins. Effective P5plan sha256a370c679, E14TWAP/E17composition Rootownership, currentAM5exchange-write separation and explicitkeylessPAPER/source-onlyscope unchanged. Newasyncinterfaces are protocol carriers, nevernativecustody orpermission. E11owns all19 oldhardeningrepair/actualM5-04policyguard/M5-07CALLwitness, no Rootresume mutation/sourceedit. Branchsourceoldbaseline originalRED remains untilrequiredcurrentgates, no fullGREEN. Next Root step: implement actualoptionalawaitpoints on SAME originalowners/records/deadlines, preservelegacytrace and one-use physicalreceipt/canceluncertainty semantics, then focused meaningful delegation/lifecycle tests and current affected oldscope, integratedpeerreview.'
p=W/'docs/HANDOFF.md';prior=p.read_bytes();text=prior.decode('utf-8');lines=text.splitlines()
heads=[i for i,x in enumerate(lines) if x.startswith('## Now')];assert len(heads)==2 and lines[heads[0]]=='## Now'
assert lines[heads[1]]=='## Now (current entries only; 2026-11-05)'
lines[heads[1]]='## Inherited coordination checkpoint (historical; canonical main has current owners)'
lines.insert(heads[0]+2,'- **ROOT native async publication seam CURRENT:** '+body)
boards=[i for i,x in enumerate(lines) if x.startswith('## Work board')];assert len(boards)==1
separator=next(i for i in range(boards[0],len(lines)) if lines[i].startswith('|---'))
lines.insert(separator+1,'| Native async publication seam | Root01a187fc / win-naji | '+body+' |')
text='\n'.join(lines)+'\n';anchor='## Summary for the user\n\n';assert text.count(anchor)==1
text=text.replace(anchor,anchor+'- Root يستلم مسار الانتظار الفعلي للكتابة المحلية لـPAPER وTWAP وSYSTEM؛ المصدر لم يتغيّر بعد، وخط أساس التقوية الحالي١٣٠٥ ناجحة و١٩ فاشلة تحت إصلاح E11.\n',1)
assert p.read_bytes()==prior;p.write_text(text,encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim native async publication seam on executed hardening baseline'],['git','push','origin','codex/p5-native-async-publication']]:subprocess.run(a,cwd=W,check=True)
head=out(['git','rev-parse','HEAD'],W);assert out(['git','ls-remote','origin','refs/heads/codex/p5-native-async-publication']).split()[0]==head
(Q/'CLAIM.json').write_text(json.dumps({'claim_head':head,'base':base,'actual_hardening_baseline':proofbase,'baseline':'RED1305PASS19FAIL retained; E11 repair owner','paths':list(pins),'new_tests':['tests/unit/execution/test_async_native_publication.py','tests/unit/execution/test_async_slice_lifecycle.py'],'pins':pins,'claim':body,'plan_sha256':hashlib.sha256(plan.read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'worktree':str(W),'head':head,'product_edited':False}))
