"""Await each real child terminal before dependent preparation or extraction."""
from pathlib import Path
import argparse
import json
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument('builder', type=Path)
parser.add_argument('config', type=Path)
parser.add_argument('--finish-and-extract', action='store_true')
args = parser.parse_args()
builder, config = args.builder.resolve(strict=True), args.config.resolve()
workflow = Path(__file__).with_name('workflow_protection_cost_baseline.py')
if args.finish_and_extract:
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
