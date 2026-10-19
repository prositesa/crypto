"""Build the isolated two-line candidate from the frozen split source."""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASELINE = HERE.parents[1] / 'split-work/xv_tops.py'
BASELINE_SHA = '99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a'
source = BASELINE.read_bytes()
assert hashlib.sha256(source).hexdigest() == BASELINE_SHA
text = source.decode('utf-8')
old = '    counts = COUNTS.setdefault(venue, [0, 0])\n'
assert text.count(old) == 1
text = text.replace(old, old + '    yield_every = 16 if venue == "binance" else 64\n')
old = '                        if received_since_yield >= 64:\n'
assert text.count(old) == 1
text = text.replace(old, '                        if received_since_yield >= yield_every:\n')
target = HERE / 'xv_tops.py'
target.write_text(text, encoding='utf-8', newline='')
print(hashlib.sha256(target.read_bytes()).hexdigest())
