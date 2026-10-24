"""The two claimed test-only quote-grid refinements; no generation/oracle changes elsewhere."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-phase4-integration')
OUT = Path(__file__).resolve().parent / 'grid-repair'
ROWS = [
    ('tests/unit/risk/test_risk_math_properties.py',
     'test_kr12_activation_keeps_the_independent_reference_and_trip_nav_laws',
     [('st.integers(9500, 10500)', 'st.integers(95000, 105000)'),
      ('price_tick=10500,', 'price_tick=105000,'),
      ('price_tick=9986,', 'price_tick=99860,'),
      ('Decimal(price_tick).scaleb(-4)', 'Decimal(price_tick).scaleb(-5)')]),
    ('tests/unit/risk/test_engine_gate_properties.py',
     'test_kr12_usdt_only_collateral_keeps_other_venue_entry_independent_of_basis',
     [('st.integers(9000, 11000)', 'st.integers(90000, 110000)'),
      ('price_tick=9500)', 'price_tick=95000)'),
      ('price_tick=11000)', 'price_tick=110000)'),
      ('D(price_tick).scaleb(-4)', 'D(price_tick).scaleb(-5)')]),
]
OUT.mkdir(parents=True, exist_ok=True)
pins = {}
for path, name, replacements in ROWS:
    target = ROOT / path
    original = target.read_bytes()
    saved = OUT / 'before' / path
    assert not saved.exists(), 'do not reapply an already saved repair'
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(original)
    lines = original.decode('utf-8').splitlines(True)
    node = next(n for n in ast.parse(original).body if isinstance(n, ast.FunctionDef) and n.name == name)
    start = min([node.lineno, *[d.lineno for d in node.decorator_list]]) - 1
    stop = node.end_lineno
    block = ''.join(lines[start:stop])
    for old, new in replacements:
        assert block.count(old) == 1, (path, old)
        block = block.replace(old, new, 1)
    changed = (''.join(lines[:start]) + block + ''.join(lines[stop:])).encode('utf-8')
    ast.parse(changed)
    target.write_bytes(changed)
    pins[path] = {'before': hashlib.sha256(original).hexdigest(),
                  'after': hashlib.sha256(changed).hexdigest(), 'function': name,
                  'changes': replacements}
(OUT / 'application.json').write_text(json.dumps(pins, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps(pins, indent=2))
