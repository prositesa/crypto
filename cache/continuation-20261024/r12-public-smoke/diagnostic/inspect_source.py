"""Read-only bounded immutable source viewer; no project imports or native execution."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'linux-archives/P4-INDEP-BASELINE/source'
parser = argparse.ArgumentParser()
parser.add_argument('relative')
parser.add_argument('start', type=int)
parser.add_argument('end', type=int)
args = parser.parse_args()
path = (ROOT / args.relative).resolve()
assert path.is_relative_to(ROOT.resolve())
for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
    if args.start <= number <= args.end:
        print(f'{number}: {line}')
