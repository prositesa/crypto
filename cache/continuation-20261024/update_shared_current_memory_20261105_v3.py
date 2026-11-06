from pathlib import Path
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO')
path=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
original=path.read_bytes();text=original.decode('utf-8');lines=text.splitlines()
updates={
 '- PR108 Admin read isolation': '- PR108 Admin read isolation full current b44/2066ZIP44cf5121 TERMINAL RED: ToolsGREEN,A48152P3F/B48155P, each exactSI5targetskip; wholelog8e76/sourceheld. Branch4c201973b/main03647d3ae record full-terminal raws. Readonly cause4d267fd3: socket5s FIRSTready4bytes beforeAdmission; two DB_WRITE_FAILED beforeRESToutcome/foreignStoreassert, normalizedinnerclass lost; no establishedload/sourcecause. Next limitedpassivestage/originalerror/writerjobtelemetry preflight before sourcelease, no unchangedfullretry/budget/assert change. All14source/testpinsc161+11archEACH retainedbounded; originals104/105/107OPENuntil108actualverifiedmerge+completecontainment/CoreRuntime/kernelIO/full5/6.',
 '- PR106 ledger guard': '- PR106 ledger guard originalcb1FULL-R1 REDff7 remainshistoricalRED/causeCP3UNKNOWN. Reviewedwhole_single_writer097a/7b5 fixedexactROobserver2pin;43EACH and7mutants held. Actualmain256a ordinarymerged3dff/2061ZIPb73a with protectedguard4 unchanged. FIRST11arch+whole43+oldfailedCP3 now1443PASS EACH ARM6ac3358a/x8615cf38a2; CP3 nonreproduction notcausefix. Afterstrictbothhost/sourcequalification, fullR2 started on0a7/2061ZIP6722 with2060non-HANDOFF exact3dff, process76879/Tools+A+B pending. Branchdocs e48efca8/main8f04 recordactualbothlegs. SI9STUCKroot.sock-onlyinit/genesisvaultbinding/finalreview/verifiedmerge/fullP6OPEN.',
 '- H1 genuine Root DAC baseline': '- H1 genuine Root DAC actualOLD4dd+SOLE330fixture275c/2265ZIP8e5a/notpureGit runner126/prlimitPermissionDenied logf6f1e50b/sourceimageheld/retained76ff. Earlierb724BundleError BEFORE_DAC preserved. Solefixtureadoptb0f/c5be; SAME6 RootX86remedy ALLPASS log1b33e983/retaineda444254f on2271ZIPf73d, source/imageheld. OnlyactualRootDAC/probeFS inthrowawayx86, notARMRoot/fullreceiver/factory/releaseauthority. Docs429c/main3b3 recorded; do not rerun unchanged6.',
 '- PR48 hygiene': '- PR48 hygiene actualolde7043nativeFAILdd0c thenFILE4hashes+2rows289to291/test10to13 in7db. PIN/INVARIANT/deps/originalotherASTexact. FIRSTactualb0f144PASS EACH ARM0d3b5c9/x86ac62e5b9/sourceheld/removed. FullimageSOURCE_FILES/BAKED/wheels/contextprovenance notdone bycount13; sourcepreflightf714 proves7missinginputs/8bakedpaths incl2aliases/exact4wheels unbound. Claude receives scripts/container_checks.py+WHOLEtest exclusive AFTER Rootoperator/context parent; Root keepsbuilder/Docker/MANIFEST.',
 '- Genuine HUMAN LOGOUT/REMOVE producer current': '- Genuine HUMAN LOGOUT/REMOVE current43 disjoint virtualunion6ebdd235=Core16/UID12/p6Root7/Rootimage6/Scope2,27changed13new3unchanged; virtual2284 NOT native/frozen/production. ActualPR48source unchanged byproposals. V4contract6e8f/ACKb472/readyaddendum/private30000range1..300000 ONEdeadline remains. RootcancelACKaddendum: concurrent ownedCore-revoke+literalC; typed samehelper/result/request/claim/exactnativeACK only, separatephysical/Coredebts, noUNKNOWN/genericCOMMITTEDclosure/newercurrentclobber. MissingactualCoreRW/RootROoperationsmount/categoryproducer proven6bb71158 (oldcalls/login/statusalso absentinspectedboot); categoryCore1001:1001/755/files444, noRootROmkdir/guessedmount. Capturedlogout/profileeligibility andmetadata-onlyretainedlookupOPEN; neverresendRUN. No actualCLI/credential/paid/RouterOS.',
 '- CurrentLOGOUT sourceauthorstatus:': '- CurrentLOGOUT frozenreviewedsource: CoreV2READYdfc73243/FREEZEa443+peer e547 source0 (old59+30=89UNRUN); UIDV3READY058bdcc4/FREEZE9b134+peer0ebbe source0 (old119+19=138UNRUN); p6V3READYb37/FREEZEcc91+peer ee608 source0 (old48+3=51UNRUN). Rootpublisher5a606/sourcepeerda5480; Scope2f531/1563 peer1a8970, actual4sites/3exactNETrows,5negativeASTprobes/packages+PINNEDASTheld; PERMISSION_WIDENING>=CORE/TW7/SAFE_BOXasapplicable notnativeapproval. WHOLEpolicyfixture7d634 initially15FAIL4e4f+c6Root4fa7 BEFOREtarget duePathbasename!=sv, notproductcausal. CorrectONEPath→59b129/all25assert+normalizedASTexact/sourceunchanged/peer ae9f; immutablefixture-v3 b185/c6 actualtargetjobs32132/3684/63170 queued. No sourceadoption/native/fullphase fromclosedsourceIR. RootMANIFEST/WHOLEimagecontext provisional; UIDchild now onlyimagefixturewriter AFTER actualoldfixturewitness; baseline2274ZIP900b pinned. Rootserializesallactualadoption.',
 '- PROFILE_HELD medium repair': '- PROFILE_HELD medium119405d7e maps ONLYcompletePROFILE_HELD toadmission_fault/nullcall; wrongfixture6FAILc3d andrealold1F5Pdb1d retained. Actualnew6+wholeold36 42PASS EACH ARM640f/x8641cb/nativeclean/sourceheld, final782a CLOSED0bounded. No fullRoot/factory/phaseclaim. AllP0/42/8/6Root/144EACH boundedpasses reused withoutunchangedreplay.',
}
for prefix,value in updates.items():
    indices=[i for i,x in enumerate(lines) if x.startswith(prefix)]
    assert len(indices)==1,(prefix,indices)
    lines[indices[0]]=value
new='- User2026-11-05 turn-taking/today decision already recorded byClaude41f9912f8; RootACKf668fa8e4/exact10pathrelease. Root E17/SI9/MV21-24/B2/PR48-70; ClaudeH1-H5+actualdefects/SI8/E18/E19/B3/O4/currentKimi/V. AdditionalCLAUDEexclusiveP6 goals: signin/test[2],attest_result/test[9],supervisor/test[26/27],startup_coordinator/test[29],container_checks/test[31] afterRootparent. RELEASE_TO_CLAUDE JSONpins/branchannouncementrequired; reservations are notactiveprogress. Rootdoesnoteditreleasedfiles orrepeatacceptedchecks/reviews; oneowner/item, handoverexactNEXT. SourceRootcurrentallrequiredgates/mutations/review/verifiedmerges/release/deploy stillrequired beforeformal5/6closure. Dockermax6shared; existinggates preserved.'
assert not any(x.startswith('- User2026-11-05 turn-taking/today') for x in lines)
indices=[i for i,x in enumerate(lines) if x.startswith('- Canonical C:/Users/NSDAA/CRYPTO')]
assert len(indices)==1;lines.insert(indices[0]+1,new)
data=('\n'.join(lines)+'\n').encode('utf-8')
assert path.read_bytes()==original
backup=ROOT/'.cache/continuation-20261024/project-pr-workflow-before-v3.bin'
assert not backup.exists();backup.write_bytes(original)
path.write_bytes(data)
proof={'same_existing_memory_path':str(path),'before_sha256':hashlib.sha256(original).hexdigest(),
       'after_sha256':hashlib.sha256(data).hexdigest(),'historical_checkpoint_preserved':'CURRENT 2026-11-01 Phase17' in data.decode('utf-8'),
       'mirror':'manual sync pending; never claim watcher lock completion'}
(ROOT/'.cache/continuation-20261024/SHARED_MEMORY_V3_UPDATE.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
