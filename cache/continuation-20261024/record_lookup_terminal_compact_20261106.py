from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'implementation/root/lookup-failed8-v4';A=T/'native-preparation/committed0722'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
ordinary=json.loads((A/'P6-LOOKUP-FAILED8-0722-X86-result.json').read_text(encoding='utf-8'))
root=json.loads((A/'P6-LOOKUP-ROOT29-0722-X86/result.json').read_text(encoding='utf-8'))
assert ordinary['qualified'] and ordinary['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':8}
assert root['qualified'] and len(root['report']['controls'])==29 and root['exit']==0
tree=ast.parse((W/'scripts/linux_gate.py').read_text(encoding='utf-8'))
key=next(n.value.value for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='LABEL_KEY')
left=subprocess.check_output(['docker','ps','-aq','--filter','label='+key+'.label=P6-LOOKUP-ROOT29-0722-X86'],cwd=R,text=True).strip()
assert not left,'OwnedRoot29container still exists'
cleanup={'label':'P6-LOOKUP-ROOT29-0722-X86','docker_label_key':key+'.label',
 'matching_containers_after_exit':[],'observed_removed':True,'source_before_after_lists_are_not_CID_proof':True}
(A/'ROOT29_ACTUAL_CONTAINER_REMOVAL.json').write_text(json.dumps(cleanup,indent=2)+'\n',encoding='utf-8')
status=(
 'CURRENT SAMEPR48 productionimplementation7b556bdb7 +WHOLEfixture/MFrepair0722d7b17; latestdocs mayadvance, notmainmerged/DRAFT/notphaseaccepted. '
 'Frozen0722 full2309 GitZIP79886849/allGitblobverified/nooverlays; actual4fixture+oneFILEhash only, productionlogicEXACT7b556. Ruff/format/mypy4GREEN; CoreIRab87/UIDIRRoot literal4→8 inverse, all604Coreasserts/220oldtestAST andUIDoldpayload/asserts/budgets held; MF295kinds/PIN/INVAR/depsheld. '
 'FIRSTnew120 on7b556 X86=112PASS8FAIL/log4bfada; source/ZIP/imageheld. Core7 prerequisites/statusowner/modelDATA +UID1no-opnegative fixedONLY4WHOLEfixtures. FAILED8ONLY on0722 ACTUAL8PASS/loga3c4c1611c842a2c98b69970a1c03aced903cabe628ec15d0d121d7743ea5d21, no112replay/noinventedfresh120run. '
 'FIRSTRootFS29 on0722 ACTUAL29PASS/log403636d65998849a45070a2905474dabf8b723941d2906262a27e84f48fff1ea, officialRUN/sourceZIP/imageheld; actualownedDockerlabelcensus empty. ScopeONLYnativeX86RootprefixFS/canonical/stage/custody/replay, NOTactualCLI/UID1120/ARM/factory/Clock/release. Emptyretainedtar84ff notproofalone. '
 'Implementation29+serializedScope2/MF adopted7b556 afterIR928686/d3805d/425f30/c716; nativeSocket615 retained. Oneactualdeadline beforeCoreSettings/fullprefix/Bookdigest/reply +UIDhistory/Root/complete, historicalBoot/ns/expiryDATA separatefreshnativeClock, exactnativeowner/ProfileTable/originalaccount. LOOKUP onlylateUNKNOWN/CAS/fsyncACK, noRUNretry/APPLIED/activation/pendingrestore/TERMINALpromotion/debtclear. ExistingclaimedUNKNOWN/NOT_STARTED remainsHELD/OPENaa791d; recoverREVOKEDfieldcopy onlysourceobservation. '
 'SQL6+importgrant fixc188: native60ab ARM52=51PASS1FAIL/log24c1f7a1, sourceheld/pack2308bootstraponly/strictremovedtrue, canonicalrawrouter-receipts saved. Originaltwoarchitecturefailures PASSwithin51. OnlynewSafetySQL[open] failsBEFOREtargetentered[], exactcaughtprereqUNKNOWN per553e9527; no51replay/no fixture/environmentcauseinference. Nativecurrentmetadataarchitecture/MFqualification stillrequired afternewinputs. '
 'ActualARMwheelbytes retainedoffline-wheels/aarch64/wheels matchlock354351; officialcontext7b556 actual26/20router receipt40cb824d, notimagebuild/deploy. Image600528 wronghead keptUNQUALIFIED, aa94+9bdfa bind19pins; originalCLI2failures/pyc andRootownhardlinkrestoration allpreserved, guardsnotrelaxed. Finalcontextafterassembledparents stillrequired. '
 'Claude1219e951/12298c21 each2files source-reviewed/localA174/112/rawARM174/112 strictremovedtrue; fd8f60ab qualification finds BOTHnativeheadunknown/no retainedsource-pack binding. Preserveassertionpasses butidentityOPEN; closeonqualifiedassembledsource beforeanyreadiness/mainmerge, no blindGREENtransfer. Rootsoleordinaryparentintegration; twoSigninMFSHArows required. Claude29pin3paths release5b986cf unchangedbyRoot;31SOURCE_STACKING_RELEASED303493 withactual26contextavailable. Supervisor125KERNEL_SHA/entrypoint/PIDresidualsRoot-ownedOPEN. '
 'Prior344320P24F4776/4132P9F201d/failed9ALLPASS3315 historicalbounded, notcurrentwholegate. Rootpublisher7FS6aa3694 +manual4offlineschema b793/c088/IR7be5 reused; shielded-futurewarningb6ac notproofresourceloss. No unchangedP0/Root4/policy7/image4replay. '
 'NEXT currentassembled-source dependencyqualification+architecture/MF/nativeARM firstnewmetadata/authoritativefullTools+A+B/mutations/oneintegratedbatchreview/verifiedmainmerges. ActualE17/eligibleCLIcaptures/CoreRW-RootROmounts/Clock/Rootfactory/SI9/SI11-12 classifier+bundle/SIZE/release/deploy/full5/6OPEN. SI11cache15exact+2adapted+currentrelease_modeltests needed: neveroverwritePhase20release5cb70 witholdfa9; SI12c7b238 source/member+linecountcontracts unresolved, final200/400/800/40capsheld. '
 'P0formallyaccepted8638579/cleanupb4b/PA1 separately, finalproductimagesNOTdeployed. User9b139 explicitlyNOlaptopshutdown; architectureindependence doesnotauthorizepoweractions. NoLIVE/paid/signin/RouterOS waiver.')
records={}
for work in [W,R]:
 records[str(work)]=api['update'](work,api['checked'](work,'git','rev-parse','HEAD'),
  'docs: record corrected lookup and Root filesystem passes without phase upgrade',[
  ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; PR48DRAFT):** '+status),
  ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+status+' |')],
  '- ROOT اجتازت الثماني المصححة كلها، واجتازRootFS29 الأول؛ الـ112 السابقة لم تُعد. السياق26 ملفًا جاهز. إيصالا كلاودي174/112 ناجحان لكن ربط المصدرين يحتاج تأهيلًا في التجميع الحالي؛ لا تحويل لنتيجة جزئية إلى إغلاق المرحلة، ولا إطفاء للابتوب.',cleanup_root_summaries=True)
(T/'TERMINAL_FAILED8_ROOT29_HANDOFF_PROOF.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps(records),flush=True)
