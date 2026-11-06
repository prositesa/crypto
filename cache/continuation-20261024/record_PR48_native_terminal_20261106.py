from pathlib import Path
import json
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'))
main=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
replacements=[]
source=next(x for x in main if x.startswith('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'))
row=next(x for x in main if x.startswith('| P6 genuine HUMAN LOGOUT/REMOVE producer |'))
old=(WORK/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix=next(x.split(' (ROOT')[0] for x in old if x.startswith('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM'))
replacements.append((prefix,source))
replacements.append(('| P6 genuine HUMAN LOGOUT/REMOVE producer |',row))
head=api['update'](WORK,api['checked'](WORK,'git','rev-parse','HEAD'),
 'docs: record actual first ARM failures and current image fixture witness',replacements,
 '- ROOT فحص المصدرb715 الفعلي على الراوتر انتهى320 نجاحًا و24 إخفاقًا، والحالة حمراء محفوظة. فحص fixture الصورة القديم أيضًا فشل فعلًا باختلاف بصمة homes؛ الإصلاحات مقتصرة على مواضعها مع حفظ الناجح. لا قبول للحزمة أو نشر أو إغلاق٥/٦.')
record={'doc_head':head,'qualified_code_head':'b715586a7bb497a7b0252e17f74f2edb451bdd94',
        'actual_first_native':'320PASS24FAIL RED4776/3101, removedtrue/sourceheld',
        'old_imagefixture':'1FAIL log657efd34/sourceheld/removedtrue',
        'scope':'Docs-only terminal record, no production change/phaseacceptance'}
(ROOT/'.cache/continuation-20261024/PR48_NATIVE_TERMINAL_RECORD.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
