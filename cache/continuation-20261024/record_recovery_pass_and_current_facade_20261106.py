from pathlib import Path
import runpy,json,hashlib
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked']
e=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/revoked-recovery-20261106'
d=json.loads((e/'native-remedy/P6-REVOKED-RECOVERY-REMEDY-4-X86-result.json').read_text(encoding='utf-8'))
assert d['qualified'] and d['exit']==0 and not d['before'] and not d['after'] and d['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':4}
assert d['log_sha256']=='e3cb1ee3b03bfcc699f6f6e5e26b1b0c03abdb754e3fbfd754e64da613cfaf6f'
review=e/'INDEPENDENT_SOURCE_REVIEW_PARENT.json';assert hashlib.sha256(review.read_bytes()).hexdigest()=='41fa93dd34b6d836f6880dc2f03f4f771597dc768463c99cc79d8b61e31a3dd4'
note=(' Narrow REVOKED recovery component now SOURCE_REVIEWED/NATIVE_X86_FOCUSED_GREEN: test-only7450 causal4 allFAILf0832c33 on2309GitZIP5a8b held; '
 'unchanged strict Domain rejects revocation-only fields copied into UNKNOWN. Minimal source31832cdb1e4c296309f18762596aa638799a7409 changes ONLY recover projection '
 'reason=None/context_retirement=None, retains original REVOKED predecessor bytes/hash/reason/uncertainty/resultNone and every native guard. '
 'Independent nonauthor sourceIR41fa93dd CLOSED0 inverse/alloldAST/assertions held; hostRuff/format/mypy1GREEN. '
 'FAILED4-only remedy ACTUAL4PASS/loge3cb1ee3b03bfcc699f6f6e5e26b1b0c03abdb754e3fbfd754e64da613cfaf6f onactual31832/full2309GitZIPc68603db source/ZIP/imagebeforeAFTER held/nativeX86Py3148/strict0other. '
 'Real journal/contextretirement +freshOwner recover/replay retains alloldprefix, providerdebtHELD/no retry/activation/adoptedlease/new outbox/file recreation, strictreadroundtrip and secondrecoveridempotent. '
 'Synthetic HUMAN DATA is not Root authentication/no-spawn authority. Original4RED retained, no wholephase/gate upgrade; current affected integration/architecture/ARM/sourcefullgates/finalintegratedbatchreview/verifiedmerge/release stillOPEN. '
 'Separate claimed UNKNOWN+NOT_STARTED interoperability debt aa791 remainsOPEN; no inventedcleanup/claimdeletion or debtclear.')
out={}
base=(W/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines(); replacements=[]
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 old=next(x for x in base if x.startswith(prefix)).split(' Root CLAIM active narrow REVOKED recovery repair:')[0].rstrip(' |')
 old=old.replace('CURRENT overall review assembly 360938d9a749dd0d439107cf1b481685d6db518e','CURRENT overall review assembly 31832cdb1e4c296309f18762596aa638799a7409')
 old=old.replace('Claimed UNKNOWN+NOT_STARTED codec mismatch aa791 and recovered REVOKED-field observation remain HELD/OPEN.','Claimed UNKNOWN+NOT_STARTED codec mismatch aa791 remains HELD/OPEN; the distinct REVOKED recovery projection has now been repaired and verified as bounded below.')
 old=old.replace('latestmain union6cf701 input/new-source qualification is now running;','latestmain union6cf701 Tools+10architecture GREEN, currentunionfull b890907 RUNNING;')
 old=old.replace('native36 turn pending,','actual native36=31PASS5FAILb201 at broker preconnect filesystem-target frontier; UID owns confined fixture-only repair,')
 replacements.append((prefix,old+note+(' |' if prefix.startswith('|') else '')))
out['pr48']=h['update'](W,c(W,'git','rev-parse','HEAD'),'docs: qualify four repaired revoked recovery cases and preserve original failures',replacements,
 '- ROOT اجتازت الحالات الأربع بعد تصحيح استعادة الإلغاء، وثبت حفظ السجل الأصلي وبقاء منع إعادة التنفيذ ودَين التنظيف. المراجعة المستقلة للمصدر مغلقة؛ قبول المرحلة الكامل والفحوص المتكاملة ما زالت مفتوحة.')
out['main']=h['update'](R,c(R,'git','rev-parse','HEAD'),'docs: record bounded revoked recovery success on actual source',[(p,v.rstrip(' |')+' Branch result '+out['pr48']+'.'+(' |' if p.startswith('|') else '')) for p,v in replacements],
 '- ROOT أُغلق عطل استعادة سجل الإلغاء في نطاقه المحدد: أربع إخفاقات أصلية محفوظة، وأربع نجاحات للعلاج مع مراجعة مستقلة. العمل مستمر على التكامل والفحوص والإطلاق اللازم لإغلاق٥ و٦ كاملًا.')
(e/'TERMINAL_PASS_RECORD.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
