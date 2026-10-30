from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
evidence=root/".cache/p6-full-closure/image-context-v1/repair-direntry-v1"
expected={"scripts/deploy/build_image_context.py":"ef144b27ead58d0acfb31933eb7acc61ab79632b15d2582d5901d4e98e83e247","tests/unit/deploy/test_image_context.py":"2675fc67c68eeec1a35ea1a6e30c9334fbb09fa929ebee2f9ecf0c60a4395e0f"}
for name,sha in expected.items():
    raw=(repo/name).read_bytes()
    assert b"\r\n" not in raw and hashlib.sha256(raw).hexdigest()==sha,name
receipt=json.loads((evidence/"ready-static.json").read_text(encoding="utf-8"))
handoff=repo/"docs/HANDOFF.md"
lines=handoff.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]+=" ADOPTED direntrystatcausalrepair tool ef144b27/test2675fc67: ONLY_scan usesPath.lstatfullnativeWindowsmetadata; everyguardif/type/nlink/reparse/size andallotherproductionASTsheld, old17/47testASTsheld, new4controls+affected5=NATIVE9UNRUN. ActualbeforeDirEntry.nlink0vsPath.nlink1 on1744files proved. Separateoriginalnative source4generated.cache/logextras remaincorrectlyREFUSED; ROOTwillmakeNEWcleanexportfromoriginalverifiedZIP/1740trackedfileswithoutdeletingoriginalevidence. No cacheexceptions/guardwaiver."
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 deterministic offline ARM image context |"))
lines[ix]+=" Repairtool ef144b27/test2675fc67 staticGREEN/new4+affected5native9pending; closedsettest5bee failed1pending; actualcontextUNQUALIFIEDuntilnewcleanexportpass."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: أُصلحت قراءة بيانات الملفات فيWindowsمع بقاء حظر الروابط والملفات الإضافية. فحص الإصلاح المحدد والسياق من تصديرGitنظيف هما التاليان؛ الإخفاقان الأصليان محفوظان ولا اعتماد للصورة بعد."
handoff.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add",*expected,"docs/HANDOFF.md"],["git","commit","-m","fix(p6): use complete file metadata for Windows image context scans"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
