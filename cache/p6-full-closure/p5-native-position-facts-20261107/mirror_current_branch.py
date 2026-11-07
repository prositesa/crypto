from pathlib import Path
import importlib.util
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p5-native-position-facts'
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
source=(WORK/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefixes=['- **P5 native Binance position facts CURRENT:','| P5 native Binance position facts |']
replacements=[(p,next(line for line in source if line.startswith(p))) for p in prefixes]
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
module.update(ROOT,head,'docs: preserve actual position scope failure and bounded fixture-only remedy',replacements,
 '- ROOT فحص المراكز110 نجاحات و11 إخفاقًا في fixture الجديدة؛ حُفظت النتيجة وأصلح إدخال المفتاح الأصلي فقط، وإعادة الحالات11 وحدها جارية. الإنتاج ومراجعة مصدره ثابتان، ولا قبول كامل من نجاح جزئي.',cleanup_root_summaries=True)
