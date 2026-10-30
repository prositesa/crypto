from pathlib import Path
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
checks=[
(".cache/p6-full-closure/published-dependency-integration/native-39d/P6-MERGED-DEPENDENCY-ARCH-39d-result.json","249a336c4a385fe31593b0a13f27248d2e945671f38f3c7871ff6e5ce447ba3e"),
(".cache/p6-full-closure/account-custody-v1/production-core-tests/fixture-sync-repair/native-976/P6-CORE-FSYNC-FAILED2-976-result.json","727396274964f8558f59905f63e438539e6c94fe9339badb688da917267e1a2a")]
for name,pin in checks:
    result=json.loads((root/name).read_text(encoding="utf-8"))
    assert result["qualified"] and result["exit"]==0 and not result["after"] and result["log_sha256"]==pin
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" ACTUALmerged39d/2013/ZIPe40d8408 affectedarchitectureB45PASS249a336c/sourceZIPimageheld; exactSI4/5/7+P5/VENunion/inputscopeGREEN. Actualfailed2Corefsync repaired976/2013/ZIPdc8d816f B2PASS72739627/sourceZIPimageheld, no41replay. Originala61B41P2F2f829c remainsRED; qualifiedretained41+fresh2 notonefresh43/fullgate. Targetreviewcopycreationpendingoperation17572146; officialnativeARMUNRUN."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 Core actual account production wiring |"))
lines[i]="| P6 Core actual account production wiring | ROOT01a187fc source2; coreworker fixture-only test1 / win-naji | ACTUALfailed2repaired976/2013/ZIPdc8d816f B2PASS72739627/sourceZIPimageheld. Test21fd41 fixtureONLY realjournal._syncbinding+import,69asserts/moduleASTotherwiseheld/realfsynconce. Originala61first41PASS2FAIL2f829c preservedRED; retained41+fresh2 isqualifiedseparateevidence, notfresh43orwholegate. ActualCore1001/mount/P0/full6OPEN. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 published Phase5 dependency integration |"))
lines[i]="| P6 published Phase5 dependency integration | ROOT01a187fc / win-naji | Ordinary39dparents06347+publishedbf754; completeP6sourceandallincomingmainchanges held,4conflictstagebytespreserved/exactSI4/5/7+Paper/engine/VENunion. ACTUAL39d/2013/ZIPe40d8408 affectedarchitectureB45PASS249a336c/sourceZIPimageheld. No broadgrant/oldcohortreplay; PR48mainmerge/fullauthoritativegate/review/wholephaseOPEN. |"
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]="- 2026-10-30 (ROOT الحالي): نجحت حالتا رصد المزامنة بعد تصحيح الشاهد، و٤٥ فحصًا لضوابط الربط مع تحديث الخامسة. نجحت أيضًا ٣٠ حالة CLOCK جديدة و٣٥ متأثرة و٥٢ لسياق الصورة، مع حفظ الإخفاقات الأصلية. شاهد انقطاع نشر إذن Core قيد البناء؛ التحقق الأصلي على الراوتر والقبول الكامل والنشر باقية، والسادسة مفتوحة."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): qualify merged architecture and repaired fsync witnesses"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
source_lines=path.read_text(encoding="utf-8").splitlines()
path=root/"docs/HANDOFF.md"
original=path.read_bytes()
main=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(main) if line.startswith("- **Phase 6 CURRENT FULL CLOSURE"))
main[i]=next(line for line in source_lines if line.startswith("- **P6 integrated startup CURRENT CLAIM")).replace("- **P6 integrated startup CURRENT CLAIM","- **Phase 6 CURRENT FULL CLOSURE",1)+" Canonicalcoordinationpointeronly; PR48sourcesnotmainaccepted."
prefixes=("| P6 Core actual account production wiring |","| P6 published Phase5 dependency integration |","| P6 native peer CLOCK and Frozen boundary |","| P6 actual Root module image context |","| P6 IR14 Core context crash publication |","| P6 native target frozen validation |")
for prefix in prefixes:
    value=next(line for line in source_lines if line.startswith(prefix))
    indexes=[i for i,line in enumerate(main) if line.startswith(prefix)]
    if indexes:
        assert len(indexes)==1
        main[indexes[0]]=value
    else:
        i=next(i for i,line in enumerate(main) if line.startswith("| Phase 6 full closure ("))
        main.insert(i+1,value)
i=next(i for i,line in enumerate(main) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
main[i]=next(line for line in source_lines if line.startswith("- 2026-10-30 (ROOT الحالي):"))
assert path.read_bytes()==original
path.write_text("\n".join(main)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): synchronize qualified factory and dependency checkpoint"],["git","push","origin","main"]):
    subprocess.run(command,cwd=root,check=True)
memory=Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md")
original=memory.read_bytes()
mlines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(mlines) if line.startswith("CURRENT2026-10-30 user transfer:"))
mlines[i]="CURRENT2026-10-30 user transfer: "+next(line for line in source_lines if line.startswith("- **P6 integrated startup CURRENT CLAIM")).split("):** ",1)[1]
assert memory.read_bytes()==original
memory.write_text("\n".join(mlines)+"\n",encoding="utf-8",newline="\n")
