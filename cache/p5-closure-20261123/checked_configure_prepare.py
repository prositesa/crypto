"""Never dispatch dependent frozen preparation after a configuration refusal."""
from pathlib import Path
import argparse
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument('builder', type=Path)
parser.add_argument('config', type=Path)
args = parser.parse_args()
builder, config = args.builder.resolve(strict=True), args.config.resolve()
workflow = Path(__file__).with_name('workflow_protection_cost_baseline.py')
for name, command in (
    ('configure', [sys.executable, '-I', '-X', 'utf8', str(builder)]),
    ('prepare', [sys.executable, '-I', '-X', 'utf8', str(workflow), 'prepare', str(config)]),
):
    result = subprocess.run(command, check=False)
    if result.returncode:
        print(f'PREPARATION_ABORTED stage={name} exit={result.returncode}', flush=True)
        raise SystemExit(result.returncode)
