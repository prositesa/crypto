"""Native-only finite-operation correction; legacy lifecycle definitions untouched."""
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
TARGET = HERE / 'candidates-v10'
assert not TARGET.exists()
shutil.copytree(HERE / 'candidates-v8-unfixed', TARGET)


def once(text, old, new):
    assert text.count(old) == 1, old[:100]
    return text.replace(old, new)


path = TARGET / 'src/trader/admin/ctl/market_source.py'
text = path.read_text(encoding='utf-8')
text = text.replace('from trader.risk.market_source import _market_blocked', 'from trader.risk.market_source import OwnedMarketController, _market_blocked')
text = once(text, '\n    _ProducerInvocation,\n', '\n    _ProducerInvocation,\n    _ProducerCompletion,\n    _ProducerSlot,\n')
text = once(text, '    _NQRestRow,\n)', '    _NQRestRow,\n    _SourceOperations, _ProducerInvocation, _ProducerSlot, _ProducerCompletion,\n)')
text = once(text, '''        hub = _nq_values(self, BinanceMarketSource)["_hub"]
        publisher = _nq_values(hub, MarketHub)["_publisher"]''', '''        lease = _nq_lease(self, invocation)
        if lease is None:
            return False
        hub = _nq_values(self, BinanceMarketSource)["_hub"]
        publisher = _nq_values(hub, MarketHub)["_publisher"]''')
text = text.replace('            and invocation.operations._current(invocation)  # noqa: SLF001 - fixed native capture or detached mathematical scratch', '            and lease[_NQ_L_CURRENT]()')
start = text.index('    def _complete_native_quality(')
end = text.index('    def _native_quality_prepared(', start)
text = text[:start] + '''    def _complete_native_quality(self, invocation: _ProducerInvocation) -> MarketSourcePublishStatus:
        publisher = _nq_values(self._hub_required(), MarketHub)["_publisher"]
        candidate = _nq_values(publisher, VerdictPublisher).get("_native_quality_candidate")
        if type(candidate) is not tuple or len(candidate) != _NATIVE_PAIR:
            return MarketSourcePublishStatus.STALE
        update = candidate[1]
        if type(update) is not _NativeQualityUpdate or not _NQ_VALIDATE(self, invocation, update):
            return MarketSourcePublishStatus.STALE
        operations = _nq_values(invocation, _ProducerInvocation)["operations"]
        if _NQ_STAGE(operations, invocation, (update,)) is None:
            return MarketSourcePublishStatus.STALE
        # No callback occurs between the validated original stage and claim.
        completed = _NQ_CLAIM(operations, _SourceFamily.QUALITY, ("NATIVE_PASS",))
        if completed is None:
            return MarketSourcePublishStatus.STALE
        return _NQ_CONTROLLER_PUBLISH(self._controller, self, invocation.expected_root,
                                      _MarketDelta(completed, completed.updates))

''' + text[end:]
text = text.replace('not invocation.operations._current(  # noqa: SLF001 - fixed native capture or detached mathematical scratch\n            invocation\n        )', 'not _nq_current(self, invocation)')
text = text.replace('or not invocation.operations._current(invocation)  # noqa: SLF001 - fixed native final candidate check', 'or not _nq_current(self, invocation)')
start = text.index('        invocation = publisher._source_operations._begin(')
end = text.index('        candidate: tuple[_ProducerInvocation', start)
text = text[:start] + '''        operations = _nq_values(publisher, VerdictPublisher)["_source_operations"]
        raw_operations = _nq_operation_data(operations)
        if (raw_operations is None or raw_operations["_owner"] is not publisher
                or raw_operations["_sink"] is not self):
            raise NativeQualityUnavailableError("native operation metadata differs")
        invocation = _NQ_BEGIN(operations, _SourceFamily.QUALITY, ("NATIVE_PASS",),
                               "VerdictPublisher._produce_native_quality",
                               control=MarketControlKind.QUALITY_CLOSED)
        lease = _nq_lease(self, invocation)
        if lease is None:
            raise NativeQualityUnavailableError("native operation lease unavailable")
''' + text[end:]
text = text.replace('            prepared = self._native_quality_prepared(invocation)', '            prepared = _NQ_PREPARED(self, invocation)')
text = text.replace('            result = invocation.operations._complete(invocation)  # noqa: SLF001 - fixed native capture or detached mathematical scratch', '''            result = _NQ_COMPLETE(self, invocation)
            if result is MarketSourcePublishStatus.PUBLISHED:
                lease[_NQ_L_SUCCESS]()
            else:
                lease[_NQ_L_ABORT]()''')
text = text.replace('            invocation.operations._abort(invocation)  # noqa: SLF001 - fixed native capture or detached mathematical scratch', '            lease[_NQ_L_ABORT]()')
text = text.replace('            invocation.operations._end(invocation)  # noqa: SLF001 - fixed native capture or detached mathematical scratch', '            _NQ_END(lease)')
text += (HERE / 'native_operations_v9.txt').read_text(encoding='utf-8')
text += '''
_NQ_PREPARED = vars(BinanceMarketSource)["_native_quality_prepared"]
_NQ_COMPLETE = vars(BinanceMarketSource)["_complete_native_quality"]
_NQ_LEASE = _nq_lease
_NQ_DISCARD = _nq_native_discard
_NQ_END = _nq_native_end
'''
path.write_bytes(text.encode())

path = TARGET / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
text = once(text, 'from typing import ', 'from typing import Callable, ')
text = once(text, '''        operations = invocation.operations
        if (''', '''        operations = invocation.operations
        native_update = next((item for item in delta.updates if type(item) is _NativeQualityUpdate), None) if type(delta.updates) is tuple else None
        native_lease = _native_completion_lease(owner, completed) if native_update is not None else None
        if (''')
text = text.replace('            operations not in self._operations\n            or not operations._valid(completed)  # noqa: SLF001', '''            not any(item is operations for item in self._operations)
            or not _completion_current(operations, completed, native_update is not None, native_lease)''')
text = once(text, '''        native_update = next(
            (item for item in delta.updates if type(item) is _NativeQualityUpdate), None
        )
''', '')
text = once(text, '''            native_ready = _NQ_VALIDATE(owner, invocation, native_update)''', '''            native_ready = _NQ_VALIDATE(owner, invocation, native_update)
            native_final = _native_completion_lease(owner, completed)
            native_ready = native_ready and native_final is not None
            native_check = (lambda: False) if native_final is None else native_final[1]''')
text = text.replace('                and operations in self._operations\n                and operations._valid(completed)  # noqa: SLF001 - fixed pure private identity checks', '''                and any(item is operations for item in self._operations)
                and (native_check() if native_update is not None else operations._valid(completed))  # noqa: SLF001 - legacy path only; native predicate is already fixed''')
text = once(text, '''        operations._discard(completed)  # noqa: SLF001 - one consumed attempt, no retry''', '''        _discard_attempt(operations, completed, native_lease)''')
text += '''

def _native_completion_lease(owner: object, completed: _ProducerCompletion):
    from trader.admin.ctl.market_source import BinanceMarketSource, _NQ_LEASE
    if type(owner) is not BinanceMarketSource:
        return None
    return _NQ_LEASE(owner, completed.invocation, completed)


def _completion_current(operations: _SourceOperations, completed: _ProducerCompletion,
                        native: bool, lease) -> bool:
    if native:
        return lease is not None and lease[1]()
    return operations._valid(completed)


def _discard_attempt(operations: _SourceOperations, completed: _ProducerCompletion, lease) -> None:
    if lease is None:
        operations._discard(completed)
    else:
        from trader.admin.ctl.market_source import _NQ_DISCARD
        _NQ_DISCARD(lease)
'''
path.write_bytes(text.encode())
