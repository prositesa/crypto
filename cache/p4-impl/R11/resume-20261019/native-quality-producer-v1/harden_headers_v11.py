"""Preserve draft10; close the actual slot/header/storage association."""
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
TARGET = HERE / 'candidates-v11'
assert not TARGET.exists()
shutil.copytree(HERE / 'candidates-v10', TARGET)


def once(text, before, after):
    assert text.count(before) == 1, before[:120]
    return text.replace(before, after)


path = TARGET / 'src/trader/admin/ctl/market_source.py'
text = path.read_text(encoding='utf-8')
text = text.replace('    from trader.risk.market_source import OwnedMarketController\n', '')
start = text.index('def _nq_scope_slots(')
end = text.index('def _nq_readers(', start)
text = text[:start] + '''def _nq_scope_slots(value: object) -> dict[Any, Any] | None:
    # This exact owner is VerdictPublisher: its original registry has only the
    # legacy PASS and native NATIVE_PASS scopes, not an unbounded instrument map.
    if type(value) is not dict or len(value) > _NATIVE_PAIR:
        return None
    for scope in value:
        if (type(scope) is not tuple or len(scope) != _NATIVE_PAIR
                or scope[0] is not _SourceFamily.QUALITY or type(scope[1]) is not tuple
                or len(scope[1]) != 1 or type(scope[1][0]) is not str
                or scope[1][0] not in ("PASS", "NATIVE_PASS")):
            return None
    return value


def _nq_slot_member(slots: dict[Any, Any], key: tuple[str, ...], slot: _ProducerSlot) -> bool:
    # Scan at most the two closed native string keys; no enum/key hashing at CAS.
    return _nq_scope_slots(slots) is slots and any(
        scope[1][0] == key[0] and value is slot for scope, value in slots.items()
    )


def _nq_descriptors(kind: type[object]) -> tuple[Mapping[str, Any], tuple[tuple[str, Any], ...]]:
    return vars(kind), next(fields for owner, fields in _NQ_ACCESS if owner is kind)


def _nq_descriptors_current(snapshot: tuple[Mapping[str, Any], tuple[tuple[str, Any], ...]]) -> bool:
    namespace, fields = snapshot
    return all(namespace.get(name) is value for name, value in fields)


''' + text[end:]
start = text.index('def _nq_current_predicate(')
end = text.index('def _nq_claimed_predicate(', start)
text = text[:start] + '''def _nq_current_predicate(
    operations: _SourceOperations, raw: dict[str, Any], slots: dict[Any, Any],
    invocation: _ProducerInvocation, slot: _ProducerSlot, revision: int,
) -> Callable[[], bool]:
    """Fixed live header/membership checks; no live method/descriptor dispatch."""
    inv, cell = _nq_readers(_ProducerInvocation), _nq_readers(_ProducerSlot)
    owner, sink = raw["_owner"], raw["_sink"]
    key = inv["key"](invocation, _ProducerInvocation)
    callsite = inv["callsite"](invocation, _ProducerInvocation)
    expected_root = inv["expected_root"](invocation, _ProducerInvocation)
    get_storage = _NQ_OPERATION_DICT.__get__
    inv_shape, slot_shape = _nq_descriptors(_ProducerInvocation), _nq_descriptors(_ProducerSlot)

    def current() -> bool:
        if (not _nq_operations_original() or not _nq_descriptors_current(inv_shape)
                or not _nq_descriptors_current(slot_shape)
                or get_storage(operations, _SourceOperations) is not raw
                or len(raw) != len(_NQ_OPERATION_FIELDS)
                or any(type(name) is not str for name in raw)
                or any(name not in raw for name in _NQ_OPERATION_FIELDS)):
            return False
        active = cell["active"](slot, _ProducerSlot)
        now_revision = cell["revision"](slot, _ProducerSlot)
        inv_revision = inv["revision"](invocation, _ProducerInvocation)
        return bool(
            raw["_owner"] is owner and raw["_sink"] is sink and raw["_slots"] is slots
            and _nq_slot_member(slots, key, slot)
            and inv["operations"](invocation, _ProducerInvocation) is operations
            and inv["owner"](invocation, _ProducerInvocation) is owner
            and inv["family"](invocation, _ProducerInvocation) is _SourceFamily.QUALITY
            and inv["key"](invocation, _ProducerInvocation) is key
            and inv["callsite"](invocation, _ProducerInvocation) is callsite
            and inv["expected_root"](invocation, _ProducerInvocation) is expected_root
            and inv["ended"](invocation, _ProducerInvocation) is False
            and inv["aborted"](invocation, _ProducerInvocation) is False
            and type(inv_revision) is int and inv_revision == revision
            and type(now_revision) is int and now_revision == revision
            and type(active) is list and len(active) == 1 and active[0] is invocation
        )

    return current


''' + text[end:]
start = text.index('def _nq_claimed_predicate(')
end = text.index('def _nq_cleanup_fields(', start)
text = text[:start] + '''def _nq_claimed_predicate(
    current: Callable[[], bool], invocation: _ProducerInvocation,
    slot: _ProducerSlot, completed: _ProducerCompletion | None, updates: object,
) -> Callable[[], bool]:
    cell, complete = _nq_readers(_ProducerSlot), _nq_readers(_ProducerCompletion)
    shape = _nq_descriptors(_ProducerCompletion)

    def claimed() -> bool:
        return bool(
            completed is not None and current() and _nq_descriptors_current(shape)
            and cell["pending"](slot, _ProducerSlot) is completed
            and complete["invocation"](completed, _ProducerCompletion) is invocation
            and complete["updates"](completed, _ProducerCompletion) is updates
            and complete["claimed"](completed, _ProducerCompletion) is True
        )

    return claimed


''' + text[end:]
text = text.replace('    completed: _ProducerCompletion | None = None,\n) -> _NativeOperationLease | None:',
                    '    completed: _ProducerCompletion | None = None, updates: object = None,\n) -> _NativeOperationLease | None:')
text = text.replace('    if completed is not None:\n        _nq_values(completed, _ProducerCompletion)', '''    if completed is not None:
        header = _nq_values(completed, _ProducerCompletion)
        if header["invocation"] is not invocation or header["updates"] is not updates:
            return None''')
text = text.replace('_nq_claimed_predicate(current, invocation, slot, completed)', '_nq_claimed_predicate(current, invocation, slot, completed, updates)')
# A closed factory rejects a changed data descriptor before any normal attr read.
text += '''

def _nq_checked_lease(source: "BinanceMarketSource", invocation: _ProducerInvocation,
                      completed: _ProducerCompletion | None = None, updates: object = None) -> _NativeOperationLease | None:
    try:
        return _nq_lease(source, invocation, completed, updates)
    except NativeQualityUnavailableError:
        return None
'''
text = text.replace('_NQ_LEASE = _nq_lease', '_NQ_LEASE = _nq_checked_lease')
# Call sites declared earlier deliberately use the same checked original factory.
text = text.replace('lease = _nq_lease(self, invocation)', 'lease = _NQ_LEASE(self, invocation)')
text = text.replace('    lease = _nq_lease(source, invocation)', '    lease = _NQ_LEASE(source, invocation)')
# Complete path preserves a typed original return.
text = text.replace('return _NQ_CONTROLLER_PUBLISH(', 'return cast("MarketSourcePublishStatus", _NQ_CONTROLLER_PUBLISH(')
text = text.replace('_MarketDelta(completed, completed.updates),\n        )', '_MarketDelta(completed, completed.updates),\n        ))')
path.write_bytes(text.encode())

path = TARGET / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
text = text.replace('_native_completion_lease(owner, completed)', '_native_completion_lease(owner, invocation, completed, delta.updates)')
text = text.replace('        native_ready = True', '        native_ready = True\n        native_check: Callable[[], bool] = lambda: False')
start = text.index('def _native_completion_lease(')
text = text[:start] + '''def _native_completion_lease(owner: object, invocation: _ProducerInvocation,
                             completed: _ProducerCompletion, updates: object):
    from trader.admin.ctl.market_source import BinanceMarketSource, _NQ_LEASE
    if type(owner) is not BinanceMarketSource:
        return None
    return _NQ_LEASE(owner, invocation, completed, updates)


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
