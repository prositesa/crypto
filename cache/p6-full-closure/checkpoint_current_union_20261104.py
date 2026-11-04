from pathlib import Path
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
replacements={
'P5 E17 Core shutdown owner CURRENT REMEDY': '**P5 E17 Core shutdown owner CURRENT (ROOT01a187fc / win-naji):** Originalconfigureddeadline0bb1FAILc996 preserved;24a5PASSeach93f2/2d73+old81x86PASS444d source-bound. SAME1ce7 boundedunboundedshieldfindingCLOSED. Reviewerbefore-callbackretryedge remedied21e: capture/clear/invoke in ONE retained task BEFORE its firstawait; admission alreadyclosed, RAMend onlyprovenwhenhookexecutes/no synchronouscreationclaim. Source023e6/test143af/static3GREEN/current733nativeRUNNING. Originalbudget/borrowedwholeStack/taskerror/debt retained; finalCORE400/deps/SAMEedge/native/fullgatesOPEN.',
'P5 E5 existing-only native EJ owner CURRENT': '**P5 E5 existing-only native EJ owner CURRENT (ROOT01a187fc / win-naji):** Original994528/2047ZIP269f causal1FAIL2376 preserved; actual0fa/201diff/static3GREEN/native59PASSeach e3c2+7b262/2045ZIP6561held. existing_only actualnativeflock/no active-lock-sparecreation/fallocate/fsync/promotion,43oldmethodASTheldexceptdeclaredinit/acquire+verifier. ActualSafety1b existing_only=notfresh11PASSeach a9ff/f378/SAME1ce7racefindingboundedCLOSED. FullEJ8298RUNNING/finalactualSIZE/main/release/phaseOPEN.',
'P5 E17 actual safety/Admin binding CURRENT RED REVIEW': '**P5 E17 actual safety/Admin binding CURRENT (ROOT01a187fc / win-naji):** AdoptedGoalB25010 on ordinaryCore21+Safety1b/Kernel29/EJ0fa source733450c2e6f7bd325ae1fa90551aac3aa71caa5f,2063ZIP4af0479c/static3GREEN. SAMEactualStore/settings/fixedexistingSafety/Authorityread/capturedRAMend+ownedquiescentclose; no effectproducer/defaultauthority. GoalBdependency-onlyoldserver snapshot notoverwritten. Currentcombined newbinding+Corebefore/deadline+Safety+affectedoldservice/11arch x8664717/ARM90771RUNNING. Earlylaunch beforefreeze stoppedBEFOREtests; receiptpreserved, freezeexit0 thenpreviouslyunstartedscopelaunched. FinalgenuinegoalSIZE/SAMEcurrentreview/fullgates/verifieddependencies/main/release/phaseOPEN.',
'P5 E5 fixed native kernel boot producer CURRENT': '**P5 E5 fixed native kernel boot producer CURRENT (ROOT01a187fc / win-naji):** Actual9ea22PASSeach a0f655/d33b8+separate8globalPASSeach c8b01/4aea; originalUID0refusalcec/ARM9P9F+metadatafcb6UID65534/0555held. ActualprocfsFD/everyheldparent+leaf/samekernelowner/noUIDallowlist/source280/SAMEboundedCLOSED. Currentmainunion29b/2046ZIPcefea5 actual11architecturePASSeach a3b09/95e8/full88965RUNNING. ActualSafety1busesnativeproducer/nooldreader; current11SafetyPASSeach+new733bindingRUNNING. FinalactualCORE400/currentfullgate/verifiedmerge/release/phaseOPEN.',
'SYNC incremental state performance CLAIM': '**SYNC incremental state performance CURRENT (ROOT01a187fc / native_ej_existing / win-naji):** ClaudeverifiedDNS/GitHub/pushed5c261; canonicalorigin equal atthatpoint. Cache-onlylease scripts/sync_state.py+tests/unit/scaffold/test_sync_state.py. Actualsource duplicates load_base underSAMElock; observedbase503116044B; uncachedselectedblobs also fast-imported despiteexisting/duplicateobjects. Candidateone-readreuse+boundedmissingobject/dedupwrites beingwritten; contentsecretscans/selection/racyrehash/conflicts/deletion/historypreserved, noexcludedartifacts/active-lockbreak. Directorywalk/skippedcontentrereads remainpossiblecost; no measuredrepairedroundclaim. Rootnative/SAMEreview/PRgatesNEXT.',
}
lines=text.splitlines()
for prefix,body in replacements.items():
    matches=[i for i,line in enumerate(lines) if line.startswith('- **'+prefix)]
    assert len(matches)==1,(prefix,matches)
    lines[matches[0]]='- '+body
rows={
'| P5 E17 actual safety Admin service binding |':'| P5 E17 actual safety Admin service binding | ROOT01a187fc / win-naji; codex/p5-safety-admin-current733 | GoalB25010 exactCore21+Safety1b/Kernel29/EJ0fa/static3GREEN; currentnative x8664717/ARM90771RUNNING; SAMEsource/review/SIZE/fullgates/main/phaseOPEN. |',
'| P5 E17 Core shutdown owner |':'| P5 E17 Core shutdown owner | ROOT01a187fc / win-naji; Core21/sourcecarried733 | Original24a5PASSeach+81x86historical; SAMEoriginalMAJORboundedCLOSED; beforecallbackonce21/static3GREEN/currentnativeRUNNING; RAMhookexecutesbeforetaskfirstawait, finalSIZE/gates/phaseOPEN. |',
'| P5 E5 existing-only native EJ owner |':'| P5 E5 existing-only native EJ owner | ROOT01a187fc / win-naji; codex/p5-native-ej-existing0fa | Native59PASSeach e3c2/7b262; full8298RUNNING; actualSafety1b11PASSeach/SAME1ce7raceboundedCLOSED; finalSIZE/gates/main/phaseOPEN. |',
'| P5 E5 native kernel boot producer |':'| P5 E5 native kernel boot producer | ROOT01a187fc / win-naji; codex/p5-native-kernel-boot29b | Own22+separate8PASSeach; currentunion11architecturePASSeach; full88965RUNNING; actualSafetycaller1b11PASSeach; finalSIZE/main/release/phaseOPEN. |',
}
for prefix,row in rows.items():
    matches=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches)==1,(prefix,matches)
    lines[matches[0]]=row
text='\n'.join(lines)+'\n'
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
old=memory.read_bytes()
memory_lines=old.decode('utf-8').splitlines()
prefix='CURRENT2026-10-30 user transfer:'
matches=[i for i,line in enumerate(memory_lines) if line.startswith(prefix)]
assert len(matches)==1
backup=root/'.cache/p6-full-closure/shared-memory-before-current-union-20261104.txt'
assert not backup.exists()
backup.write_bytes(old)
memory_lines[matches[0]]=prefix+' Current2026-11-04 ROOT01a187fc/win-naji owns5+6parallel/disjoint, then7/8to19; no routinequestions/datepromise/scope-gatewaiver. Useragainexplicitlycontinueuntilfull5/6closed. Claude85437152 independentlyMV16Bybit/OKXwriteTESTSONLY31457/HANDOFFcurrent; MV11PR88main9dcce2b43 andnoexpiryPR86mainb2e4e5a9 retained, no replay. Canonicalmain96300b299beforethischeckpoint/pushed. P5main81/77/82/84verifiedretained. Authorityold5f2fullGREEN46264each+d2e9(originalREDcauseunknown); currentcba/2045ZIP6496 own206/19inputsheld/SAME2a7e sourceboundedCLOSED; current11archx8621992/ARM83978RUNNING thencurrentfullGate(finalPR89DRAFT). Riskold3e538fullA46285+heldskip1/B-9no-reportRED2e152; B-only12372samepolicyalltests--tbshortRUNNING/no fullupgrade. Kernel9ea22+separate8PASSeach/procfs/no65534allowlist; current29b11architecturePASSeach/full88965RUNNING. EJ0fa59PASSeach/full8298RUNNING. Safety1b394source+tests/current11PASSeach a9ff/f378/SAME1ce7causalraceboundedCLOSED, actualexisting_onlycaller+nativekernel. Core24a5PASSeach93f2/2d73+old81x86444dhistorical; originaldeadlineMAJORboundedCLOSED, beforecallbackretryedge21eSTATICremedy capture-clear-inretainedtaskbeforefirstawait, no RAMendclaimbeforehookexecution. ActualAdminGoalB25010adoptedonordinaryCore21+Safety1b/Kernel29/EJ0fa union733450c2/2063ZIP4af047/static3GREEN; newbinding/Core6/Safety11/oldservice+11arch currentx8664717/ARM90771RUNNING; SAMEcurrentreview/finalSIZE/dependencygates/mainOPEN. Firstlaunchbeforefreezestoppedbeforetests/receiptpreserved; subsequentfreeze0andonlyunstartedrun. OMSd395365/staticGREEN10casescacheONLY; nativeprepare/readwaitrepairp6_helper_runtimeCLAIM96300/sourceleaseoriginalOMS+RiskPubRepo, no boundedpostcommitseals/write-locktimeouts/rollbackpromise; wholefinancialcoordinatordebtOPEN. SYNCcache-onlycandidate native_ej_existingCLAIM3bdebfd: duplicate503MBload_base +duplicateexistingfastimportsource found; no filters/deletion/lockchange, realmeasuredround/gatesnotdone. ManualsyncattemptsLOCKBUSYhealthywatchPID175264/no break. P6current2cf/source2231original2426P15Fpreserved; pairedfixture10+3+2PASS+affectedowner2PASSeach/SAME026ec boundedonly; nativeCore1001/SBox1120query73abqualifiedfixtureonly/notinstalled/P0. Codec8c6PR85native767each; fallback9cbbaseline1F->causal1+remaining32each/zero-no-poison-writeAM3debtOPEN; RAMend4b86each; ControlRuntime9adold409+repaired1each; NativeRiskbbe420each+lockARM1 held; no freshwhole410/421/33 claims. All actualsource/cache/wrappers/nativeproofs preserved. FullE17beforeSI9; thenE18/MV20-24+Kraken/S9/SI8/E19/H1-H5/Vtwicestrict/fullrouter/release+deploy/P6image/useracts remainOPEN. NO phase5-20closed. CurrenttruthHANDOFF; olddatedmemoryhistorical; neverrerunpassedunchangedscope.'
assert memory.read_bytes()==old
memory.write_text('\n'.join(memory_lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: record actual combined service source and qualified remedies'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
print(json.dumps({'state':'CURRENT_COORDINATION_AND_EXISTING_SHARED_MEMORY_UPDATED','memory_backup':str(backup),'phase_closed':False}))
