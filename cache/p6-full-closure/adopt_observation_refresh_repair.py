from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
dep=root/".cache/p6-full-closure/dependency-integration-20261030/native-first"
focused=json.loads((dep/"P6-MAIN-INTEGRATION-FOCUSED-7e9-result.json").read_text(encoding="utf-8"))
architecture=json.loads((dep/"P6-MAIN-INTEGRATION-ARCH-7e9-result.json").read_text(encoding="utf-8"))
assert focused["qualified"] and focused["summary"]["steps"]["pytest-B"]["report"]["outcomes"]=={"passed":43}
assert architecture["qualified"] and architecture["summary"]["steps"]["pytest-B"]["report"]["outcomes"]=={"passed":5}
source=repo/"deploy/router/brain_startup.py"
test=repo/"tests/unit/deploy/test_brain_startup.py"
assert hashlib.sha256(source.read_bytes()).hexdigest()=="2e682ad0ba6b1ec7c9279e6cbdd5d4f07e188ce719c1ec2f55058dedaf3b3679"
assert hashlib.sha256(test.read_bytes()).hexdigest()=="207d1124a01b09f04f2abbe4e66c43faba60e2e6f063883a74e8ff590f7c016c"
handoff=repo/"docs/HANDOFF.md"
lines=handoff.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]=lines[ix].replace("changed29selectors+5archqualificationRUNNING77437", "changed29nodesactualB43PASS/raw0b81fbbe5e1ff07407775e8e0b337ba4583a43931229af768ff087f4197ba953 +affectedarchitectureB5PASS/raw4d531c4e8779669fa54bc438a72801886b8952ca54d1c137bfd78ee24fe6e1f9")
lines[ix]+=" ADOPTEDIR07productionONLY2e682ad0: one_target_identity helper(Noneoractual9fields), ONLY_publishcomparisonchanged; excludeONLYatime, allotherfunctions/imports/constants/dirfenceASTheld/test207dbyteexact/staticGREEN. OriginalROOT1FAIL5PASS/0d8e16d6preserved; nextfrozenROOT6actualrepairqualification, old11ordinarycasesnotreplayed. CopiedIMAGEbrain_startup changed794->2e682, so oldactualcontext21QUALIFIEDONLYsnapshot7e99; currentIMAGEcontextrequirescopied-fileinputrefreshbeforebuild (lockedwheels/toolunchanged). SamebatchreviewIR07OPENuntilevidence+review; architecture/inputqualificationnotwholegate/phaseacceptance."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: نجح فحص أثر دمجmain:٤٣حالةربطوإعدادات وخمسةفحوصمعمارية. حُفظ إصلاح ملاحظة تحديث الملف دون إسقاط تحقق العبث؛ التحقق الفعلي للضوابط الستة هو التالي. السادسة والقبول الشامل والنشر مفتوحة."
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 runner and IMAGE startup observation |"))
lines[ix]="| P6 runner and IMAGE startup observation | ROOT01a187fc / win-naji; integratedPR48 | IR07originalactualROOT1FAILread5PASSmutations/0d8e16d6confirmed; production-onlyrepair2e682/test207dheld/staticGREEN, excludesONLYatime/all9identityfields+None/dirfenceheld. ActualrepairROOT6UNRUN; originalB320/old11testsretainednotreplayed. CurrentcopiedIMAGEcontextneedsrefreshfornew2esource; integratedreview/target/phaseOPEN. |"
ix=next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines[ix]=lines[ix].replace("dependency29+arch5RUNNING77437", "dependency29nodesactualB43PASS/0b81fbbe+archB5PASS/4d531c4e").replace("IR07actualROOT1FAIL5PASSundercausalproduction-onlyrepair", "IR07actualROOT1FAIL5PASSrepairedsource2e682/staticGREEN/ROOT6pending")
handoff.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add","deploy/router/brain_startup.py","docs/HANDOFF.md"],["git","commit","-m","fix(p6): preserve observation refresh across legitimate reader access"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
