from pathlib import Path
import hashlib
import json
import runpy
import shutil

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
ARCH=ROOT/'.cache/continuation-20261024/linux-archives/P6-IMAGE-FIXTURE-F0FC-20261106'
RAW=WORK/'.cache/linux-gate/P6-IMAGE-FIXTURE-AFFECTED4-ARM/run-0001'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
result=json.loads((ARCH/'P6-IMAGE-FIXTURE-AFFECTED4-ARM-result.json').read_text(encoding='utf-8'))
summary=json.loads((RAW/'summary.json').read_text(encoding='utf-8'))
assert result['exit']==0 and result['source_archive_identity_held_before_after'] is True
assert result['log_sha256']=='e36693a7a72cfd2c1e13f7ed4b59b2cdf37838449f4c2bd68145c1d64a0e330a'
assert summary['verdict']=='GREEN' and summary['router']['removed'] is True
assert summary['steps']['pytest-B']['report']['outcomes']=={'passed':4}
out=ARCH/'native-remedy-terminal';out.mkdir()
shutil.copy2(RAW/'summary.json',out/'summary.json')
shutil.copy2(ARCH/'P6-IMAGE-FIXTURE-AFFECTED4-ARM.log',out/'raw-router.log')
record={'status':'BOUNDED_IMAGE_CONTEXT_FIXTURE4_NATIVEPASS; NOT_IMAGE_BUILD_OR_PHASE_ACCEPTANCE',
        'head':result['head'],'source_archive_identity_held':True,'source2284_pack2283_bootstraponlyexcluded':True,
        'removed':True,'log_sha256':result['log_sha256'],'summary_sha256':sha(RAW/'summary.json'),
        'old_actual_failure':'1FAIL657e retained onb715, no relabel','independent_review':'0f63640a18260961c2b867826f4989974d27134cd6c24e7742a8a4bd6645d561',
        'scope':'Only oldfailed1/newrequiredoperator andactual20input pure/reorderedcopy controls; oldwheels/lock/TARGET and61Assert held. Notfullimageidentity/wheels/bakedpermissions/nativeRoot/Rootfactory/deploy.'}
(out/'BOUNDED_REMEDY.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
status=('**P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; SAMEPR48):** '
 'ActualWIPcodeb715/44paths+hostRuff/format/mypy41GREEN, FIRSTARM320PASS24FAIL/log4776/summary3101 retainedRED/sourceheld/2284Git2283pack/bootstraponlyoriginalrefusal/removedtrue. '
 'Core17:16sharedDATAINTENT missingrequirednullable4None (actualprodrecord/recovercomplete),1REAL BrainJournal newv1ACCOUNT_OPERATION requires moderncheckpoint writer+reader routing. Rootclaim46 grants E11 journal.py+WHOLEtest_journal +existingcurrent_rpcfixture; Legacy18/Domain/schema/formats/oldpublicationoracle unchanged; newcachefixstaticsGREEN/finalfreeze-reviewpending. '
 'UID7 canonicalDATAidfix90e561 in3203 wasnecessarybutinsufficient: actualfailed7-only STILL7FAIL/log9347/sourceheld/removedtrue. SourcehostpureDATA diagnosis now Python-strict model_validate(JSONdict) rejects enum/tuple, whereas actualwire model_validate_json(canonicalbytes) accepts identicalpayload. UIDtinyfixtureproposal onlycanonicalJSONboundarypending; productioncontrol/ACK/cleanup/hold/budgets/asserts unchanged. No blindretry/320replay orfixture-onlyclosureuntilactualpass. '
 'ImageWHOLEfixturec652 adoptedf0fc afterold1FAIL657e/IR0f6360; FIRSTaffected4 actualARM4PASS/loge36693a7/sourceheld/2284Git2283pack/removedtrue. Exact20router/26output/operatorrequired/e17homes/f789operator; oldclock259b/wheels/lock/TARGET61asserts retained. Boundedfixtureproofonly, notimagebuild/identity/wheel/nativeRoot/topology/release. No unchanged4replay. '
 'Rootpublisher5a606 source/data15 included FIRST320 passes; explicitRootFS7/oldcorrectedcausalx86queued; p6Root51/helper51 boundedunitpasses retained, notrealRoot/CALL/LOGIN/backendapproval. CurrenthelperV2IR380e nativeRoot2UNRUN; per-providerdebt/wholefindingintegrationOPEN. '
 'Actualcurrentfullarchitecture/fullgates/mutations/oneintegratedbatchreview/verifiedmerge/release/deploy/nativeClock/Rootfactory/CoreRW-RootRO/contextcategories/capturedCLI/eligibleprofile/retainedmetadata-onlylookup/full5/6 OPEN. UnsupportedHELD/neverretainedRUNretry; sameoldfailurespreserved. Claude10releasedpaths exclusive; WIPnotready/noautoMerge.')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'))
heads={}
for work in (WORK,ROOT):
    heads[str(work)]=api['update'](work,api['checked'](work,'git','rev-parse','HEAD'),
      'docs: record native image fixture remedy and preserve unresolved control failures',[
        ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','- '+status),
        ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11Core / UIDfixture / p6Root | '+status+' |')],
      '- ROOT فحوص fixture الصورة الأربعة نجحت فعليًا على الراوتر؛ دليلها محدود بذلك النطاق. السبع بقيت حمراء بعد التصحيح الأول، والسبب التالي موثق دون تخفيف للمخطط أو الصلاحيات؛ إصلاح checkpoint قيد التثبيت. الـ320 محفوظة ولا تُعاد، ولا إغلاق٥/٦ أو نشر نهائي.')
(out/'HANDOFF_RECORDS.json').write_text(json.dumps(heads,indent=2)+'\n',encoding='utf-8')
