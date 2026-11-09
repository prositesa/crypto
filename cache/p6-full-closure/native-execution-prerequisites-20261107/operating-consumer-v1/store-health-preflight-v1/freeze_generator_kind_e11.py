from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-store-health'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
D=Q/'generator-donor-remedy-v1'
proof_path=D/'SOURCE_PROOF.json'
assert hashlib.sha256(proof_path.read_bytes()).hexdigest()=='8559efd0ea77cd8157a89716e81a000a47bbeabf135178480f80f3975dee2085'
proof=json.loads(proof_path.read_text(encoding='utf-8'))
assert hashlib.sha256((W/'tests/unit/store/test_native_store_health.py').read_bytes()).hexdigest()==proof['test_sha256']
static=json.loads((D/'FOCUSED_STATIC_RESULTS.json').read_text(encoding='utf-8'))
assert all(item['status']=='fulfilled' and item['value']['exit_code']==0 for item in static['results'])
(D/'SYNC_STATUS_E11.json').write_text(json.dumps({'invocation':28282,'result':'LOCK_HELD','known_existing_holder':'Root reported175264 live doingIO; no override/kill/second invocation','mirrors':'UNCONFIRMED','utc':datetime.datetime.now(datetime.UTC).isoformat()},indent=2)+'\n',encoding='utf-8')
old=Q/'SOURCE_PROOF_E11.json'
prior=Q/'SOURCE_PROOF_4DA_BEFORE_GENERATOR_REMEDY.json'
assert not prior.exists()
prior.write_bytes(old.read_bytes())
x=json.loads(old.read_text(encoding='utf-8'))
assert hashlib.sha256(old.read_bytes()).hexdigest()=='a89e2a9ed7e484be33065660a4aa9517b36552e4a94dff8be143e0d65c7380fc'
x['grade']='ACTUAL_NATIVE17_RETAINED_TEST_ONLY_FIXTURE_REMEDY_STATIC_GREEN_NATIVE21_UNRUN'
x['new_tests']['tests/unit/store/test_native_store_health.py']=proof['test_sha256']
x['native_current']={'original_source':'4da330f45aa9f31a61938276ac22e4f02f9303e7','actual':'17PASS1fixtureFAIL20uncollected/CLEAN','root_label':'ROOT-STORE-HEALTH38-4DA-ARM','cause':'Native3.14.8 plain donor Code kind mismatched original generator BEFORE subject','remedy':'generator-donor-remedy-v1/SOURCE_PROOF.json','remedy_sha256':hashlib.sha256(proof_path.read_bytes()).hexdigest(),'all7_product_bytes':'EXACT4DA','old17':'Retained; no payload/guard/budget changes; wholemodule inverse except only donor selection +new helper/import and Codekind preflight exact','next':'Root ONLY failed1+uncollected20=21 after currentPG/SAME fixture delta review; no17 replay','native_after_fix':'UNRUN'}
x['checks']={'ruff10':'CURRENT_TEST1_GREEN_PLUS9_QUALIFIED_BYTEEXACT4DA','format10':'CURRENT_TEST1_GREEN_PLUS9_QUALIFIED_BYTEEXACT4DA','mypy10':'CURRENT_TEST1_GREEN_PLUS9_QUALIFIED_BYTEEXACT4DA','native':'Original17PASS1fixtureFAIL20uncollected retained; fixed21UNRUN','current_default_PG':'NEXT'}
x['limits'][0]='Current fixed21 native/currentPG and same fixture delta review remain pending; originalwhole38RED retained. Root earlier integrated product review reused only at exact4da product bytes.'
old.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
current_sha=hashlib.sha256(old.read_bytes()).hexdigest()
hf=W/'docs/HANDOFF.md'; b=hf.read_bytes(); text=b.decode('utf-8')
line=next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT STORE_HEALTH '))
now='E11 / e11_takeover / win-naji CURRENT STORE_HEALTH GENERATOR_DONOR_TEST_ONLY_REMEDY_STATIC_GREEN_NATIVE21_UNRUN_RETAIN17. Source proof '+current_sha+'; measured4da ARM17PASS1fixtureFAIL20uncollected/CLEAN preserved with raw/receipt. Failed transaction_body stopped at plain/generator Code assignment warning BEFOREproductsubject. New matching generator donor, retained closure-count guard and explicit generator/coroutine/async-generator bitmask preflight; all original payloads/assertions/guards/budgets and all7product files byteexact4da. WholeNEWtestmodule inverse exact except one donor-choice/new helper/import+2preflight statements; HOST compile-only flags32/freevars0 not nativeacceptance. Changedtest Ruff/format/strictmypy1GREEN; other9 checkedinputs exact4da. SourceRoot integrated product review reused; SAMEfixture delta review/currentPG then Rootfailed1+uncollected20 ONLY21 next, preserve17 andwhole38RED/no passedreplay. Existinglesson59 updated in samefix; no warningsfilter/product change. PR165 staysDRAFT/dependency0d6/fullgates/default/ENTRY/5/6/merge/deployOPEN. Normal sync28282terminalLOCK_HELD/existingholder175264live/mirrorsUNCONFIRMED/nooverride; noauthornative.'
assert text.count(line)==1; text=text.replace(line,now,1)
row=next(line for line in text.splitlines() if line.startswith('| P5 native Store integrity and audit operating facts |'))
newrow='| P5 native Store integrity and audit operating facts | E11 source / Root review+native / win-naji / PR165 DRAFT | Generator donor TESTONLY remedy static1GREEN, proof'+current_sha[:8]+'; all7product+other9inputs exact4da. Actual17PASS1setupFAIL20uncollected/CLEAN preserved; donor now correctgenerator-kind/closure and kind preflight, no warningfilter/guard/budget change. CurrentPG/SAMEfixture review then ONLY21 Rootnative; retain17/no fullphase/merge/deploy claim. |'
assert text.count(row)==1; text=text.replace(row,newrow,1)
oldsum=next(line for line in text.splitlines() if line.startswith('- فحص صحة التخزين على الراوتر نجح في١٧حالة'))
newsum='- فحص صحة التخزين على الراوتر نجح في١٧حالة ثم توقف في إعداد ضابط قبل فحص المنتج. صُحّح نوع دالة الاختبار فقط، وفحوصه الساكنة ناجحة؛ التالي إعادة الحالة الفاشلة والعشرين غير المنفذة فقط. النتيجة الكاملة ما زالتRED، ومسودةPR165 وإغلاق٥و٦الكامل باقيان.'
assert text.count(oldsum)==1; text=text.replace(oldsum,newsum,1)
assert hf.read_bytes()==b; hf.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','tests/unit/store/test_native_store_health.py','AGENTS.md','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Match the original generator kind in the native code donor control'],cwd=W,check=True)
subprocess.run(['git','push','origin','codex/p5-store-health'],cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W,text=True).strip()
print(json.dumps({'head':head,'source_proof_sha256':current_sha,'test_sha256':proof['test_sha256'],'retry21':'UNRUN','product':'ALL7_BYTEEXACT4DA'}))
