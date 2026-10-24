"""Read-only literal search over one immutable source file."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'linux-archives/P4-INDEP-BASELINE/source'
parser = argparse.ArgumentParser()
parser.add_argument('relative')
parser.add_argument('needles', nargs='+')
args = parser.parse_args()
path = (ROOT / args.relative).resolve()
assert path.is_relative_to(ROOT.resolve())
for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
    if any(needle in line for needle in args.needles):
        print(f'{number}: {line}')
