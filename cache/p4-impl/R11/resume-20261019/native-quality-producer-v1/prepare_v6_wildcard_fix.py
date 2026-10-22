"""Preserve executed v5 RED; fix only native wildcard entry/publication guards."""
import ast
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
SOURCE, TARGET = HERE / 'candidates-v5', HERE / 'candidates-v6'
assert not TARGET.exists()
shutil.copytree(SOURCE, TARGET)


def replace(relative, old, new):
    path = TARGET / relative
    text = path.read_text(encoding='utf-8')
    assert text.count(old) == 1, old
    path.write_bytes(text.replace(old, new).encode())


replace('src/trader/admin/ctl/market_source.py',
        '''        native = expected.market.native_quality
        if native is None or native.continuation is None:''',
        '''        if _market_blocked(expected.market, _SourceFamily.QUALITY, ("*",)):
            raise NativeQualityUnavailableError("native quality wildcard is closed")
        native = expected.market.native_quality
        if native is None or native.continuation is None:''')
replace('src/trader/risk/market_source.py',
        '''                len(delta.updates) != 1
                or type(owner) is not BinanceMarketSource''',
        '''                len(delta.updates) != 1
                or _market_blocked(market, _SourceFamily.QUALITY, ("*",))
                or type(owner) is not BinanceMarketSource''')
replace('tests/unit/ctl/test_native_quality_producer.py',
        '''    assert world.source.produce_native_quality() is not None
    owned = world.repository._capture_root().market
    assert _market_blocked(owned, _SourceFamily.QUALITY, ("NATIVE_PASS",))''',
        '''    before = _native(world)
    with pytest.raises(NativeQualityUnavailableError, match="wildcard is closed"):
        world.source.produce_native_quality()
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
    owned = world.repository._capture_root().market
    assert _market_blocked(owned, _SourceFamily.QUALITY, ("NATIVE_PASS",))''')
proof = {}
for path in sorted(TARGET.rglob('*.py')):
    name = path.relative_to(TARGET)
    old = SOURCE / name
    before, after = ast.parse(old.read_bytes()), ast.parse(path.read_bytes())
    if name.as_posix() == 'tests/unit/ctl/test_native_quality_producer.py':
        changed = 'test_native_pass_never_opens_an_existing_quality_wildcard'
        before.body = [n for n in before.body if not (isinstance(n, ast.FunctionDef) and n.name == changed)]
        after.body = [n for n in after.body if not (isinstance(n, ast.FunctionDef) and n.name == changed)]
        assert ast.dump(before, include_attributes=False) == ast.dump(after, include_attributes=False)
    proof[name.as_posix()] = {'v5_sha256': hashlib.sha256(old.read_bytes()).hexdigest(),
                              'v6_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                              'whole_AST_exact': ast.dump(before, include_attributes=False) == ast.dump(after, include_attributes=False)}
(HERE / 'v6-wildcard-delta-proof-initial.json').write_bytes((json.dumps({
    'scope': 'two native guards plus the proven wildcard regression oracle; all other44 cases AST exact',
    'legacy_index_blocked_covers_and_source_operations_unchanged': True, 'paths': proof,
}, indent=2) + '\n').encode())
print(json.dumps(proof, indent=2))
