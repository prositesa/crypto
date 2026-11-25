"""Await each real child terminal before dependent preparation or extraction."""
from pathlib import Path
import argparse
import json
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument('builder', type=Path)
parser.add_argument('config', type=Path)
modes = parser.add_mutually_exclusive_group()
modes.add_argument('--finish-and-extract', action='store_true')
modes.add_argument('--monitor-after-receipt', action='store_true')
args = parser.parse_args()
builder, config = args.builder.resolve(strict=True), args.config.resolve()
workflow = Path(__file__).with_name('workflow_protection_cost_baseline.py')
if args.monitor_after_receipt:
    value = json.loads(config.read_text(encoding='utf-8'))
    label = value['label']
    assert isinstance(label, str) and label and not label.startswith('-')
    receipt_path = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts') / (label + '.json')
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    assert receipt['before']['head'] == value['head']
    assert receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
    assert receipt_path.with_name(label + '.stdout.txt').is_file()
    stages = (('monitor', [sys.executable, '-I', '-X', 'utf8', str(builder)]),)
elif args.finish_and_extract:
    label = json.loads(config.read_text(encoding='utf-8'))['label']
    assert isinstance(label, str) and label and not label.startswith('-')
    stages = (
        ('finish', [sys.executable, '-I', '-X', 'utf8', str(workflow), 'finish', str(config)]),
        ('extract', [sys.executable, '-I', '-X', 'utf8', str(builder), label]),
    )
else:
    stages = (
        ('configure', [sys.executable, '-I', '-X', 'utf8', str(builder)]),
        ('prepare', [sys.executable, '-I', '-X', 'utf8', str(workflow), 'prepare', str(config)]),
    )
for name, command in stages:
    result = subprocess.run(command, check=False)
    if result.returncode:
        print(f'PREPARATION_ABORTED stage={name} exit={result.returncode}', flush=True)
        raise SystemExit(result.returncode)
