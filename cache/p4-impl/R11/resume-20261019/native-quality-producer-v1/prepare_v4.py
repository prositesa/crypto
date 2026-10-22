"""New cache epoch; never overwrite the executed v3 inputs."""
from pathlib import Path
import ast
import hashlib
import json
import shutil

HERE = Path(__file__).resolve().parent
OLD = HERE / 'candidates-v3'
NEW = HERE / 'candidates-v4'
assert not NEW.exists()
shutil.copytree(OLD, NEW)


def change(name, callback):
    path = NEW / name
    text = path.read_text()
    path.write_bytes(callback(text).encode())


def once(text, old, new):
    assert text.count(old) == 1, old[:120]
    return text.replace(old, new)


def domain(text):
    text = text.replace('NativeQualityUnavailable', 'NativeQualityUnavailableError')
    text = once(text, 'from enum import StrEnum', 'from enum import StrEnum\nfrom math import isfinite')
    text = once(text, 'from trader_domain.contract_family import (', '''from trader_domain.clock_plan import (
    ClockDependency, CompiledClockPlan, check_clock_plan, compile_clock_plan,
)
from trader_domain.contract_family import (''')
    text = once(text, '    Admission,', '    Admission,\n    LinkPhase, MAX_LAG_SAMPLES,')
    text = once(text, '_PAIR_LENGTH: Final = 2', '_PAIR_LENGTH: Final = 2\n_NATIVE_ACTIVITY_ARITY: Final = 3')
    text = once(text, '    plan: object', '    plan: CompiledClockPlan')
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    # Local imports are unnecessary in this acyclic pure value owner.
    for node in sorted(ast.walk(tree), key=lambda n: getattr(n, 'lineno', 0), reverse=True):
        if isinstance(node, ast.ImportFrom) and node.col_offset and node.module == 'trader_domain.clock_plan':
            del lines[node.lineno - 1:node.end_lineno]
    text = ''.join(lines)
    before = '''    seen = tuple((_native(subject, str), _native(kind, InputKind))
                 for subject, kind in _native(row.seen, tuple))'''
    after = '''    seen_rows = []
    for pair in _native(row.seen, tuple):
        if type(pair) is not tuple or len(pair) != _PAIR_LENGTH:
            raise ValueError("native history seen shape")
        seen_rows.append((_native(pair[0], str), _native(pair[1], InputKind)))
    seen = tuple(seen_rows)'''
    text = once(text, before, after)
    text = once(text, '    asked: tuple[tuple[ContractVenue, int], ...]\n', '''    asked: tuple[tuple[ContractVenue, int], ...]

    def __post_init__(self) -> None:
        _validate_native_quality_raw(self)
''')
    text += (HERE / 'domain_validation_v4.txt').read_text()
    return text


change('src/trader_domain/quality_publication.py', domain)
for relative in (
    'src/trader/admin/ctl/market_source.py', 'src/trader/marketdata/publisher.py',
    'tests/unit/ctl/test_native_quality_producer.py',
):
    change(relative, lambda text: text.replace('NativeQualityUnavailable', 'NativeQualityUnavailableError'))

# Other transformations use explicit ranges of new code only.
def bridge(text):
    before = text.index('    def produce_native_quality(')
    after = text.index('    def close_control(', before)
    text = text[:before] + (HERE / 'bridge_methods_v4.txt').read_text() + '\n' + text[after:]
    before = text.index('# Closed native field access')
    text = text[:before] + (HERE / 'bridge_helpers_v4.txt').read_text()
    text = text.replace('from typing import TYPE_CHECKING, Final, Protocol, cast',
                        'from typing import TYPE_CHECKING, Any, Final, Protocol, cast')
    text = once(text, 'from trader.adapters.binance.client import ReadClient',
                (HERE / 'bridge_imports_v4.txt').read_text() + '\nfrom trader.adapters.binance.client import ReadClient')
    return text


change('src/trader/admin/ctl/market_source.py', bridge)

def controller(text):
    return once(text, '''        for patch in delta.updates:
            if type(patch) is _NativeQualityUpdate:
                continue
''', '''        ordinary = () if native_update is not None else delta.updates
        for patch in ordinary:
''')


change('src/trader/risk/market_source.py', controller)
for path in sorted(NEW.rglob('*.py')):
    ast.parse(path.read_bytes())
print(json.dumps({'epoch': 'v4-draft', 'paths': {str(p.relative_to(NEW)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in sorted(NEW.rglob('*.py'))}}, indent=2))
