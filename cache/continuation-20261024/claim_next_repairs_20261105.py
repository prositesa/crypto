from pathlib import Path
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'))
update, checked=api['update'],api['checked']
ledger_suffix=(' Exact diagnosis 1ea382b0: new ledger mode=ro observer at182 plus unchanged writer210 are both legitimate; '
    'the test_single_writer exact opener pin remains1, causing all four architecture failures. TW1 hashes are current. '
    'BEFORE cache/source authoring Root extends SAME PR106 lease ONLY tests/unit/store/test_single_writer.py: '
    'pin the actual two own-ledger openers and add explicit observer read-only assurance with planted writable/extra opener mutants; '
    'preserve exact counts, wrong-package/core.db/market.db/Store-import refusals and all unrelated assertions/runtime cases. '
    'UID authors WHOLE-file cache proposal with source/AST preservation and static checks; independent batch review before adoption. '
    'CP3 DB_WRITE_FAILED occurred before the crash hook, inner cause UNKNOWN; no production change or CP3 retry authorized by this fixture goal.')
h1_suffix=(' AFTER independent fixture review c5be378e CLOSED0, Root accepts only whole330 test275c16ed / ready4cdc snapshot-binding correction. '
    'BEFORE constructing the baseline, claim immutable cache overlay OLD4dd+SOLE corrected test: all other2264 files and old product supervisor8e2f/receiver76f8 held, '
    'new ZIP/manifest explicitly all_git_blobs_match=false/base-head+overlay, never pure Git. '
    'Run genuine old-production Root x86 DAC baseline through unchanged pinned Root driver; earlier b724 BundleError remains BEFORE_DAC/unqualified. '
    'Only after actual EACCES witness adopt the same whole fixture into PR48 and run the same six Root controls on reviewed product remedy. '
    'No ARM execution/emulation, target widening, private metadata exposure or full release/phase claim.')

for work in (ROOT/'.claude/worktrees/existing-ledger-startup', ROOT/'.claude/worktrees/p6-attestd-runkinds', ROOT):
    text=(work/'docs/HANDOFF.md').read_text(encoding='utf-8')
    lines=text.splitlines()
    replacements=[]
    ledger_prefix='- **P6 existing ledger startup precondition CURRENT'
    h1_prefix='- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT'
    if work.name=='existing-ledger-startup' or work==ROOT:
        line=next(x for x in lines if x.startswith(ledger_prefix))
        replacements.append((ledger_prefix,line+ledger_suffix))
        row=next(x for x in lines if x.startswith('| P6 existing ledger startup precondition |'))
        replacements.append(('| P6 existing ledger startup precondition |',row[:-2]+ledger_suffix+' |'))
    if work.name=='p6-attestd-runkinds' or work==ROOT:
        line=next(x for x in lines if x.startswith(h1_prefix))
        line=line.replace('x86 failed8 remains RUNNING','x86 failed8 also8PASS / e253db4cb8e5238591fe9a3660f30f66c55af7e83fafa049f5cde892a1257188, all identities held')
        line=line.replace('fixture v2 4cdc awaits independent review and genuine old-production DAC witness','fixture v2 4cdc independently reviewed c5be378e; genuine old-production DAC witness next')
        replacements.append((h1_prefix,line+h1_suffix))
        row=next(x for x in lines if x.startswith('| P6 integrated high-priority fixture regressions |'))
        row=row.replace('x86 failed8 remains RUNNING','x86 failed8 also8PASS / e253db4c, source held')
        replacements.append(('| P6 integrated high-priority fixture regressions |',row[:-2]+h1_suffix+' |'))
    update(work,checked(work,'git','rev-parse','HEAD'),'docs: claim exact architecture fixture and Root DAC baseline repairs',replacements,
        '- ROOT آخر نتيجة: الثماني نجحت الآن على الراوتر واللابتوب؛ النتيجة المتكاملة الأصلية محفوظة. حُجز تصحيح فحص اتصالات ledger وإثبات صلاحيات تشغيل العامل بملفات منفصلة؛ قبول المنتج والمرحلتين ما زال مفتوحًا.')
