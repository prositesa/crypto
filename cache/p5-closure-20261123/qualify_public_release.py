"""Invoke the shared full qualifier against the retained exact release input."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

canon = Path('C:/Users/NSDAA/CRYPTO')
plan = json.loads((canon / '.cache/integration/public-market-20261124/final-qualification-source.json').read_bytes())
leg, target = sys.argv[1:]
assert leg in ('A', 'B') and target in ('x86', 'test3')
source = Path(plan['source'])
spec = importlib.util.spec_from_file_location('receipt', canon / '_wf/claude-85437152/run_with_receipt.py')
assert spec and spec.loader
receipt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receipt)
identity = receipt.ident(source)
assert receipt.unchanged(plan['identity'], identity) and not identity['status_porcelain']
kind = 'x86' if target == 'x86' else 'native'
label = plan['labels'][kind + '_' + leg]
assert not (canon / '.cache/integration/qualifications' / label).exists()
print('FULL QUALIFICATION', label, 'HEAD', plan['head'], 'BASE', plan['base'], flush=True)
raise SystemExit(subprocess.run(['C:/Python314/python.exe', '-I', '-X', 'utf8',
    str(canon / '_wf/claude-85437152/qualify.py'), str(source), label,
    '--leg', leg, '--target', target, '--base', plan['base']], cwd=source).returncode)
