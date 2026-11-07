from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=ROOT/'.cache/p6-full-closure/p5-plan-liquidation-none-20261107';Q.mkdir(exist_ok=True)
WORK=ROOT/'.claude/worktrees/p5-plan-liquidation-none';BRANCH='codex/p5-plan-liquidation-none'
BASE='473c339ae264ecdeb2cc0fa1dc84aa4d653ebcdc'
FILES=['src/trader_domain/exec_plan.py','tests/unit/execution/test_plan.py']
def git(work,*args):return subprocess.check_output(['git',*args],cwd=work,encoding='utf-8').strip()
plans={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['.cache/p4-design/PLAN.md','.cache/p5-design/PLAN.md']}
assert plans['.cache/p5-design/PLAN.md']=='a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
claim={'status':'CLAIM_BEFORE_SOURCE','owner':'Root01a187fc author / P6 independent reviewer / UID native producer / win-naji','branch':BRANCH,'base':BASE,'worktree':str(WORK),'files':FILES,'pins':{p:hashlib.sha256(subprocess.check_output(['git','show',BASE+':'+p],cwd=ROOT)).hexdigest() for p in FILES},'plans':plans,
 'effective_scope':'Existing P4 R5 liquidation model/sizing and P5 E2 entry protection must agree. Original risk_sizing._meets and risk_evaluate._liquidation accept LiquidationStatus.NONE as no positive liquidation root. Existing E2 PlanFacts only has optional price and cannot distinguish genuine NONE from unavailable. Scope is an internal planning DATA distinction, no Gate request, approval seal, financial formula, limit or public RPC format change.',
 'bounded_change':'Optional PlanFacts.liquidation_status uses the exact existing LiquidationStatus enum, default None preserves unavailable semantics and legacy finite-price callers. Coherence: explicit PRICE requires positive finite price; explicit NONE requires price None; bool/string/IMMEDIATE/CALC_FAILURE or contradictory pairs refuse. Existing side/mark/finite liquidation constraints remain. Missing price is accepted only with explicit validated NONE. No new price, infinity, model, elapsed time or grant.',
 'producer_constraint':'The status is DATA, never approval. UID must bind it to the exact actual Intake/Risk answer and independently replayed original context/estimator status, or an exhaustive approved-path proof. Price None alone is insufficient. P6 same-TX1 origin/protection independently validates the original actual context. Until that producer is qualified, no native default/positive/final phase acceptance.',
 'compatibility':'Only internal PlanFacts gets optional metadata; native origin facts JSON must qualify current exact model and preserve unavailable historical/foreign data as held. No deployed product data changed, no false backward compatibility or acceptance claim.',
 'method':'No old function move/rename/split. Existing test AST/assertions preserved. Root preflight found no H1-H5 literal anchor for the affected liquidation condition. Before native validate actual enum/model/fixture constructors/AST selectors/reserved names and original source/pack identities; run only new and genuinely affected scope.',
 'technical_review':'P6 accepted NONE distinction before code, requiring strict coherence and real original estimator provenance. UID owns producer file and will not edit these two paths. Same PR134 continuation, no duplicate PR/memory.',
 'phase_accepted':False}
(Q/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
status=('Root is authoring a narrow E2 input correction on '+BRANCH+' from473c339ae. Only exec_plan.py and whole test_plan.py are claimed before edits; P6 reviews and UID owns the actual risk-result consumer. Original P4 explicitly distinguishes a mathematically absent liquidation root (NONE) from missing data. Add optional exact original status to internal PlanFacts, keep missing status unavailable and all finite-price/stop constraints, reject contradictory types/status/price. Native status must come from the original actual risk context, never a None-to-NONE guess. No public gate wire, approval seal, risk limit/formula or function move. Evidence: .cache/p6-full-closure/p5-plan-liquidation-none-20261107/CLAIM.json. Next: exact source/fixture contract preflight, two-file implementation and meaningful focused controls, independent review, samePR134 integration. Native/default/phase acceptance remains open.')
def handoff(raw):
    lines=raw.splitlines();now=next(i for i,l in enumerate(lines) if l.startswith('## Now'))
    prefix='- **P5 E2 no-liquidation planning input CURRENT'
    ids=[i for i,l in enumerate(lines) if l.startswith(prefix)];assert len(ids)<=1
    current='- **P5 E2 no-liquidation planning input CURRENT:** '+status
    if ids:lines[ids[0]]=current
    else:lines.insert(now+2,current)
    prefix='| P5 E2 no-liquidation planning input |';ids=[i for i,l in enumerate(lines) if l.startswith(prefix)];assert len(ids)<=1
    row=prefix+' Root author / P6 reviewer / UID producer | '+status+' |'
    if ids:lines[ids[0]]=row
    else:
        table=next(i for i,l in enumerate(lines) if l.startswith('| ---') or l.startswith('|---'));lines.insert(table+1,row)
    i=next(i for i,l in enumerate(lines) if l in {'## Summary for the user','## ملخص للمستخدم (Arabic summary for the user)'})
    end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## '))
    lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]
    lines.insert(i+2,'- ROOT ربط التشغيل موزع على ملفات محددة بعد مراجعة المسار كاملًا. أصلح تمثيل نتيجة المخاطر التي تثبت عدم وجود سعر تصفية، مع بقاء البيانات الناقصة مرفوضة؛ المساعدان يربطان مصدرها الأصلي والمحركات، وإثبات الصلاحيات المثبتة مستمر.')
    return '\n'.join(lines)+'\n'
assert not git(ROOT,'status','--porcelain');head=git(ROOT,'rev-parse','HEAD')
p=ROOT/'docs/HANDOFF.md';old=p.read_text(encoding='utf-8');new=handoff(old)
assert p.read_text(encoding='utf-8')==old and git(ROOT,'rev-parse','HEAD')==head;p.write_bytes(new.encode('utf-8'))
for args in [['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: claim exact no-liquidation planning input correction'],['git','push','origin','main']]:subprocess.run(args,cwd=ROOT,check=True)
main=git(ROOT,'rev-parse','HEAD');assert git(ROOT,'ls-remote','origin','refs/heads/main').split()[0]==main
assert not WORK.exists();assert subprocess.run(['git','show-ref','--verify','--quiet','refs/heads/'+BRANCH],cwd=ROOT).returncode==1
subprocess.run(['git','worktree','add','-b',BRANCH,str(WORK),BASE],cwd=ROOT,check=True)
for name,pin in claim['pins'].items():assert hashlib.sha256((WORK/name).read_bytes()).hexdigest()==pin
(WORK/'docs/HANDOFF.md').write_bytes((ROOT/'docs/HANDOFF.md').read_bytes())
for args in [['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: claim original risk no-root planning distinction before code'],['git','push','origin',BRANCH]]:subprocess.run(args,cwd=WORK,check=True)
branch=git(WORK,'rev-parse','HEAD');assert git(WORK,'ls-remote','origin','refs/heads/'+BRANCH).split()[0]==branch
(Q/'CLAIM_COMMIT.json').write_text(json.dumps({'status':'MAIN_AND_BRANCH_CLAIMS_PUSH_VERIFIED_BEFORE_SOURCE','main':main,'branch_head':branch,'claim_sha256':hashlib.sha256((Q/'CLAIM.json').read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'main':main,'branch':branch,'status':'CLAIMS_PUSH_VERIFIED_BEFORE_CODE'}),flush=True)
