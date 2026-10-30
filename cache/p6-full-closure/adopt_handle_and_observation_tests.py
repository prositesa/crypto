from pathlib import Path
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
def checked_commit(files,message,summary,update):
    path=repo/"docs/HANDOFF.md"
    lines=path.read_text(encoding="utf-8").splitlines()
    ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
    lines[ix]+=update
    first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
    lines[first]=summary
    path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
    for argv in (["git","add",*files,"docs/HANDOFF.md"],["git","commit","-m",message],["git","push","origin","claude/p6-attestd-runkinds"]):
        subprocess.run(argv,cwd=repo,check=True)
expected={"scripts/deploy/build_image_context.py":"ff48a831cab2a26a0d0bceaf50c14697342a0e5e17dfa4d739d619297585776e","tests/unit/deploy/test_image_context.py":"376e4c0a7f3e464a713e882f685909286c63fcb8495b0772c2629f8f31ca287f"}
for name,sha in expected.items():
    raw=(repo/name).read_bytes()
    assert b"\r\n" not in raw and hashlib.sha256(raw).hexdigest()==sha,name
checked_commit(list(expected),"fix(p6): correlate Windows file handles with native change and birth times","- 2026-10-30: حُفظ إصلاح تحققWindowsبتوقيتات النواة الحقيقية ومقبض يمنع الكتابة والاستبدال أثناء القراءة. نجحت القراءة الفعلية وستة ضوابط رفض؛ فحص الحالات الجديدة والسياق الكامل التاليان، ولا اعتماد للصورة بعد."," ADOPTEDWindowsnativehandle toolff48a831/test376e4c0a: fullpath/FDdev/ino/mode/nlink/size/mtime/birth/reparse plusnativeCreation/Change/Write/attrs; firstreadonly/no-follow/shareREADhandleHELDthroughentirecorrelation+read, no close/reopengap. Linux_identityandreadbodyASTexactin_read_posix, old51casesASTheld. Actual191862inventoryread/hash705a+6OScontrolsPASS, intermediateclose/reopencontrolfailurepreserved actual-controls-initial-failure.json andfixedbeforefreeze. New17+affected1 native18UNRUN; actualfullARMcontextcleanexportUNRUNnext. Currentpyprojectce7d0c9deltaonlyAR-SB-03/storeSQLpackage-data; Ruff/mypy/pytest/depssame, staticqualifiedcurrentinputs, architecturestillUNRUN. Receiptimage-context-v1/repair-handle-v1/ready-static.json.")

path="tests/unit/deploy/test_brain_startup.py"
raw=(repo/path).read_bytes()
assert hashlib.sha256(raw).hexdigest()=="207d1124a01b09f04f2abbe4e66c43faba60e2e6f063883a74e8ff590f7c016c" and b"\r\n" not in raw
production=repo/"deploy/router/brain_startup.py"
assert hashlib.sha256(production.read_bytes()).hexdigest()=="7944714223bdcc7500ce5428fe1c020d53edc1eef7b08e66d2a6ac256ae177c9"
checked_commit([path],"test(p6): expose observation refresh reader race with real UID and metadata","- 2026-10-30: حُفظت شواهد تشخيص ملاحظة المراجعة؛ المصدر لم يتغير. القراءة تتم بهوية١١٣١فعلية، مع شواهد لرفض تغيير المحتوى والصلاحيات والهوية. فحصها يسبق إصلاح النشر، والسادسة مفتوحة."," IR07TEST-FIRSTadoptedtest207d1124 ONLY; production79447142byteexactheld. Newordinarynonrootguard1 +sixindependentROOTcasesread/content/mode/inode/symlink/removed UNRUN. Actualrootownedfiles/actualUID1131read/actualstatbeforeafter, schedulinghookonly_write_all(realwriteheld), noUID/stat/atime/predicatefabrication. All11oldtestfunctions/cases/assertionsASTexact. Positive read mustpublishnewgeneration; originalsourceexpectedtofailactualtargetatimecheck, notpytest.raisesdesiredfailure. Fiveactualmutationnegativesmuststayrefused. NEXTfreeze/nativecausalbaselinebeforeexplicitproductionrepairrelease; samebatchIR07MINOROPEN. Receiptobservation-refresh-v1/test-only-207d1124a01b09f0/ready-static.json.")
