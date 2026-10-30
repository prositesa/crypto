from pathlib import Path
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/full-offline-release-v1/native-first"
actual=json.loads((base/"P6-OFFLINE-FULL-FIRST-b3f/result.json").read_text(encoding="utf-8"))
guards=json.loads((base/"P6-OFFLINE-GUARDS-FIRST-b3f-result.json").read_text(encoding="utf-8"))
assert actual["qualified"] and not actual["after"] and guards["qualified"]
assert guards["summary"]["steps"]["pytest-B"]["report"]["outcomes"]=={"passed":2}
raw=actual["steps"][-1]["log_sha256"]
proof="Actualsource b3f0446de4cf5cec9ff044c5fda83702af988cbd/1741/ZIPf80a5ec6; newordinaryB2PASS/rawb8e801db plusactualnativeX86ROOT full-offlineloader6PASS/rootraw"+raw+". RealLinux-ownedexportpreparedthenRO, exactlockedx86wheelsRO, actualOpenSSL/full175MANIFESTrows/offlinepip+venv/4dists+RECORD/installfreeze/UID1120fullpackageclosure/restartpass; actualinheritedFD3defaultstartupHELD78/NO_READY becauseproducersabsent; actualtamperrejected. Source/ZIP/imageb04/Python3.14.8held, retainedtar a7257ac1788b512e2b268c8ab69c17db2b4f15ac5ef8fb64dfc373e3f4ffaa9c. Separateoriginalrecovery26runtime_buildUNRUNretained; noretroactiverequalification/ARM/confirmedSI9/fullstartup/wholephaseclaim. Evidence full-offline-release-v1/native-first/P6-OFFLINE-FULL-FIRST-b3f/result.json."
claim=" BEFORECODE newhelperowner lease ONLY deploy/router/brain_startup.py + tests/unit/deploy/test_brain_startup.py forreviewtargetatimeconcern: old_targetwholeos.stat_result comparisonduringobservationrefreshcanrefuseafterlegitreaderadvancesatime; preserveactualdev/ino/uid/gid/fullmode/nlink/size/mtime_ns/ctime_ns/replacement/mutation checks, excludeONLYatimeasIR06. FirststageDIAGNOSTICtestsONLYagainstoldsource; ROOTwillfreeze/runnewcausalpositive+negativecontrols, productioncodehelduntilactualprooforclearcausalhandoff. Allold63/17functionassertionsheld; no provider/helpercall/credentials/authority expansion. Samebatchreviewer ownsfinalfindingseverity/disposition; notcloseduntilproof."
for target_repo,canonical in ((repo,False),(root,True)):
    path=target_repo/"docs/HANDOFF.md"
    lines=path.read_text(encoding="utf-8").splitlines()
    first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
    lines[first]="- 2026-10-30: نجح التثبيت الكامل الفعلي لـSAFEBOXداخلLinuxالتطوير:ستةضوابطRootوشاهدان للرفض، مع بناء البيئة المقفلة وهوية١١٢٠والاستئناف ورفض العبث. بدء الخدمة ما زالHELD78لغياب مصادرها الفعلية؛ قبولARMوالمرحلة كاملة والنشر مفتوحة."
    prefix="- **Phase 6 CURRENT FULL CLOSURE" if canonical else "- **P6 integrated startup CURRENT CLAIM"
    ix=next(i for i,line in enumerate(lines) if line.startswith(prefix))
    if canonical:
        lines[ix]="- **Phase 6 CURRENT FULL CLOSURE (ROOT Codex01a187fc / win-naji): ACTIVE FIRST then7then8; Kimiusage-stopped/no messages.** PR48sourceb3f0446de; priorrunnerB320/SI6A62/context47+repair10qualified scopesretained (overlapnotfreshsum). ActualWindowscontextSECONDREDpathvsFDctime, coreowner2fileWin32fullmetadatarepairactiveclaim1e271436c; no guardwaiver/actualcontextacceptance. " +proof+claim+" ActualpublishedSI5PR49head060b76312/sbx fb113821 stillOPEN; main64c873d36/P5E4+E11ordinaryintegrationnotdone. GenuineSI7humanstoredcharter/SI9confirmeddbseq/accountHOME/Coreinstalledprojection/finitepolicy/factory/target/fullgates/mutations/verifiedmerges/release/deployOPEN. Samebatchrevieweractiveb09+newb3ftest; rootownsmergequeue, allPRsunreadyforautomerge. Sync76973completed0/up1725/down0/conflicts0/wip9/backup158/skipped28497/routerreachable/drift5/refused18442deletions; laterstatusLOCK_BUSYrespected."
    else:
        lines[ix]+= " " +proof+claim
    row="| P6 full offline SafeBox release runtime qualification | ROOT01a187fc / win-naji; integratedPR48 | "+proof+" |"
    matches=[i for i,line in enumerate(lines) if line.startswith("| P6 full offline SafeBox release runtime qualification |")]
    if matches:
        assert len(matches)==1
        lines[matches[0]]=row
    else:
        ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 helper production runtime |"))
        lines.insert(ix+1,row)
    phase=next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
    lines[phase]="| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT Codex01a187fc / win-naji; usertakeover2026-10-30 | PR48sourceb3f; nativeofflineB2+actualROOT6PASS/source1741ZIPf80a/imageheld, startupHELD78/producerabsence. Priorbounded320/62/47/10retained; actualWindowscontextREDunder2filerepair, observationreader-atimecausaltestsclaimed. Dependencyintegration/SI7/SI9/account/Coreprojection/finitefactory/review/target/wholegates/merges/release/deployOPEN. Whole6then7then8. |"
    if not canonical:
        obs=next(i for i,line in enumerate(lines) if line.startswith("| P6 runner and IMAGE startup observation |"))
        lines[obs]+=" NewhelperownerONLYbrain_startup+test diagnostic old-targetatime observationrefresh concern, productionfrozenpendingcausalproof; samebatchreviewOPEN."
    path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
    for args in (("add","docs/HANDOFF.md"),("commit","-m","docs(p6): record actual offline runtime build and claim observation refresh proof"),("push","origin","main" if canonical else "claude/p6-attestd-runkinds")):
        subprocess.run(["git",*args],cwd=target_repo,check=True)
memory=Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
lines=memory.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("CURRENT2026-10-30 user transfer:"))
lines[ix]="CURRENT2026-10-30 user transfer: ROOT01a187fc whole6first fromusage-stoppedKimi/no messages, thenwhole7then8; Claude85437152 retains5. PR48b3f source1741ZIPf80a ACTUALnativeX86ROOT full-offline6PASS +newordinaryB2PASS, strictsourceZIP/imageheld; realROexport/4hashlockedwheels/venv+RECORD/fullpackageactualUID1120/restart/tamperrefusal. ActualdefaultstartupHELD78(noREADY) becausegenuineproducersabsent; noARM/confirmedSI9/fullphaseacceptance. Originalrecovery26runtime_buildUNRUNretained. Priorqualifiedrunner320/SI6A62/IR06ordinary13ROOT10/listener2/context47+repair10onlyactualcohorts; allREDspreserved. ActualcleanWindowscontextSECONDREDPathvsFDctimeunderclaimedcore2fileWin32fullmetadatarepair1e271; noctimewaiver. Newhelper2filetest-firstclaimobservationtargetatimeconcern; samebatchrevieweractiveb09+b3ftest, all5oldIRclosedretained. Main64c/P5andpublishedSI5PR49head060b/sbxfb113821dependencyintegrationNOTDONE; reading4c7worktreeisnotpublishedsourceidentity. SI7humanstoredcharter/authseam/SI9confirm+dbseq/accountHOME/Corepinprojection/finitefactory/target/fullgates/mutations/verifiedmerges/release/deploystillOPEN. P7foundation9777/P8old921fullgate41100bothretaineddeferreduntil6then7. Sync76973success0/up1725/down0/conflicts0/wip9/backup158/skipped28497/routerdrift5/refused18442deletions; do notoverride. ExistingHANDOFFcurrentrowsauthoritative; ordinarypushescomplete."
memory.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
