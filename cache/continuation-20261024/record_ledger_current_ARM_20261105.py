from pathlib import Path
import json
import runpy
import shutil

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/existing-ledger-startup'
HERE=ROOT/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/existing-ledger-guard/current-main-integration-20261105/merge-main-256a'
raw=WORK/'.cache/linux-gate/P6-LEDGER-MAIN256A-AFFECTED-ARM/run-0001'
summary=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert summary['steps']['pytest-B']['report']['outcomes']=={'passed':1443} and summary['router']['removed']
shutil.copytree(raw,HERE/'native-affected-3dff')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'));update,checked=api['update'],api['checked']
for work in (WORK,ROOT):
    lines=(work/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 existing ledger startup precondition CURRENT';line=next(x for x in lines if x.startswith(prefix))
    suffix=(' ACTUAL current source main256a integration3dffde31b/2061ZIPb73aa0aa, protectedguard+singlewriter097a pins held; proof merge-main-256a/INTEGRATION_QUALIFICATION.json. '
      'FIRST affected11architecture+WHOLEsingle_writer43+onlyoldfailedCP3 actualARM1443PASS6ac3358a/sourceheld/strictremovedtrue; CPUactive read-only observation did not stop/rerun it. '
      'CP3pass is NONREPRODUCTION onnewinputs, notcause resolution/originalff7upgrade. x86SAME1443 pending. '
      'BEFORE any new full gate Root claims conditional FULL-CURRENT-R2 only AFTER actualx86 affected exit0/strictsourceidentity, then immutable docs-only frozen current program after verifying allnon-HANDOFF2060 files exact3dff. '
      'Dependency readiness must failfast; x86RED prohibits fullstart. Fresh fullTools+A+B stillrequired; sourceReview/native60/43EACH retainedbounded, no ready/automerge/fullP6claim.')
    line+=suffix;rowprefix='| P6 existing ledger startup precondition |';row=next(x for x in lines if x.startswith(rowprefix));row=row[:-2]+suffix+' |'
    update(work,checked(work,'git','rev-parse','HEAD'),'docs: record current native ledger architecture and condition full gate on x86 readiness',[(prefix,line),(rowprefix,row)],
      '- ROOT متطلب الخزنة بعد main:1443 نجاحًا على الراوتر مع تنظيف التنفيذ. عدم تكرار CP3 لا يفسر الإخفاق القديم؛ اللابتوب قيد الانتظار، والبوابة الكاملة التالية مشروطة بنجاحه الفعلي.')
