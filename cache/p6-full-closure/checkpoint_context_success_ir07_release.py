from pathlib import Path
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
dep=root/".cache/p6-full-closure/dependency-integration-20261030/native-first"
context=json.loads((root/".cache/p6-full-closure/image-context-v1/actual-arm-context-handle-repair/result.json").read_text(encoding="utf-8"))
native=json.loads((dep/"P6-WINDOWS-HANDLE-AND-OBS-GUARD-7e9-result.json").read_text(encoding="utf-8"))
baseline=json.loads((dep/"P6-OBSERVATION-BASELINE-7e9/result.json").read_text(encoding="utf-8"))
assert context["qualified"] and context["reproducible"] and context["output_count"]==21 and not context["after"]
assert native["qualified"] and native["summary"]["steps"]["pytest-B"]["report"]["outcomes"]=={"passed":19}
assert baseline["baseline_confirmed"] and baseline["exit"]==1 and not baseline["qualified"]
latest="Internalmainmerge4ff151a48 (dfab+d742) integratedverifiedP5E4/E11withbrainservice; scopedstatic3GREEN, changed29selectors+5archqualificationRUNNING77437/source7e99/1891/ZIP43dbbc2a. ActualWindowsfullARMcontextDATAQUALIFIED21files/reproducible2exactoutputs/fromclean1891source+actual4lockedARMwheels, toolff48a831; source/ZIP/wheelsheld, noARMexecution/imagebuild/install/target/deploy acceptance. ActualnewWindows17+affected1+observationnonroot1 B19PASS/raw576ace4b; originalcontext47/direntryrepair10overlapretained, neverfreshsum. OriginalWindowsREDs+close/reopengapfailurepreserved. Samebatchreportad0fd3a1reviewanchorb3f: old5+IR06CLOSED, IR07MINOROPEN/newWin32/maininputsnotreviewedready."
ir07="ActualIR07nativeROOTbaseline7e99/1891/ZIP43db: 1FAIL(read)+5PASS(content/mode/inode/symlink/removed), raw0d8e16d6fec26f02c5cb3aaf7f848b07f2901f8ac4afd54dd6916395f91922ca; actualreaderUID1131wait0/atime0->greater ONLY (allotheridentityfieldsheld), OBSERVATION_TARGET_CHANGED source79447142. Failureisevidence, NOTGREEN. BEFORECODE explicitsamehelperowner RELEASE ONLY deploy/router/brain_startup.py causalproductionfix _publish oldtargetcomparison: excludeONLYatime viaactualdev/ino/uid/gid/fullmode/nlink/size/mtime_ns/ctime_ns identity, preserveNone/replacement/mutation/inode/read-only/custody checks. Test207d1124 frozenunchanged/old11funcASTheld, no editsneeded. ROOTnextactual6affectedcontrols+minimalpublicationunitselectors thenSAMEbatchreview. No helper/officialCLI/network/credential/authoritychange."
remaining="Whole6OPEN: publishedSI5PR49head060bstillunmerged/actualhandlerfactory; SI7storedhumancharter/auth/TX; SI9confirmedpublisher+dbseq; officialaccountHOMEbinding; Coreinstalledpin/sharedprojection; finiteIMAGEpolicy/factory/control/signin; ARMroot/P0/nativecontainer/C8-C14/fullgates/mutations/verifiedmainPRmerges/release/deploy. Whole6firstthen7then8; Kimiusage-stopped/no messages, Claude85437152retains5. Actualfull-offlineX86ROOT6/B2/sourceb3f/175MANIFEST/4wheels/rootrawda29dc3a retainedwithunchangedSafeBoxclosure; defaultstartupHELD78/noREADY, no fullstartup/SI9/ARMacceptance."
for target_repo,canonical in ((repo,False),(root,True)):
    path=target_repo/"docs/HANDOFF.md"
    lines=path.read_text(encoding="utf-8").splitlines()
    first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
    lines[first]="- 2026-10-30: نجح سياق صورةARMبالحزم الفعلية وخرجت نسختان متطابقتان، ونجحت١٩حالة للإصلاح. شاهدRootأثبت ملاحظة التحديث:قراءة سليمة تُرفض بسببatime؛ شواهد العبث الخمسة نجحت، ويبدأ إصلاح السبب. فحص ربطmainجارٍ، والمرحلة كاملة مفتوحة."
    prefix="- **Phase 6 CURRENT FULL CLOSURE" if canonical else "- **P6 integrated startup CURRENT CLAIM"
    ix=next(i for i,line in enumerate(lines) if line.startswith(prefix))
    lines[ix]=prefix+" (ROOT01a187fc / win-naji):** "+latest+" "+ir07+" "+remaining
    if not canonical:
        ix=next(i for i,line in enumerate(lines) if line.startswith("- **Phase 6 CURRENT FULL CLOSURE"))
        lines[ix]="- **Phase 6 CURRENT FULL CLOSURE (ROOT01a187fc / win-naji):** "+latest+" "+remaining+" IR07actualcausalREDunderexplicitrepairleaseinstartupNow; no phase/merge-readyclaim."
    row="| P6 deterministic offline ARM image context | ROOT01a187fc / win-naji; integratedPR48 | Actual7e99/1891/ZIP43dbcleancontext21files/reproducible2+actual4lockedARMwheelsQUALIFIED; source/wheelsheld, noARMexecution/imagebuild/targetacceptance. WindowsB19PASS/raw576ace4b(17new+1affected+1obsnonroot); old47/10cohorts+originalREDsretained. Sourceff48a831/test376e4c0a, integratedreview/gatesOPEN. |"
    matches=[i for i,line in enumerate(lines) if line.startswith("| P6 deterministic offline ARM image context |")]
    if matches:
        assert len(matches)==1
        lines[matches[0]]=row
    else:
        ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 full offline SafeBox release runtime qualification |"))
        lines.insert(ix+1,row)
    ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 runner and IMAGE startup observation |"))
    lines[ix]="| P6 runner and IMAGE startup observation | ROOT01a187fc / win-naji; integratedPR48; helperownerproduction-onlyIR07repair | PriorB320qualifiedsourceb4e retained. NewIR07actualROOT1FAILread+5PASSmutations/raw0d8e16d6 confirmsatime-onlyfalsepositive; production79447142/test207d1124baselinefrozen, causalproduction-onlyrepairRELEASED. Originalfailurepreserved; nextaffectedROOT6/minimalunit/finalreview, full6OPEN. |"
    ix=next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
    lines[ix]="| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT01a187fc / win-naji; usertakeover2026-10-30 | Internalmainmerge4ff/source7e99/1891; actualARMcontextDATA21reproducible+B19PASS, offlineX86ROOT6/B2retained. IR07actualROOT1FAIL5PASSundercausalproduction-onlyrepair; dependency29+arch5RUNNING77437. SI5/SI7/SI9/account/Corepin/factory/target/fullgates/mutations/review/verifiedmainmerges/release/deployOPEN. Full6then7then8. |"
    path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
    for args in (("add","docs/HANDOFF.md"),("commit","-m","docs(p6): qualify actual ARM context data and release causal refresh repair"),("push","origin","main" if canonical else "claude/p6-attestd-runkinds")):
        subprocess.run(["git",*args],cwd=target_repo,check=True)
