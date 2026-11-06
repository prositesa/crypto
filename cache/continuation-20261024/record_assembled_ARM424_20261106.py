from pathlib import Path
import hashlib
import json
import runpy

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
A=R/'.cache/continuation-20261024/linux-archives/P6-ASSEMBLED-6215-ARM-20261106'
copy=R/'.claude/worktrees/p6-arch-review-60ab/.cache/linux-gate/P6-ASSEMBLED-6215-ARM/run-0001'
result=json.loads((A/'P6-ASSEMBLED-6215-ARM-result.json').read_text(encoding='utf-8'))
assert result['exit']==0 and result['source_archive_identity_held_before_after'] is True
summary=json.loads((copy/'summary.json').read_text(encoding='utf-8'))
assert summary['router']['removed'] is True and summary['complete'] is True and summary['verdict']=='GREEN'
assert summary['steps']['pytest-B']['report']['outcomes']=={'passed':424}
assert summary['steps']['pytest-B']['report']['deselected']==0 and summary['steps']['pytest-B']['report']['failures']==[]
dest=A/'router-receipts';dest.mkdir();hashes={}
for p in copy.iterdir():
 if p.is_file():
  data=p.read_bytes();(dest/p.name).write_bytes(data);hashes[p.name]=hashlib.sha256(data).hexdigest()
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
status=(
 'CURRENT assembledproduction source6215c30dee3dfced6385225d4baec10c94b953e9 (docsheadsadvance) SAMEPR48DRAFT/notmainmerged/notphasecomplete. Ordinary121mergec8f306b5(parent457504+9e951) and122merge6215(parentc8f+98c21) VERIFIEDGitHubMERGED INTO PR48reviewbranch only; twoSigninFILEsha b858/b971 refreshed, combinedRuff/format/mypy4GREEN. '
 'FIRSTqualifiedassembledARM65selectors ACTUAL424PASS/0fail/0skip/0deselect/logfce5017fd0916ec3c2ee006d2cdf6f188cb6bfa11eee309b9991ceff069d3c58, realGit6215/full2309ZIPcf626c36 pre+post/sourceheld, nativeaarch64Py3.14.8, strictremovedtrue. Pack2308/zero skips/bootstraponlysecret-name1. Innerheadunknown explicitly qualifiedbyactualregisteredGitHEAD/index/all2309source/ZIPchecks beforeAFTER; rawrouter-receipts savedcanonical. Scope correctedmetadata120 +signin4whole/attest3whole +MFboundary+fouraffectedarchitecture, wholecountsnotguessedbeforecollection. Oldstandalone174/112sourceidentitygapfd8f nowCLOSED_FOR_CURRENTASSEMBLYbyqualified424, oldrawheadersnotrewritten. Faulthandler2minASTstackdump preserved, actualpytestfinished424/strictGREEN; notkilledtimedout. '
 'Metadata implementation29+RootScope2/MF7b556/fixture5files0722 reviews928686/d3805d/425f30/c716/ab87/RootUIDliteralclosedSOURCE; allproductionlogic metadataheld, ordinaryold220tests/604asserts retained. EarliernewX86112P8F4bf +failed8only8PASSa3c4 qualifieddistinctruns, no112replay/no freshX86120claim. FirstRootX86FS29allPASS403636d6/sourceZIP/image/actualDockerlabelremoved proof; ONLYprefixFS/canonical/stage/custody/replay, no actualCLI/UID1120/ARMfactory/Clock/releaseauthority. '
 'ONEprotectedactualClockdeadline CoreSettings/fullprefix/Bookdigest/reply+UIDhistory/Root/complete, historicalrequesttimeDATA separatefreshcurrenttransport. LOOKUP onlylateUNKNOWN/CAS/fsyncACK; noRUNretry/APPLIED/activation/pendingrestore/TERMINALpromotion/debtclear. ClaimedUNKNOWN+NOT_STARTED unsupportedcodec remainsHELD/OPENaa791d; recoverREVOKEDfieldcopy sourceobservation unresolved. '
 'SQL6native60abARM52=51P1F24c1 sourceheld/strictremovedtrue, originaltwoarchfailuresPASSwithin51. OnlySafetySQL[open] failsBEFOREtargetentered[], caughtprereqUNKNOWN553e9527; Root/UID oneWHOLEdiagnosticclaim8c0, initialdiagIRc307 OPENoverflow-completeness, narrowv2fixauthoring, no newnative/no51replay/no budget/guardchange. LedgerPR106FULLR2INFRA728389 ToolsGREEN/A48075P1F DBWRITEFAILED/Bkilledunjudged remainsOPEN. '
 'Actual26fileARMwheelcontext7b556/receipt40cb retained4realwheels354351 fromofflinewheelhouse; no imagebuild/deploy. Wholefinalcontextmustrefreshafterfinalsourceparents; no Rootclock/topology/factoryacceptance. Priororchestrationpyc/hardlinks restoredwithallbytes/pins, failureskept/guardsnotrelaxed. '
 'Claude29pin3lease5b986cf+31SOURCE_STACKING303493 remainreleased, actualtyped26contextavailable; no Rooteditingreleasedfiles. Supervisor125KERNEL_SHA/entrypoint/PIDwrite+basefixturefailures remainRootqueue. Grok/Copilot/Kimi unattestedattestedkindABSTAIN INVALID_OUTPUT/stateNONE, genuineextractor/fallbackscopeheld, no weakenedattestation. '
 'NEXT actualremainingproducerrepairs/currentwholeTools+A+B/mutations/finalintegratedbatchreview/verifiedMAINmerge/actualE17+SI9/CoreRWRootROmounts/RootClockfactory/eligibleCLIcaptures/SI11-12classifier+bundle/SIZE/release/deploy/whole5/6. SI11Root/E11cache18claimed8c0 candidate028f readyindependentreview, preserveFN31/old7activationstates; SI12engineeringcontractsnotwaived. P0accepted8638579/cleanupb4b/PA1 separately, neverrepeatunchanged. No LIVE/paid/signin/RouterOS/powerauthorization; user9b139NOlaptopshutdown.')
replacements=[
 ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; PR48DRAFT):** '+status),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+status+' |')]
clp='- **P6 RELEASED REPAIRS CURRENT';cl=next(x for x in lines if x.startswith(clp))
cl=cl.replace('both PRs READY for Root adoption.', 'both sourcePRs VERIFIEDMERGED INTO PR48reviewbranch c8f306b5/6215c30d, notmain; newqualifiedassembledARM424 onactual6215 closesoldstandaloneheadbindinggapfd8f forcurrentassembly.')
cl=cl.replace('[29] renewal busy: needs a Root release of brain_clock_probe.py/brain_root_policy.py/test_image_context.py (coordinator sha pin chain) or Root adopts .cache/p6-full-closure/claude-renewal-busy-finding29/UNAPPLIED_PROPOSAL_finding29.patch.',
 '[29] renewalbusy Rootpin-only3pathlease RELEASED5b986cf on60ab; currentbaseassembled6215 publishesunchangedreleasedbytes. Continueowncoordinatorproposal/branch, no waitingforparentacceptance.')
cl=cl.replace('[31] reserved after Root\'s parent.', '[31] SOURCE_STACKING_RELEASED303493/reack5b986cf; actual26filecontext40cb+retained4ARMwheels available, fullcheckerconsumer stillClaude-owned.')
cl=cl.replace('nativelegs still notaccepted untilactualreceipt.', 'currentassembledARM424 nowqualified; fullphasegates/deployOPEN.')
replacements.append((clp,cl))
rp='| P6 released repairs [2][9][26,27][29] |';row=next(x for x in lines if x.startswith(rp))
row=row.replace('PR121/PR122 marked READY for Root adoption', 'PR121/PR122 VERIFIEDMERGED intoPR48reviewbranch c8f306b5/6215c30d only; currentqualifiedARM424 closesfd8f identitygap, no MAIN/phaseacceptance')
row=row.replace('Root adopts PR121/122/125 into PR48 with MANIFEST rows + KERNEL_SHA', '121/122 integrated+SigninMFSHA done; Root125KERNEL_SHA/entrypoint/PID+remaininggates next')
replacements.append((rp,row))
records={}
for work in [W,R]:
 records[str(work)]=api['update'](work,api['checked'](work,'git','rev-parse','HEAD'),
  'docs: qualify assembled ARM 424 and close component source-binding debt',replacements,
  '- ROOT نجح المصدر المجمع6215 على الراوتر424 حالة بلا إخفاق أو تخطٍّ، وبصمته مطابقة قبل الفحص وبعده والتنظيف مؤكد. أُغلق نقص ربط إيصالات121/122 للمصدر المجمع الحالي؛ PR48 نفسه والبوابات الكاملة وبقية ربط٥/٦ والنشر ما زالت مفتوحة.',cleanup_root_summaries=True)
(A/'QUALIFIED_ASSEMBLED_ARM424_HANDOFF_PROOF.json').write_text(json.dumps({'claims':records,
 'source':result['head'],'log_sha256':result['log_sha256'],'raw_receipt_hashes':hashes,
 'bounded_source_binding_closed':True,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'claims':records,'outcomes':{'passed':424},'phase_accepted':False}),flush=True)
