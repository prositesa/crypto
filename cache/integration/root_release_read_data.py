from pathlib import Path
import hashlib,json,subprocess
from datetime import UTC,datetime
R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-read-v1/read-data-contract-v1'
p=Q/'READ_SET_AND_AUTHORITY_PREFLIGHT_E11.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='3d5547f9fb35c73bb2d744aad5a92d974e172d056288f8ebe71de1b1c2d38692'
d={
 'grade':'SOURCE_LEASE_RELEASED_NOT_NATIVE_OR_ACTIVE_ACCEPTANCE',
 'owner':'E11 SAME149/currentREAD integration / Root review-native',
 'base':'a07aa3a90591dfba68bc38134966cf13c9d7076c (native29PASS, coherentf92READ supplier)',
 'source_nodes':{'src/trader/risk/native_paper.py':['NativePaperWork.check READ-only rootcomparison'],'src/trader/risk/paper_config.py':['NativePaperConfigurationOwner.observe_native_read optionalobservation branch']},
 'new_whole_test':'tests/unit/service/test_native_paper_read_data.py',
 'contract':'READ may return actual committed Source2 DATA across actual clock/market-only Root children ONLY samehead plus SAMEbooks/receipts/contexts/records, originalnativeOwner/task/backend/registry/config/deadline and exactphysicalSource-return/publication/economiccut checks. Preserve original shortcircuitorder/singleactual_capture_root atoriginalclause; READ accountedRoot forbidden. All nonREAD DECISION/ENTRY/EXPIRY/STATE and futureJOURNAL retain original fullRoot identity guard.',
 'configuration':'Authenticated volatile-only stalecfgobservation becomes ABSENT, no rebase/permission/changedepoch proof. begin_native_read retirement/debt preserved; malformed/foreignproof/root/epoch/Task/deadline remainoriginalrefusal. capture/check_executable remainstrict currentRoot, Plans andEngine fullRoot checks untouched. Preserve existing bounded Engine retry opportunity; no new retry.',
 'controls':'Actual originalClockservice.invalidate whileheldsameWriter READ; actual wiring.paper_runtime/marketpublisher changes genuinechild; Source2/ledger/pubcut exact andowneropen butcfgcaptureUNAVAILABLE/observationabsent. StableRoot originalcurrentcfgACTIVE; changedfinance/pubcut/result/foreignowner/task/epoch/deadline refusal. No fakeRoot/callback/hosttime/timeout oracle. Original registeredlong functionalsetup.',
 'not_closed':'Original genuine finalACTIVE case stricteroracle remainsOPEN unless actualcurrentcfgproof exists; never lower it or promote DATApositive toapprovedENTRY/fullphase. Runtime/defaultfactory/4healthfacts/native/gates/review/merge debt explicit.',
 'coordination':'Claim isolated codex/p5-paper-read-data branch/temporaryW beforecode, samecanonicalcache/sharedmemory. UID JOURNAL same native_paper.py separatebranch: onlyREAD check vsJOURNAL newnodes; preservebothordinarymerge/conflictstages, no simultaneoussameWedit. No implicit Store/Runtime/Engine/Plans/clock/finance lease; concreteaddendum ifrequired.',
 'next':'CurrentPG/ONEintegratedsource review/Rootnative. No authornative or productionchanges.'
}
out=Q/'ROOT_READ_DATA_SOURCE_LEASE.json';out.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8',newline='\n');sha=hashlib.sha256(out.read_bytes()).hexdigest()
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO E11/UID/CLAUDE/RECON/ROOT: RELEASE committedREAD DATA source under ROOT_READ_DATA_SOURCE_LEASE SHA{sha}/actualreadset3d5547f9/control3b443792. E11isolateda07branch ONLY Work.check READ5financeparts+singleoriginalRootlookup andpaper_config.observe_native_read authenticatedvolatile-onlyoptionalabsence, NEWwholeactualclock/market heldWriter controls. All actualpub/cut/return/caller/task/config/epoch/deadline guards andnonREAD fullRoot strict; no rebase/cfgpermission/newretry/SourceAPI/Runtime/Storechange. FinalgenuineACTIVEoracle staysstrictOPENuntilgenuineproof; DATAreadnotapprovedENTRY. UIDJOURNALdifferentbranch sameNativefile isolatedscopes/preserveordinarymerge. Claim+syncbeforecode/currentPG/ONEreview/Rootnative required. Rootconsumerper-readguard addresseslifetimeOPEN1; native29boundedPASS retained.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
assert h.read_text(encoding='utf-8')==old
h.write_text(new,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Release audited committed PAPER read scope remedy'],cwd=R,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=R,check=True)
print(sha)
