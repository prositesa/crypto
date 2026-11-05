from pathlib import Path
import runpy
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/existing-ledger-startup'
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'))
checked,update=api['checked'],api['update']
assert checked(WORK,'git','rev-parse','HEAD')=='0521e73548e840ac8c5f5385ec78c86b2fa6f928'
target=checked(WORK,'git','rev-parse','origin/main');assert target=='256a4dc40852ad301b2ecd0985d329822ce19d2f'
suffix=(' BEFORE current dependency integration Root claims ordinary merge of exact main256a4dc40852ad301b2ecd0985d329822ce19d2f into SAME PR106. '
 'Actual newly merged inputs include pyproject/trader.obs scanner, Domain outage_model/wizard_model and architecture contract/tripwire rules (PR109-111). '
 'Preserve guard4 production/test pins2d05 plus reviewed whole single_writer097a; preserve every original failure/rawreceipt, no force/rebase or auto-main merge. '
 'Resolve coordination conflicts by retaining current main owners and this current row; save all conflict stages. '
 'After exact new-input qualification run affected architecture literal files plus exact old failed CP3 with unchanged passive context plugin if preclaimed; no guessed cause/newbudget/assertion change. '
 'Only then current full authoritative gate if affected checks qualify. Originalff7 staysRED; any focused CP3 pass is NONREPRODUCTION, never whole-gate promotion.')
for work in (WORK,ROOT):
    lines=(work/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
    prefix='- **P6 existing ledger startup precondition CURRENT';line=next(x for x in lines if x.startswith(prefix))
    rowprefix='| P6 existing ledger startup precondition |';row=next(x for x in lines if x.startswith(rowprefix))
    update(work,checked(work,'git','rev-parse','HEAD'),'docs: claim ledger current-main dependency qualification before merge',[
      (prefix,line+suffix),(rowprefix,row[:-2]+suffix+' |')],
      '- ROOT متطلب الخزنة: حُجز دمج آخر مدخلات main في نفس الفرع، مع حفظ المصدر والإخفاقات. فحوص المدخلات المتأثرة تسبق أي بوابة كاملة جديدة؛ نجاح43 لا يغيّر النتيجة الأصلية الحمراء.')
