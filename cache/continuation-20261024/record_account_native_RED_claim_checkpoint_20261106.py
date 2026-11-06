from pathlib import Path
import hashlib
import json
import shutil
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
B=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
ARCH=ROOT/'.cache/continuation-20261024/linux-archives/P6-ACCOUNT-WIP-B715-FIRST-20261106'
RAW=WORK/'.cache/linux-gate/P6-ACCOUNT-WIP-B715-FIRST-ARM/run-0001'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(*args):return subprocess.check_output(args,cwd=ROOT,encoding='utf-8').strip()
summary=json.loads((RAW/'summary.json').read_text(encoding='utf-8'))
outer=json.loads((ARCH/'P6-ACCOUNT-WIP-B715-FIRST-ARM-result.json').read_text(encoding='utf-8'))
assert summary['verdict']=='RED' and summary['router']['removed'] is True
assert summary['steps']['pytest-B']['report']['outcomes']=={'failed':24,'passed':320}
assert outer['source_archive_identity_held_before_after'] is True and outer['exit']==1
assert summary['pack']=={'files':2283,'directories':184,'skipped':0,'refused':{'secret name':1}}
assert sha(RAW/'summary.json')=='310188302f609dc3ac7b89d73f3bb3050409b3757e4084dcb82ce193f4645c24'
assert sha(B/'implementation/e11/b715-first-triage/ROOTCAUSE_LEASE_REPORT.json')=='413aa60337df4cd1d2ec05fe836803635c3e4fd3f331ec7dd411e19cb0eb327a'
out=ARCH/'native-first-terminal';out.mkdir()
for name in ('summary.json','failures.json','observed-results.json'):
    if (RAW/name).is_file():shutil.copy2(RAW/name,out/name)
shutil.copy2(ARCH/'P6-ACCOUNT-WIP-B715-FIRST-ARM.log',out/'raw-router.log')
proof={'state':'FIRST_ARM_ACTUAL_RED320PASS24FAIL; NOT_PHASE_ACCEPTED',
       'frozen_head':outer['head'],'source_archive_identity_held':True,
       'archive_sha256':'386bb0c5bd5edc176afcba5939936d1e969ecebe0814795b8a7611d6f57b3313',
       'Git_source_files':2284,'execution_files':2283,'excluded_by_original_filter':['deploy/router/bootstrap.toml'],
       'original_head_metadata':summary.get('head'),'original_summary_unmodified':True,
       'native_machine':summary['machine'],'native_python':summary['python'],'router_removed':True,
       'raw_log_sha256':outer['log_sha256'],'summary_sha256':sha(RAW/'summary.json'),
       'causes':{'Core16':'New shared DATA INTENT fixture omits required nullable context_sha256/start_nonce/request/result. Actualproduction _record/recover supply them. Preserve schema/strictdefaults.',
                 'Core1':'Real production BrainJournal checkpoint writer and reader choose Legacy18 route for new ACCOUNT_OPERATION v1 kind; must use existing modern route without extending Legacy18. _day_for delegates writer.',
                 'UID7':'New control fixture legacy detector_id CLAUDE_AUTH_STATUS_JSON mismatches exact canonical CLAUDE_AUTH_STATUS_JSON_V1; task validation fails then correct cleanupunconfirmed refusal. Minimal data literal correction only.'},
       'next':'Only actual failed24 +new genuinelyaffected checkpoint/reopen/dayroll/legacy controls, no unchanged320 replay. Existing fullphase/gates/release OPEN.'}
(out/'ACTUAL_RED_DISPOSITION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
lease=['src/trader/agent/brain/journal.py','tests/unit/brain/test_journal.py']
pins={n:sha(WORK/n) for n in lease}
assert pins=={'src/trader/agent/brain/journal.py':'2fdf45d1dd52c953592ae067cb1b91f9ffca53147adec8a0c564d6d05acf69b4',
              'tests/unit/brain/test_journal.py':'a5ff6b5642469190e20fbd08e6d5eb50e106bc38611bb5ce5771abeec4687098'}
claim={'status':'PRECLAIM_BEFORE_REPAIR_SOURCE_EDITS','owner':'Root01a187fc/E11 child/win-naji',
       'base_head':'b715586a7bb497a7b0252e17f74f2edb451bdd94','additional_exact_paths':pins,
       'existing_lease_fixture':'tests/unit/brain/test_account_operation_current_rpc.py',
       'new_total_lease_paths':46,'contract':'Production shared checkpoint routing predicate used by _checkpoint and _check_checkpoint: new nonLegacy kind uses EXISTING modern format. Keep Legacy18/Domain/schema/allrecordformats unchanged. _day_for already delegates, no change unless actualneeded. Wholelegacy/journal/public append/checkpoint/reopen/dayroll oracles retained; appendmeaningfulactualpublicAPI controls. Shared new DATAfixture four explicitNone only; retain assertions/payloads elsewhere. Actual publicationhash failedtest remains unchanged. No sourcecontrolworker edit/hold relax.',
       'evidence':'ROOTCAUSE_LEASE_REPORT413a +actualnativeRED4776/3101, no missingAPIcounterfactual',
       'mandatory':'Separate cache fixproposal/sourceCAS/statics/independentreview then Root source+HANDOFF samecommit; rerun failed/uncollected+actuallyaffected only, original320 retained. No newscope beyondBrainB6/B7/SI4.7/newkindowner; no phase/gate/merge/deploy waiver.'}
(B/'ROOT_CHECKPOINT_ROUTING_CLAIM_20261106.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
assert not checked('git','status','--porcelain');head=checked('git','rev-parse','HEAD')
path=ROOT/'docs/HANDOFF.md';old=path.read_bytes();lines=old.decode('utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM'
i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
lines[i]=('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; SAMEPR48 WIPb715):** '
 'FIRST actualARM sourceb715/2284ZIP386bb0c5 TERMINAL RED320PASS24FAIL/log477642a1/summary31018830; aarch64Python3.14.8/strictremovedtrue. Officialexecution2283 exactpack, soleoriginalsecret-name refusal bootstrap.toml; originalheadmetadataunchanged, externalGit/source/archiveprepostheld. '
 'HostintegratedRuff/format/mypy41GREEN bounded. Newnativeall344 is notGREEN andnotwholephase. Actualcauses: Core16 requirednullable4None missing insharedDATA INTENTfixture; actualproduction _record/recovercomplete. Core1 REAL productionnewACCOUNT_OPERATION-v1 selectsLegacy18 checkpoint, writerANDreplayneedexistingmodern route. UID7 DATAlegacydetectorId mismatchescanonicalV4 thenvalidcleanupunconfirmed. '
 'Root reuses320PASS onlytheirscope; fix/rerunfailed24 plusnewactualaffectedcheckpoints/legacy/dayroll, neverwholesale344replay. UIDONLYWHOLEcontroltest canonicalDATAstringrepair; no productioncontrol/ACK/hold/timeout/assert relax. '
 'BEFORE E11repair Root extends44→46 exactpaths src/trader/agent/brain/journal.py +WHOLEtests/unit/brain/test_journal.py; existingWHOLEcurrent_rpc fixtureleased. Sharedmodernroutingpredicate mustserve writer/replay; _day_fordelegates; preserveLegacy18/Domain/schema/recordformats. Publicappend/checkpoint/reopen/dayroll regression, oldpublicationoracleunchanged. ClaimROOT_CHECKPOINT_ROUTING_CLAIM/triage413a. E11authorcacheonly, Rootsoleactualadopter. '
 'AllsourceIRs/pastbounded42/8/6Root/144/1443/P0 remainqualifiedonlytheirinputs. Currentcorrectedpublisherx86baselinesqueued; oldimagefixtureARM64711 active/pending onfrozenb715, UIDimagefixturewriterawaitactualfail. '
 'HelperV2scopeRootglobaltransportNoStart/sourceIR380e; per-providerbackenddebt/wholefindingintegrationOPEN. RootMANIFEST1b77 has295FILE/kindsPININVARdepsheld; imagefixtureoriginala31d remainsuntilactualoldwitness. '
 'Actualfullarchitecture/nativecausality/affectedlegacy/fullcurrentgates/mutations/oneintegratedbatchreview/verifiedmerge/release/deploy/Rootfactory/nativeClock/CoreRW-RootRO/category/captures/eligibleprofile/retainedlookup/full5/6 OPEN. SameusercontinuationNov6/no deadlineclosureclaim. Claude5independentrepairgoals disjoint, no duplicates; WIPnotready/autoMerge/deploy.')
rowprefix='| P6 genuine HUMAN LOGOUT/REMOVE producer |';i=next(i for i,x in enumerate(lines) if x.startswith(rowprefix))
lines[i]='| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11 checkpoint+Corefixture / UID controlfixture / p6Root | ActualFIRSTARMb715/2284ZIP386b RED320P24F/4776/3101/sourceheld/2283packbootstraponlyexcluded/removedtrue. Core16fixtureNone+1REALcheckpointLegacyroute; UID7canonicalDATAid. Root preclaim46 addsjournal.py+WHOLEtest_journal; modernwriter/replayroute only/noSchemaLegacy18relax; sharedINTENT4Nonefixture only. Failed24+actualaffectednext, no320replay. Rootfactory/topology/captures/currentwholegates/review/merge/release/deploy/full5/6OPEN. |'
marker='## ملخص للمستخدم (Arabic summary for the user)';i=lines.index(marker)
lines[i+2:i+2]=['- ROOT فحص الراوتر الجديد اكتمل:320 نجاحًا و24 إخفاقًا محفوظًا. عُزل23 خطأ في بيانات الفحوص وخطأ حقيقي في اختيار صيغة checkpoint؛ إصلاحاتها موزعة على أصحابها، مع حفظ الناجح وإعادة المتأثر فقط. لا تخفيف للصلاحيات أو المخطط أو حدود الفشل، ولا إعلان لإغلاق٥/٦.','']
assert checked('git','rev-parse','HEAD')==head and path.read_bytes()==old
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
assert checked('git','diff','--name-only')=='docs/HANDOFF.md'
for args in [('git','diff','--check'),('git','add','docs/HANDOFF.md'),('git','commit','-m','docs: preserve first ARM failures and claim actual checkpoint routing repair'),('git','push','origin','main')]:subprocess.run(args,cwd=ROOT,check=True)
actual=checked('git','rev-parse','HEAD');assert checked('git','ls-remote','origin','refs/heads/main').split()[0]==actual
print(json.dumps({'head':actual,'push_verified':True,'lease_paths':46,'native_result':'RED320PASS24FAIL','phase_accepted':False}),flush=True)
