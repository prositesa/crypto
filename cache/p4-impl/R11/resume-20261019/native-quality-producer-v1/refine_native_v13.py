"""Preserve typed draft12 and factor the closed native CAS without callbacks."""
from pathlib import Path
import ast
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v13'
assert not SOURCE.exists()
shutil.copytree(HERE / 'candidates-v12', SOURCE)


def once(text, before, after):
    assert text.count(before) == 1, (text.count(before), before[:120])
    return text.replace(before, after)


path = SOURCE / 'src/trader/admin/ctl/market_source.py'
text = path.read_text(encoding='utf-8')
text = text.replace('(invocation, True)', '(invocation, True)  # noqa: FBT003 - fixed held C descriptor __set__ signature')
text = text.replace('(slot, True)', '(slot, True)  # noqa: FBT003 - fixed held C descriptor __set__ signature')
text = text.replace('(slot, False)', '(slot, False)  # noqa: FBT003 - fixed held C descriptor __set__ signature')
text = once(text, '''    context = _nq_root_context(source, operations)
    if context is None:
        return None
    slots = _nq_scope_slots(raw["_slots"])
    if slots is None:
        return None
    slot = slots.get((_SourceFamily.QUALITY, key))
    if type(slot) is not _ProducerSlot:
        return None''', '''    context = _nq_root_context(source, operations)
    slots = _nq_scope_slots(raw["_slots"])
    slot = None if slots is None else slots.get((_SourceFamily.QUALITY, key))
    if context is None or slots is None or type(slot) is not _ProducerSlot:
        return None''')
path.write_bytes(text.encode())

path = SOURCE / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
text = once(text, '    _ProducerCompletion,', '    _ProducerCompletion,\n    _ProducerInvocation,')
text = once(text, '        native_check: Callable[[], bool] = lambda: False', '        native_check = _native_not_current')
text = once(text, '            native_check = (lambda: False) if native_lease is None else native_lease[1]',
            '            native_check = _native_not_current if native_lease is None else native_lease[1]')
start = text.index('        repository = self._repository if native_update is None else None')
end = text.index('        _discard_attempt(', start)
text = text[:start] + '''        if family is _SourceFamily.RISK_LISTING:
            operations._validate_risk_listing(invocation)  # noqa: SLF001 - final fixed native check outside lock
        result = _store_market_candidate(
            self, owner, operations, completed, expected_root, candidate,
            native_lease, native_ready, native_check,
        )
''' + text[end:]
text = text.replace('operations, completed, native_update is not None, native_lease',
                    'operations, completed, native=native_update is not None, lease=native_lease')
text = once(text, 'def _native_completion_lease(', '''def _native_not_current() -> bool:
    return False


def _store_market_candidate(
    controller: OwnedMarketController, owner: object, operations: _SourceOperations,
    completed: _ProducerCompletion, expected_root: "_Root", candidate: "_Root",
    lease: "_NativeOperationLease | None", native_ready: bool,
    native_check: Callable[[], bool],
) -> MarketSourcePublishStatus:
    if lease is not None:
        store, publication = lease[6], lease[7]
        with publication:
            # Validate native keys/storage first; the following fixed-string
            # lookup and store cannot call a donated hash/equality/descriptor.
            if native_ready and native_check() and store.get("_root") is expected_root:
                store["_root"] = candidate
                return MarketSourcePublishStatus.PUBLISHED
            return MarketSourcePublishStatus.STALE
    repository = controller._repository  # noqa: SLF001 - original legacy CAS
    with repository._publication:  # noqa: SLF001 - original legacy CAS
        if (native_ready and repository._root is expected_root  # noqa: SLF001 - original legacy CAS
                and controller._owner is owner  # noqa: SLF001 - original legacy CAS
                and operations in controller._operations  # noqa: SLF001 - original legacy CAS
                and operations._valid(completed)):  # noqa: SLF001 - original legacy CAS
            repository._root = candidate  # noqa: SLF001 - original legacy CAS
            return MarketSourcePublishStatus.PUBLISHED
        return MarketSourcePublishStatus.STALE


def _native_completion_lease(''')
text = once(text, '    from trader.admin.ctl.market_source import _NQ_LEASE, BinanceMarketSource',
            '    from trader.admin.ctl.market_source import _NQ_LEASE, BinanceMarketSource  # noqa: PLC0415 - fixed cyclic native lease')
text = once(text, '    native: bool,', '    *, native: bool,')
text = text.replace('    return operations._valid(completed)', '    return operations._valid(completed)  # noqa: SLF001 - unchanged legacy dispatch')
text = text.replace('        operations._discard(completed)', '        operations._discard(completed)  # noqa: SLF001 - unchanged legacy dispatch')
text = text.replace('        from trader.admin.ctl.market_source import _NQ_DISCARD',
                    '        from trader.admin.ctl.market_source import _NQ_DISCARD  # noqa: PLC0415 - fixed cyclic native cleanup')
path.write_bytes(text.encode())

path = SOURCE / 'tests/unit/ctl/test_native_quality_producer.py'
text = path.read_text(encoding='utf-8')
text = text.replace('    from types import MethodType\n', '    from types import MethodType  # noqa: PLC0415 - preserved causal regression local dependency\n')
text = text.replace('    from trader_domain.market_source import _SourceOperations\n', '    from trader_domain.market_source import _SourceOperations  # noqa: PLC0415 - preserved causal regression local dependency\n')
path.write_bytes(text.encode())
for path in SOURCE.rglob('*.py'):
    ast.parse(path.read_bytes())
print('draft13 syntax seven PASS')
