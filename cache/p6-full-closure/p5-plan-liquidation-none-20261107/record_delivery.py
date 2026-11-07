from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p5-plan-liquidation-none';Q=Path(__file__).resolve().parent
def git(work,*args):return subprocess.check_output(['git',*args],cwd=work,encoding='utf-8').strip()
source='37830a7191d231b8f7b774cfbc3bcf1acba24f2b'
result=json.loads((Q/'RESULT.json').read_text(encoding='utf-8'))
assert result['source_head']==source and result['qualified'] is True
assert result['actual_report']['outcomes']=={'passed':65}
assert result['after']==[] and result['own_remaining_containers']==[]
assert result['raw_log_sha256']=='fafcd81d9fb3455211ae7aaafe82f90057b230cb9fc7076959e0910227177289'
review=Q/'INDEPENDENT_WHOLE_SOURCE_REVIEW_P6.json'
assert hashlib.sha256(review.read_bytes()).hexdigest()=='769730debc7019aa2f8a77bfbd8d4f53ebddee99f4507af1682b61770b8f01bd'
handback={'status':'BOUNDED_PURE_E2_MODEL_DELIVERED_SAME_PR134','source_head':source,'branch':'codex/p5-plan-liquidation-none','scope':['src/trader_domain/exec_plan.py','tests/unit/execution/test_plan.py'],'actual_native_x86':{'passed':65,'raw_sha256':result['raw_log_sha256'],'files':2208,'zip':'f3263d7a32f2424c94a6d8854fffec1b2776c8d3c16581ac934770775f2b81f3','after':[],'own_label_remaining':[]},'independent_source_review_sha256':hashlib.sha256(review.read_bytes()).hexdigest(),'static':'Ruff/format/mypy2 GREEN','contract':'Optional internal exact LiquidationStatus, defaultNone. UnknownNone price remains refused. NONE+absent price is coherent DATA; PRICE+positive finite price retains bounds. Other states/types/pairs refuse. All old named test nodes unchanged.','native_producer_constraint':'No inferred NONE from missing price; require original source-bound risk status or exhaustive approved-path proof. No native positive/source authority from pure tests.','candidate_compatibility':'Pure PlanFacts JSON omission remains decodable with unavailable default. Unreleased native-origin-v1 facts without the new field fail current canonical roundtrip and stay HELD. Old bytes remain preserved; no rewrite/autoheal/transparent historical-origin compatibility claimed.','next':'UID ordinary integration/current original risk-result status binding; P6 actual origin/protection qualification; current whole x86/ARM/integrated review before merge.','phase_accepted':False}
(Q/'INTEGRATION_HANDBACK.json').write_text(json.dumps(handback,indent=2)+'\n',encoding='utf-8')
status=('The narrow pure E2 model correction is delivered on source37830a719. Whole affected planning module passed65 on original Linux B, no skips/deselections/failures; rawfafcd81d9fb3455211ae7aaafe82f90057b230cb9fc7076959e0910227177289, full2208 and ZIPf3263d7a. Source/index/all physical files/frozen archive/caller/image held, owned container retired. Ruff/format/mypy2 pass. P6 whole two-file review CLOSED0 (769730de). All old named test nodes remain exact. Internal optional LiquidationStatus distinguishes known NONE from unavailable; finite stop, side and mark bounds remain. UID is released to ordinary samePR134 integration and must supply actual original risk status, not infer it from absent price. Pure JSON omission is decodable; older unreleased native-origin candidate facts fail current canonical roundtrip and remain HELD, without rewriting them. Evidence .cache/p6-full-closure/p5-plan-liquidation-none-20261107/INTEGRATION_HANDBACK.json. Next: actual native risk-result/origin/protection integration, current full x86/ARM gates and review. No full default-factory, protection or phase acceptance.')
for work in (WORK,ROOT):
    head=git(work,'rev-parse','HEAD');assert not git(work,'status','--porcelain')
    p=work/'docs/HANDOFF.md';prior=p.read_text(encoding='utf-8');lines=prior.splitlines()
    for prefix,value in [('- **P5 E2 no-liquidation planning input CURRENT:','- **P5 E2 no-liquidation planning input CURRENT:** '+status),('| P5 E2 no-liquidation planning input |','| P5 E2 no-liquidation planning input | Root author / P6 review / UID actual producer | '+status+' |')]:
        ids=[i for i,l in enumerate(lines) if l.startswith(prefix)];assert len(ids)==1;lines[ids[0]]=value
    i=next(i for i,l in enumerate(lines) if l in {'## Summary for the user','## ملخص للمستخدم (Arabic summary for the user)'})
    end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## '));lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]
    lines.insert(i+2,'- ROOT تخطيط الأوامر اجتاز65 اختبارًا بلا إخفاق ومراجعته مغلقة. سُلّم إصلاح تمثيل نتيجة المخاطر للربط بمصدرها الأصلي؛ التشغيل المتكامل وتهيئة الخزنة وقبول المراحل ما زالت مفتوحة.')
    assert p.read_text(encoding='utf-8')==prior and git(work,'rev-parse','HEAD')==head;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
    branch=git(work,'branch','--show-current')
    for args in [['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: deliver known-no-root planning model after whole module passes'],['git','push','origin',branch]]:subprocess.run(args,cwd=work,check=True)
    committed=git(work,'rev-parse','HEAD');assert git(work,'ls-remote','origin','refs/heads/'+branch).split()[0]==committed
    print(json.dumps({'branch':branch,'head':committed,'status':'PUSH_VERIFIED_DELIVERY'}),flush=True)
