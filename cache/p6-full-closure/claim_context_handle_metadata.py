from pathlib import Path
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
path=repo/"docs/HANDOFF.md"
lines=path.read_text(encoding="utf-8").splitlines()
now="- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** PR48 sourceb09ed99e8. Boundednative source/ZIP/image/Python3.14.8 held: runner/IMAGEstartupB320/raw1b7abff0; SI6ApairedB62/raw21ff2ed7(54new+8affected, positivecustodyunit-only); contextoriginalB47/rawa90237b9 thenrepairnew4+affected5+failedallowlist1 actualB10PASS/raw6b5aa871 (notfresh57claim). DirEntryWindowsnlink0causefixedtool ef144b27/test2675, old47ASTheld; actual4generated.cachelogextraspreserved andcorrectlyrefused, newclean1740exportfromverifiedZIPb6e258a5 used. RealWindowscleancontextSECONDRED preserved at image-context-v1/actual-arm-context-repair/result.json: Path.lstat.st_ctime_ns isbirthtime-like while os.fstat(fd).st_ctime_ns differs onunchangedactualfile; dev/ino/mode/nlink/size/mtimeexact. BEFORECODE samecoreowner ONLY tool+test repair actualWindows path/handle metadata correlation with true native change/birth times andlockednofollowhandle, NO droppingctime/mutation/identity/nlink/reparseguard; LinuxidentityguardmustremainASTexact. OfficialprimaryWin32docs read-onlyallowed, no provider/userdata/credentials. ROOTownsGit/HANDOFF/gates/finalglue; sourcefull-offlinetest1staticREADY46216f32 returnedROOT/nativeUNRUN, actualROvolume+x86wheelpreparationpending. SamebatchreviewerRUNNING committedb09only/report3966, original5closed/IR06diagnosticretained; no reviewreadyinferred. Futureordinarymain64c873d36/actualpublishedSI5PR49head060b76312 dependencyintegration notdone; read-only4c7eSI5mappingisnotpublishedheadidentity. Genuinefactory/SI7charter/humanauth/SI9confirmeddbseq/accountHOME/Coreinstalledprojection/finitepolicy/ARMtarget/root/container/fullgates/mutations/verifiedmerges/release/deploy remainOPEN;6firstthen7then8, Kimiusage-stopped/no messages. Sync76973completed0/up1725/down0/conflicts0/wip9/backup158/skipped28497/routerreachable/drift5/refused18442deletions; laterstatus28054LOCK_BUSYrespected. Ordinarycodepushescomplete."
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]=now
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 deterministic offline ARM image context |"))
lines[ix]="| P6 deterministic offline ARM image context | ROOT01a187fc / win-naji; samecoreowner2file Windows-handle repair | Originale001B47PASS; rootallowlistoriginal1FAIL1PASSfixed5bee, direntrystatb09fixactualB10PASS6b5aa871. ActualcleancontextSECONDRED Path.lstatvsfstatctime mismatch, sourceheld; strictWindowsnative-metadatarepairclaiminNow. No guardwaiver/image/context/phaseacceptance. |"
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: نجحت١٠حالات لإصلاح قراءة الملفات وقائمة الصورة. تجربةWindowsالفعلية كشفت اختلافًا ثانيًا بين توقيت بيانات المسار والواصف؛ يُصلح تحقق الهوية نفسه دون إسقاطه. لم يُعتمد السياق أو تُغلق السادسة."
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): record context repair passes and native handle metadata failure"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
