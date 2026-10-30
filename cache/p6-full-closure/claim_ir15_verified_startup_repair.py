from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/account-custody-v1/core-startup-recovery"
result=json.loads((base/"native-baseline-4e0/P6-IR15-FACTORY-BASELINE-4e0-result.json").read_text(encoding="utf-8"))
assert result["exit"]==1 and not result["qualified"] and not result["after"] and result["log_sha256"]=="b08f56dca5cfafe54b6168cce5156a6965262154621538dab5fd477cac9a8269"
paths=["src/trader/sys/service/brain.py","src/trader/sys/service/brain_account_context.py"]
claim={"owner":"ROOT01a187fc / coreworker source2 / win-naji","paths":paths,
       "before":{name:hashlib.sha256((repo/name).read_bytes()).hexdigest() for name in paths},
       "source_scope":"Actualdurable-owned login orphan revocation in real production_brain AFTERexclusiveBrainJournalopen andbeforeAdmin/server admission. Newpublisher.recover_logins entrypoint/privateprovenancehelpers; fixed6providerloginfilenames through existingCoreRWmount/nofollow/nativeUID/mode/nlink1 fences. Strictcanonical12fields plus genuine replayedSIGNIN_START type/provider/account/hash andACCOUNT_ADD V1/V2/hash/order/provider/account; SIDmustderivefromactualpriorjournaltip withonlyownedrolloverrecordsuntilactualsigninrecord. Recordtypes/actorcheckwherepresent; revocationallowslaterlegitimateadminrecords/expiredoldboot becauseNOTnewlaunch authority. Validateallcandidateproofs beforeunlinkeffects; sameheldinode/data beforeunlink+directoryfsync/check. Ambiguous/malformed/mismatching/foreignaliaspreservebytes+fixedtypedACCOUNT_CONTEXT_UNAVAILABLE beforeadmission, existingconstructorfailurecleanup mustreleaseallactualowners. No state restoration/_SignIn/START/CANCEL/canary/activate/oldCLIcleanup/HOME/credentials. Native contextdirs are Rootprovisioned: no mkdir or fakeabsence/UID/clockflags tokeeplegacyfixturesgreen. MissingmountHELD; anyactuallyaffectedoldfactoryfixtures afternewsource areRootseparatelyqualified, neverrelaxproduction.",
       "readonly":"ALLtests/otherproductionfiles/MF/grants/Git/docs/native; newIR15test3a7 allassertionsheld. Existingatomichelper07b8 _publish muststayheld initially; do not cleanunknownprivateTemps. Separatetest-only legacytemp collision witness is claimed below; if actualproof arrives, Rootexplicitlyreleases narrow_nonce-only _publish change later.",
       "causal":"4e0/2016/ZIP92690dec actual7FAILb08f56dc: fullyfsyncednlink1+SIGKILL9/newactualfactory admitspreexistingvalidandguardedpermits, exacttwoadmissionboundaries/payloads/resources observed."}
(base/"source-repair-ownership.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8",newline="\n")
temporary=base/"temporary-collision"
temporary.mkdir(exist_ok=True)
tempclaim={"owner":"ROOT01a187fc / helperworker TESTONLY / win-naji",
           "new_test_only":"tests/unit/service/test_brain_context_temporary.py",
           "scope":"ExplicitLEGACY_TEMP_COLLISION_DATA witness: genuinefixedcontextdir/actualownedUIDfilesystem +genuinejournal/adminLoginlineage/newpublisherseq0; precreateexistingunknownlegacy .account.<currentPID>.1 privatefile, preservebytes+inode. Newexplicitpublishmustusefreshprivateownedstagingname andsucceedwithoutoverwriting/deleting/reading/adoptingthatunknownfile; sourcecurrentlydeterministicO_EXCLcollides. This DATAfixtureprovesfilenamecollision; DO NOTclaimactualPIDreuse/pastSIGKILLfromprecreatedfile. Useactualfilesystem+ownership checks andtypedpublicpublisher; no Root/Core1001/P0/credentialauthority. Productionread-only untilactualbaseline, no oldtest edits/Git/native/docs/MF/grants."}
(temporary/"ownership.json").write_text(json.dumps(tempclaim,indent=2)+"\n",encoding="utf-8",newline="\n")
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]=lines[i].replace("firstnativecausalUNRUN/source readonlyuntilproof","ACTUAL4e0/2016/ZIP92690dec 7FAILb08f56dc causallyproved/source2repairCLAIMED")
lines[i]+=" IR15source-repair-ownership coreworkerSOURCE2 onlyactualstartupdurable-ownedrevocationbeforeAdmin/server, strictfixedmount/UID/nlink1/closedmetadata/journalAdmin+Add+mintSIDproof/CAS+fsync; no restore/autoact/cleanupclaim/no Rootdirmkdir/flags. NEWhelperworkerTEMPtestonly test_brain_context_temporary.py explicitlegacyprivatefilenamecollisionDATA, no PIDreuseclaim; _publishnonce change notyetalloweduntilproof."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 IR15 actual Core startup orphan recovery |"))
lines[i]="| P6 IR15 actual Core startup orphan recovery | ROOT01a187fc / coreworker source2 / win-naji | ACTUAL4e0/2016/ZIP92690dec 7FAILb08f56dc: completefsyncednlink1+actualSIGKILL9/distinctfactory/exclusivejournal, validpermitexistsatAdmin+Server andguard5admitted. CausalREDpreserved. CLAIM source-repair-ownership.json brain.py+brain_account_context.py durable-ownedrevocationbeforeadmission; strictnativecontextcustody/closedmetadata/actualAdmin+Add+mintSID+rolloversproof, sameinodeCAS/fsync; no restore/autoHUMAN/signin/CLIcleanup claim. Test3a7held. NewunknownprivateTemp collisionTESTONLY separatelyclaimed, no blindcleanup. Source/static/nativeUNRUN/IR15MAJOROPEN. |"
row="| P6 Core private temporary collision | ROOT01a187fc / helperworker test-only / win-naji | CLAIM core-startup-recovery/temporary-collision/ownership.json NEWtest_brain_context_temporary.py; preexisting .account.<currentPID>.1 unknownfile DATA +genuinejournal/publisher mustnotblockfreshstagingorbeoverwritten/deleted/adopted. Actualfilesystemonly; no claimedPIDreuse/pastcrash/nativeCore1001/P0. Source_publish nonce readonlyuntilactualbaseline; test/static/nativeUNRUN. |"
assert not any(line.startswith("| P6 Core private temporary collision |") for line in lines)
i=next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines.insert(i+1,row)
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]+=" فحص الاستعادة الجديد أثبت الفجوة في٧حالات فعلية؛ يبدأ إصلاح استعادة التصاريح المملوكة من السجل قبل فتح الإدارة، دون إعادة تشغيل تسجيل الدخول تلقائيًا."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): claim proven startup recovery and owned temporary collision control"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
