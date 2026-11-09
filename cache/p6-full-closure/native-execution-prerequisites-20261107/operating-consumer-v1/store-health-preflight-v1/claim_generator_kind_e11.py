from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-store-health'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
D=Q/'generator-donor-remedy-v1'
D.mkdir(exist_ok=True)
HEAD='4da330f45aa9f31a61938276ac22e4f02f9303e7'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==HEAD
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W,text=True).strip()
receipt=R/'.cache/integration/receipts/ROOT-STORE-HEALTH38-4DA-ARM.json'
raw=W/'.cache/linux-gate/ROOT-STORE-HEALTH38-4DA-ARM/run-0001/router-pytest-A.log'
observed=W/'.cache/linux-gate/ROOT-STORE-HEALTH38-4DA-ARM/run-0001/observed-results.json'
for p in [receipt,raw,observed]:
    (D/p.name).write_bytes(p.read_bytes())
x=json.loads(receipt.read_text(encoding='utf-8'))
assert x['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and x['exit']==1
assert "'passed': 17" in x['result_lines'][-1]
result={'grade':'ACTUAL_ARM_CLEAN_RED_FIXTURE_BEFORE_SUBJECT','source':HEAD,'label':x['label'],'passed':17,'failed':1,'uncollected':20,'native_python':'3.14.8','failure_selector':'tests/unit/store/test_native_store_health.py::test_changed_producer_or_observer_code_never_becomes_a_health_source[transaction_body]','cause':'Original contextmanager body is a generator; plain-function donor Code assignment triggers actual CPython DeprecationWarning-as-error before any product subject. No product guard/counter outcome for failed case.','receipt_sha256':hashlib.sha256(receipt.read_bytes()).hexdigest(),'raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),'repair_lease':'Root releases ONLY same new-test generator-kind donor/compatibility checks plus existing AGENTS lesson and task HF; no product/warnings filter/payload/assertion/budget changes, no native dispatch by author.','next':'Keep original17; static/currentPG/freeze/SAME review then Root failed1+uncollected20 ONLY21.','utc':datetime.datetime.now(datetime.UTC).isoformat()}
p=D/'ACTUAL_RED_AND_REPAIR_CLAIM.json'
assert not p.exists()
p.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'
b=hf.read_bytes(); text=b.decode('utf-8')
old=next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT STORE_HEALTH '))
now='E11 / e11_takeover / win-naji CURRENT STORE_HEALTH ACTUAL_ARM17PASS1FIXTURE_FAIL20_UNCOLLECTED_GENERATOR_DONOR_REPAIR_CLAIM. Original4da CLEAN ARM17PASS includes correctedS1/actualwrite/chain/recovery/initialCode controls; transaction_body failed BEFOREsubject because plain donor Code is not generator-kind under actualPy3.14.8 warning-as-error. Actualreceipt '+result['receipt_sha256']+' and raw preserved generator-donor-remedy-v1/ACTUAL_RED_AND_REPAIR_CLAIM.json. PR165 remainsDRAFT/dependency0d6, all7product bytes4da frozen. Root releases ONLY NEWtest propergenerator donor+Code-kind/closure preflight and existingAGENTSlesson/HF; no warningsfilter/guard/oracle/payload/budget change. Claim beforecode, next focusedstatics/currentPG/sourceinverse/SAME review then Root failed1+uncollected20 ONLY21; retain17 and originalwhole38RED, no native/wholephase/merge/deploy acceptance. Old sourceOPEN2/PG stages historical; native realROLLBACK I/O and broader affectedgates/default stillOPEN. No authornative or replay17/old44/104.'
assert text.count(old)==1; text=text.replace(old,now,1)
old=next(line for line in text.splitlines() if line.startswith('| P5 native Store integrity and audit operating facts |'))
row='| P5 native Store integrity and audit operating facts | E11 source / Root review+native / win-naji / PR165 DRAFT | Actual4da ARM17PASS1fixtureFAIL20uncollected/CLEAN; generator/plain Code mismatch BEFOREsubject. Claim test-only propergenerator donor/Codekind+closure check +lesson; all7product bytes4da fixed. Preserve17/wholeRED; next statics/currentPG/inverse/SAMEreview then ONLY21 byRoot. No default/ENTRY/deploy/5/6 acceptance. |'
assert text.count(old)==1; text=text.replace(old,row,1)
old=next(line for line in text.splitlines() if 'سبعة وثلاثون ضابطًا فعليًا جاهزة' in line)
summary='- فحص صحة التخزين على الراوتر نجح في١٧حالة ثم توقف في إعداد ضابط بسبب عدم مطابقة نوع دالة الاختبار للدالة الأصلية. الإخفاق سبق فحص المنتج، وبقيت٢٠حالة دون تنفيذ. إصلاح دالة الاختبار فقط قيد العمل مع حفظ كل النتائج؛ مسودةPR165 مفتوحة، وإغلاق٥و٦الكامل باقٍ.'
assert text.count(old)==1; text=text.replace(old,summary,1)
assert hf.read_bytes()==b
hf.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Claim the measured generator donor fixture correction'],cwd=W,check=True)
subprocess.run(['git','push','origin','codex/p5-store-health'],cwd=W,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
