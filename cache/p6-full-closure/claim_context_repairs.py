from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
path = repo / "docs/HANDOFF.md"
lines = path.read_text(encoding="utf-8").splitlines()
proof = "Actuale001/1740/ZIP65fd8903 newcontextB47PASS0other/rawa90237b9; affectedDockerallowlistB1FAIL1PASS/rawd396e2d5 preserved (expectedclosedsetomitsreviewedbrain_startup+3wheelentries). ActualWindowsARMcontextDATAfirstRED/sourcebeforeafterheld at image-context-v1/actual-arm-context-first/result.json; _scan usesDirEntry.stat nlink0 onWindowsvsactualPath.lstat nlink1, rejectsregularfrozeninput. No imagecontext/wholecomponentacceptance inferred."
ix = next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix] += " " + proof + " BEFORECODE repairlease samecoreowner ONLY scripts/deploy/build_image_context.py + tests/unit/deploy/test_image_context.py: usefullactuallstat forDirEntry metadata onWindows, preserveactualno-follow/nonregular/nlink1/reparse/identity guards, meaningfulcausalnegativecontrols andoriginal47ASTs held. ROOTlease ONLY test_entrypoint_static.py onefailedclosed-build-contextfunction: exact4reviewedallowentries + assertCOPYonly4whls0444/no lockinruntimedir; everyotherfunction/oldassertionheld. No otherfile/sourcepolicychange."
first = next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first] = "- 2026-10-30: نجحت٤٧حالة لأداة الصورة؛ ظهر إخفاق في بيانات الملفات الفعلية علىWindowsوإخفاق في قائمة الفحص القديمة للصورة. حُفظت النتائج وطُلِب إصلاح السبب والتحقق المتأثر فقط. لا اعتماد للسياق قبل إصلاحهما."
ix = next(i for i,line in enumerate(lines) if line.startswith("| P6 deterministic offline ARM image context |"))
lines[ix] = "| P6 deterministic offline ARM image context | ROOT01a187fc / win-naji; samecoreowner2file repair/ROOT1testfunction | " + proof + " ExactrepairleasesinNow; newcontext/nativefailed+affectedrepairNEXT. |"
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): preserve context failures and claim narrow repairs"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
