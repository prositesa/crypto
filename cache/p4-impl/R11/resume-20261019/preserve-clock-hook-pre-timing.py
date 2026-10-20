"""Byte-exact recovery before root's pre-runtime virtual-driver correction."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
CACHE=Path(__file__).resolve().parent
freeze=CACHE/"runtime-clock-hooks-test-freeze.json"
assert hashlib.sha256(freeze.read_bytes()).hexdigest()=="6fe44929a5300f64e4319aaa6cc762d3915fdfecc5339079e0794683b6f671a4"
items=json.loads(freeze.read_bytes())["files"]
history=CACHE/"runtime-clock-hooks-test-history/pre-timing-correction-6fe44929"
history.mkdir(exist_ok=False)
for name,expected in items.items():
    raw=(ROOT/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==expected["sha256"],name
    destination=history/name
    destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open("xb") as handle:handle.write(raw)
for name in ("runtime-clock-hooks-test-freeze.json","runtime-clock-hooks-test-freeze.md",
    "runtime-clock-hook-tests-final-20261020T010347177187Z.json"):
    with (history/name).open("xb") as handle:handle.write((CACHE/name).read_bytes())
print(str(history.relative_to(ROOT)))
