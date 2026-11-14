"""Record actual partial type failure, independent P6 delta and PR body custody."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import json,hashlib,subprocess,os
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';D=R/'.cache/p5-factory-r9-first-type9';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest()
b=(D/'RESULT.json').read_bytes();assert sha(b)=='abc9559f1b49b4a3697bc39ecf77efbd61553b9b33d3ccace280286de61fd541';result=json.loads(b);assert result['process_exit']==2 and result['all_static2112_long_short_tools_metadata_identity']
out=(D/'MYPY.stdout.txt').read_text(encoding='utf-8');err=(D/'MYPY.stderr.txt').read_text(encoding='utf-8');assert 'INTERNAL ERROR' in err and 'paper_prepared.py:503' in err
errors=Counter(s.split(': error:')[0].rsplit(':',1)[0] for s in out.splitlines() if ': error:' in s);assert len(errors)==2
review=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-market-schema-actual2-test1-repair-v1/independent-root-review-v1/INDEPENDENT_TEST1_DOCS2_SOURCE_REVIEW.json';assert sha(review.read_bytes())=='29abef30f7bfcf37c048ec0ffca0b5863936ee14ba94d1232d8ebe9f09b51fcc'
assert sha((TA/'PR181_HYG101_URL2_BODY_READBACK.json').read_bytes())=='cd9bed771e23361b21c8912990c980536d15e52704c331757d1f53f629438700'
at=datetime.now(timezone.utc).isoformat();evidence={'at':at,'actual_type_result_sha256':sha(b),'source_freeze_sha256':result['frozen_source'],'ordinary_type_errors_before_checker_abort':dict(errors),'ordinary_type_error_count':sum(errors.values()),'mypy_internal_error':'paper_prepared.py503, Mypy2.4.0 exit2','other7_targets':'UNQUALIFIED_NOT_CLEAN_CHECKER_ABORTED','all2112_long_short_tools_metadata_held':True,'next':'Author fixes typed tuple witness/native constructor aliases and nullable identity-held references without Any/cast/ignore/tool change, then retry unqualified scope on frozen repair','phase5':'OPEN'}
p=TA/'F17_R9_ACTUAL_TYPE9_ABORT_DISPOSITION.json';p.write_bytes(json.dumps(evidence,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));eh=sha(p.read_bytes());updates=[]
for root in (W,R):
 p=root/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();i=next(i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s)
 lines[i]+=' CURRENT factoryR9-05freeze5f01/source10 changed9 afterc352 sourceproofrepairs: ACTUALstrict9 RED exit2 abc955/'+str(sum(errors.values()))+'regularerrors inparent+Prepared thenMypy2.4internal503, all2112/longshort/tools/metaheld. Other7 NOTclean/UNQUALIFIED; ownerfixes2typedwitness/nativeTupleCtor/nullableheldrefs, no tool/Any/cast/guardwaiver. C352OPEN4+tests2review8e95 historical retained, finalsource review/static/runtime remainOPEN. PR181 descriptionnowHYG101+URL2/currentpartialbounds, normalizedUTF8-LF readbackcd9/headb98OPEN-DRAFT/noAutoMergeverified. P6Meta202 repairedtest1+docs2 independentfiniteC0 29abef on e557/129a, other9RAW+allotherdeclarationASTheld; originalPG9f309 exit0/54held, actualfailed2-onlyx86windowreleased toP6/no44replay orfull46claim. Native3fixedpinned-wheelrecipe request staysSOURCE-onlywithinexact3/e188, no actualnetwork/build/nativeRootwindow; P6mustrecordfiniteactual2lock/backendpinsbeforecode.'
 for i,s in enumerate(lines):
  if s.startswith('| P5 genuine native PAPER input factory |'):
   lines[i]='| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | PhysicalR8c113 remains WIP; finalcacheR9-05freeze5f01/source10 changed9 afterc352OPEN4+test2repairs. Actualstrict9 REDexit2 abc955/'+str(sum(errors.values()))+'regularerrors parent+Prepared thenMypyinternal503; other7UNQUALIFIED/all2112+copies/tools/metaheld. Author repairs precise typedwitness/constructors/nullableheldrefs, no tool/guardwaiver; nextfrozenretry. Source/static/peer/runtime/defaultCoreOMS-admin acceptanceOPEN; owner5checkpoint5b7dheldforjoin. |'
  elif s.startswith('| Phase 5 full closure |'):lines[i]=s[:-2]+' Currentfactorytype9abc955 REDexit2/other7UNQUALIFIED afterinternal503; fixbeforeRuntime. |'
  elif s.startswith('| P6 actual market schema metadata producer |'):lines[i]=s[:-2]+' Repairedtest1+docs2 independentRoot finiteC0 29abef/currentPG9f309; failed2-onlyx86window authorized, runtimeoutcome pending/no44replay. |'
 updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
 p=root/'docs/evidence/phase-5/report.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();i=next(i for i,s in enumerate(lines) if s.startswith('Current checkpoint'))
 lines[i]+=' فحص الأنواع الفعلي للتسعة المتغيرة فيR9-05المجمدة5f01انتهىREDبخروج2abc955: '+str(sum(errors.values()))+'خطأ فيملفيriskالأب وPreparedثم خطأداخليMypy2.4عند503، مع ثبات2112مدخلا والأصل والنسخ والأدوات. الملفاتالسبعة الأخرى غيرمؤهلة ولا تُسجل ناجحة بعد توقف المدقق. يصحح المؤلف تعريف شاهدtupleواستدعاءالمنشئ والمراجع المحلية قبل المقارنة، دونAnyأوcastأوإعفاء أو تغييرالأداة. قراءةطلبالدمج الحاليةcd9تثبت حدودنتائج101واختباريالرابط، ولا قبول تشغيل أو مرحلة.'
 updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
for p,old,new in updates:assert p.read_bytes()==old
for p,old,new in updates:p.write_bytes(new)
for root in (W,R):
 subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','docs: preserve actual factory type abort and bounded review results','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
 print('COMMIT',root,subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,env=env,text=True).strip(),flush=True)
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:
 f.write(json.dumps({'at':at,'action':'actualFactoryType9_RED_exit2_checkerabort_other7unqualified_PR181bodycd9_P6boundedreview29abef','disposition_sha256':eh,'regular_error_counts':dict(errors),'phase5':'OPEN'},ensure_ascii=False)+'\n')
 f.write(json.dumps({'at':at,'action':'Root premature MYPY log read failed before capture completed; no outcome inferred; actualterminalabc955 now preserved','product_edits':False,'test_execution_from_failed_read':False})+'\n')
print('TYPE_ABORT_DISPOSITION',eh,'ERRORS',dict(errors),flush=True)
