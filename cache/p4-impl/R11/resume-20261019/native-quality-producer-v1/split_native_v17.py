"""Keep v16; preserve the original legacy publish body beside native-only CAS."""
from pathlib import Path
import ast
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v17'
assert not SOURCE.exists()
shutil.copytree(HERE / 'candidates-v16', SOURCE)
path = SOURCE / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
old = (HERE / 'baseline/src/trader/risk/market_source.py').read_text(encoding='utf-8')


def method(source):
    tree = ast.parse(source)
    owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'OwnedMarketController')
    fn = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == '_publish')
    return fn, ''.join(source.splitlines(keepends=True)[fn.lineno-1:fn.end_lineno])


old_node, legacy = method(old)
node, native = method(text)
legacy = legacy.replace('        completed = delta.completion\n', '''        if type(delta.updates) is tuple and any(type(item) is _NativeQualityUpdate for item in delta.updates):
            return _NQ_NATIVE_PUBLISH(self, owner, expected_root, delta)
        completed = delta.completion
''', 1)
legacy = legacy.replace('_OwnedMarket(governing, rows, fences)', '_OwnedMarket(governing, rows, fences, market.native_quality)')
native = native.replace('    def _publish(', '    def _publish_native(', 1)
start = native.index('        native_update = (')
end = native.index('        market = expected_root.market', start)
native = native[:start] + '''        if type(updates) is not tuple or len(updates) != 1 or type(updates[0]) is not _NativeQualityUpdate:
            return MarketSourcePublishStatus.STALE
        native_update = updates[0]
        native_lease = _native_completion_lease(owner, invocation, completed, updates)
        if native_lease is None or not native_lease[1]() or invocation.expected_root is not expected_root:
            return MarketSourcePublishStatus.STALE
        family, key = invocation.family, invocation.key
''' + native[end:]
native = native.replace('        native_ready = True\n        native_check = _native_not_current\n        if native_update is not None:\n', '')
# The old native-only block is now unconditional, preserving its exact ordering.
start = native.index('            from trader.admin.ctl.market_source import _NQ_VALIDATE')
end = native.index('        ordinary = ', start)
block = '\n'.join(line[4:] if line.startswith('    ') else line for line in native[start:end].splitlines()) + '\n'
native = native[:start] + block + native[end:]
start = native.index('        ordinary = ')
end = native.index('        # An ordinary row tick', start)
native = native[:start] + native[end:]
native = native.replace('        if family is _SourceFamily.RISK_LISTING:\n            operations._validate_risk_listing(invocation)  # noqa: SLF001 - final fixed native check outside lock\n', '')
start = native.index('        result = _store_market_candidate(')
end = native.index('        return result', start)
native = native[:start] + '''        result = _store_native_candidate(native_lease, expected_root, candidate, (native_ready, native_check))
        _discard_native_attempt(native_lease)
''' + native[end:]
lines = text.splitlines(keepends=True)
text = ''.join(lines[:node.lineno-1]) + legacy + '\n\n' + native + ''.join(lines[node.end_lineno:])
start = text.index('def _store_market_candidate(')
end = text.index('def _native_completion_lease(', start)
text = text[:start] + '''def _store_native_candidate(
    lease: "_NativeOperationLease", expected_root: "_Root", candidate: "_Root",
    final: tuple[bool, Callable[[], bool]],
) -> MarketSourcePublishStatus:
    native_ready, native_check = final
    store, publication = lease[6], lease[7]
    with publication:
        # First establish original storage and native string keys. The lookup
        # and store below do not call a live descriptor/hash/equality protocol.
        if native_ready and native_check() and store.get("_root") is expected_root:
            store["_root"] = candidate
            return MarketSourcePublishStatus.PUBLISHED
        return MarketSourcePublishStatus.STALE


''' + text[end:]
start = text.index('def _completion_current(')
text = text[:start] + '''def _discard_native_attempt(lease: "_NativeOperationLease") -> None:
    from trader.admin.ctl.market_source import _NQ_DISCARD  # noqa: PLC0415 - fixed cyclic native cleanup

    _NQ_DISCARD(lease)


_NQ_NATIVE_PUBLISH = vars(OwnedMarketController)["_publish_native"]
'''
path.write_bytes(text.encode())
for path in SOURCE.rglob('*.py'):
    ast.parse(path.read_bytes())
print('draft17 syntax seven PASS')
