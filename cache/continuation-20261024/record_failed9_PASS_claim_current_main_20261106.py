from pathlib import Path
import hashlib
import json
import runpy
import shutil

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
A=R/'.cache/continuation-20261024/linux-archives/P6-FAILED9-76EE-20261106';label='P6-REMAINING-FAILED9-ONLY-ARM'
raw=W/'.cache/linux-gate'/label/'run-0001'
result=json.loads((A/(label+'-result.json')).read_text(encoding='utf-8'))
summary=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert result['head']=='76ee875d79e3eb2f529c5eecc1f0ec8f7c6a788c' and result['exit']==0
assert result['source_archive_identity_held_before_after'] is True
assert result['log_sha256']=='3315e8903a0d9d85f52ff0dc8636842d5b593af77a6391c2604a58da08b976cb'
assert summary['verdict']=='GREEN' and summary['router']['removed'] is True
assert summary['steps']['pytest-B']['report']['outcomes']=={'passed':9}
out=A/'native-remedy-terminal';out.mkdir()
for p in raw.iterdir():
    if p.is_file():shutil.copy2(p,out/p.name)
shutil.copy2(A/(label+'.log'),out/'wrapper.log')
claim={'owner':'Root01a187fc / UID current-main input qualification / win-naji',
 'existing_branch':'claude/p6-attestd-runkinds','current_source_head':result['head'],
 'merge_base':'af6a47350a6559883945c34a1d4b13160a835435',
 'target_main':'4f5f03170a27b13e706e382da2ae5fb9b8016ff2','upstream_paths':51,
 'work':'BEFORE main integration qualify changed package/grant/doc/config inputs; reuse accepted frontiers; preserve all own source; ordinary --no-ff only, save3HANDOFFstages; production semanticconflict STOP; Root sole integrator.',
 'next':'affectedarchitecture BEFOREexpensivefullgate aftercurrentdependencyintegration; no unchangedcomponentreplay',
 'phase_acceptance':False}
(out/'ROOT_CURRENT_MAIN_INTEGRATION_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
status=('Actual SAME PR48 source76ee875d7 /2284Git/ZIP04b75d1: ONLYremaining9 actualARM ALL9PASS/log3315e89, strictGREEN/aarch64/Py3.14.8/source+ZIPprepostheld/native2283/bootstraponlyoriginalrefusal/removedtrue. '
 'TwoWHOLEfixtures e261/9376 adopted afterIR6b28/8ae5; production/schema/budgets/asserts unchanged. Earlier89641=32P9F/log201d andb715344=320P24F/log4776 preserved as historicalRED; checkpoint17affected+publicationoracle alreadyPASS. '
 'Alloriginal24 failures now have actual remedy passes across qualified focusedruns, not a fresh344/fullgate GREEN. Image4PASS e366/helper51/p6Root51/publisher15 retainedbounded; no unchangedreplay. '
 'BEFOREnextintegration Root claims SAMEbranch current-main51 upstream inputs vsbaseaf6/target4f5; UID exactinput qualification, Root sole ordinaryintegrator, ownsource preserved,3HANDOFFstages saved ifconflict; semanticcodeconflictSTOP. '
 'Reuse accepted frontiers/reviews; affectedarchitecture afterdependencyintegration precedesexpensivefullgate. Rootmanual4+publisher7 causal/remedyx86 jobs queuedshared6slots; no ARMRoot/factoryproof. '
 'FullTools+A+B/mutations/integrated batchreview/verifiedmerge/imagefullbinding/release/deploy remainOPEN. ExistingCore retained_action/claim/lateACK andUIDowner-local retention are real; missingdurableRoot ACK-loss/restart readonlylookup contractc611 stillpreflight/uncoded. '
 'ActualCoreRW/RootROoperationscategory/nativeClock/Rootfactory and eligibleofficialLOGOUTcapture registration missing (audit064043); no nativecapturefromunitDATA. Claude10 releasedpaths exclusive. Full5/6OPEN; DRAFT/noautoMerge.')
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
records={}
for work in (W,R):
 records[str(work)]=api['update'](work,api['checked'](work,'git','rev-parse','HEAD'),
  'docs: qualify all remaining native failures and claim current-main integration',[
   ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; PR48DRAFT):** '+status),
   ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / UID currentinputs / E11lookup / p6captureaudit / win-naji; PR48DRAFT | '+status+' |')],
  '- ROOT الحالات التسع نجحت على الراوتر؛ فشل24 السابق عولج بفحوص مخصصة، دون ادعاء بوابة كاملة جديدة. نؤهل آخر main قبل دمجه وفحوص التكامل الأوسع. بوابات٥/٦ والمراجعة والنشر النهائي واسترجاع نتيجة Root وتسجيل التقاط LOGOUT ما زالت مفتوحة، وتقسيم كلاودي مستمر بلا إعادة للشغل.',
  cleanup_root_summaries=True)
(out/'HANDOFF_RECORDS.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
