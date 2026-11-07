from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-query-publication'
B='codex/p5-native-query-publication'
BASE='e8bed0065'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1'
plan=R/'.cache/p5-design/PLAN.md'
assert hashlib.sha256(plan.read_bytes()).hexdigest()=='a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
raw=subprocess.check_output(['git','show',BASE+':src/trader/execution/oms.py'],cwd=R)
assert hashlib.sha256(raw).hexdigest()=='0fcb653d3a2275fbdc420be07f9d01ab39afb0014562c44d9347ca7d28918464'
assert not W.exists()
assert subprocess.run(['git','show-ref','--verify','--quiet','refs/heads/'+B],cwd=R).returncode==1
subprocess.run(['git','worktree','add','-b',B,str(W),BASE],cwd=R,check=True)
claim=('CLAIM BEFORE SOURCE: Root01a187fc coordinator / E11 e11_integrated_review author / win-naji. Same Phase5/6 prerequisite, exact P6 coherent base e8bed0065; temporary task branch codex/p5-native-query-publication, canonical coordination/cache/memory remains original CRYPTO. Own ONLY src/trader/execution/oms.py and NEW whole tests/unit/execution/test_native_query_reconciliation.py; existing OMS/STREAM tests readonly unless precise new claim. P6 explicitly hands off unchanged OMS sha0fcb653d and retains recon_runtime/risk_publication/Source/actual full-pass/Guard/account financial completion. Effective P5 plan a370c679 E1/E3 persisted OMS +E13 reconciliation/E17, AM5 Core exchange-write separation unchanged: native SQL producer only, no Venue/network write. Deliver COMPLETE genuine QUERY order+VenueFill pending producer, not ACK-only and never fabricated STREAM OrderEvent. Closed preparation must bind original current order/dispatch/financial/root/Writer/Clock/Task/captured receipt, actual fills/prices/fees/times/dedupe and original fill/terminal ledger math. Source independently authenticates captured reader/result/ReadSet/Store/account and commits positions/quarantine/checkpoint/full-pass marker SAME original FULL; helper never grants native custody from DATA/hash or starts a separate transaction/commit. Coordinate exact preparation/pending ABI with P6 before coding consumer assumptions. BEFORE moving/extracting existing product algorithm, qualify current package/grant/config/doc inputs and run actual H1-H5 on frozen current base; original77e RED1305P19F plus516f remedy23 and Guard9+27+7 are reusable evidence, not current whole GREEN. No copied math, weaker validators, fake defaults, new Writer, caller approval flag or expiry renewal. Current helper native/control/full integration/ARM/fullgates/review/MAIN/phase acceptance OPEN. NEXT E11 reads canonical current AGENTS/shared memory and exact consumed paths, checks existing open PRs, freezes current inputs and meaningful pre-move hardening, then authors genuine query producer while P6 continues Source; no routine permission handover.')
p=W/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
i=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
lines.insert(i+2,'- **ROOT/E11 native QUERY producer CURRENT:** '+claim)
rows=[i for i,x in enumerate(lines) if x.startswith('| E13/E17 native reconciliation runtime |')]
assert len(rows)==1
lines.insert(rows[0]+1,'| Native QUERY order/fill pending producer | E11 author / Root coordinator / P6 consumer / win-naji | '+claim+' |')
heads=[i for i,x in enumerate(lines) if x.startswith('## Summary for the user') or x.startswith('## ملخص للمستخدم')]
assert heads
lines.insert(heads[0]+2,'- حُجز منتج QUERY الحقيقي للأوامر والتعبئات لدى E11 في ملفات منفصلة؛ لا حدث STREAM مصطنع ولا إغلاق ACK جزئي. فحص المصدر الحالي قبل نقل الخوارزمية والربط الكامل باقيان.')
assert p.read_bytes()==old;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
Q.mkdir(exist_ok=True)
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim genuine native QUERY publication producer'],['git','push','-u','origin',B]]:subprocess.run(args,cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
(Q/'CLAIM.json').write_text(json.dumps({'claim_head':head,'base':BASE,'worktree':str(W),'branch':B,'plan_sha256':hashlib.sha256(plan.read_bytes()).hexdigest(),'oms_sha256':hashlib.sha256(raw).hexdigest(),'claim':claim},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'claim_head':head,'branch':B,'worktree':str(W),'no_product_edits':True}))
