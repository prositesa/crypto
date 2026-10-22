"""Close native storage/context guards; retain the initial sealed predicate."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v11'
path = SOURCE / 'src/trader/admin/ctl/market_source.py'
text = path.read_text(encoding='utf-8')
text = text.replace('    _ProducerCompletion,\n)', '    _ProducerCompletion,\n    _NativeQualityUpdate, OwnedMarketController,\n)')
text = text.replace('_NQ_OPERATION_CLASS = vars(_SourceOperations)', '''_NQ_OPERATION_CLASS = vars(_SourceOperations)
_NQ_CONTROLLER_CLASS = vars(OwnedMarketController)
_NQ_CONTROLLER_NAMESPACE = tuple(_NQ_CONTROLLER_CLASS.items())
_NQ_CONTROLLER_DICT = vars(OwnedMarketController)["__dict__"]''')
text = text.replace('    return raw\n\n\ndef _nq_scope_slots(', '''    if (type(raw["_revision"]) is not int or raw["_revision"] < 0
            or type(raw["_active"]) is not int or raw["_active"] < 0
            or type(raw["_owner"]) is not VerdictPublisher or type(raw["_sink"]) is not BinanceMarketSource
            or _nq_scope_slots(raw["_slots"]) is None):
        return None
    return raw


def _nq_root_context(source: "BinanceMarketSource", operations: _SourceOperations) -> tuple[object, Callable[[], bool]] | None:
    if not _nq_controller_original():
        return None
    controller = _nq_values(source, BinanceMarketSource)["_controller"]
    if type(controller) is not OwnedMarketController:
        return None
    raw = _NQ_CONTROLLER_DICT.__get__(controller, OwnedMarketController)
    if (type(raw) is not dict or len(raw) != _NQ_ROOT_FIELD_COUNT
            or any(type(key) is not str for key in raw)
            or any(key not in raw for key in ("_repository", "_owner", "_operations"))):
        return None
    repository, registry = raw["_repository"], raw["_operations"]
    if raw["_owner"] is not source or type(registry) is not frozenset or not any(item is operations for item in registry):
        return None
    get_storage = _NQ_CONTROLLER_DICT.__get__

    def current() -> bool:
        return bool(
            _nq_controller_original() and get_storage(controller, OwnedMarketController) is raw
            and len(raw) == _NQ_ROOT_FIELD_COUNT and all(type(key) is str for key in raw)
            and all(key in raw for key in ("_repository", "_owner", "_operations"))
            and raw["_owner"] is source and raw["_repository"] is repository
            and raw["_operations"] is registry
        )

    return repository, current


def _nq_controller_original() -> bool:
    return len(_NQ_CONTROLLER_CLASS) == len(_NQ_CONTROLLER_NAMESPACE) and all(
        _NQ_CONTROLLER_CLASS.get(name) is value for name, value in _NQ_CONTROLLER_NAMESPACE
    )


def _nq_scope_slots(''')
text = text.replace('    slot: _ProducerSlot, completed: _ProducerCompletion | None, updates: object,',
                    '    slot: _ProducerSlot, completed: _ProducerCompletion | None, updates: object,\n    root_current: Callable[[], bool],')
text = text.replace('    shape = _nq_descriptors(_ProducerCompletion)', '''    shape = _nq_descriptors(_ProducerCompletion)
    update = updates[0] if type(updates) is tuple and len(updates) == 1 else None
    original = _nq_values(update, _NativeQualityUpdate) if type(update) is _NativeQualityUpdate else None
    update_fields = _nq_readers(_NativeQualityUpdate)
    update_shape = _nq_descriptors(_NativeQualityUpdate)''')
text = text.replace('completed is not None and current() and _nq_descriptors_current(shape)', '''completed is not None and current() and root_current() and _nq_descriptors_current(shape)
            and original is not None and _nq_descriptors_current(update_shape)
            and all(update_fields[name](update, _NativeQualityUpdate) is value for name, value in original.items())''')
text = text.replace('controller = _nq_values(source, BinanceMarketSource)["_controller"]\n\n    def abort()', '''controller = _nq_values(source, BinanceMarketSource)["_controller"]
    root_context = _nq_root_context(source, inv["operations"](invocation, _ProducerInvocation))

    def abort()''')
text = text.replace('        _NQ_CONTROLLER_CLOSE(\n            controller,', '        if root_context is None or not root_context[1]():\n            return\n        _NQ_CONTROLLER_CLOSE(\n            controller,')
text = text.replace('    Callable[[], None],\n]\n_NQ_L_CURRENT', '    Callable[[], None],\n    object,\n]\n_NQ_ROOT_FIELD_COUNT: Final = 3\n_NQ_L_REPOSITORY: Final = 6\n_NQ_L_CURRENT')
text = text.replace('    slots = _nq_scope_slots(raw["_slots"])', '''    context = _nq_root_context(source, operations)
    if context is None:
        return None
    slots = _nq_scope_slots(raw["_slots"])''')
text = text.replace('_nq_claimed_predicate(current, invocation, slot, completed, updates)', '_nq_claimed_predicate(current, invocation, slot, completed, updates, context[1])')
text = text.replace('        _nq_success_action(slot),\n    )', '        _nq_success_action(slot),\n        context[0],\n    )')
path.write_bytes(text.encode())

path = SOURCE / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
text = text.replace('            native_check = (lambda: False) if native_final is None else native_final[1]',
                    '            native_check = (lambda: False) if native_lease is None else native_lease[1]')
text = text.replace('        repository = self._repository\n        if invocation.family is _SourceFamily.RISK_LISTING:',
                    '        repository = cast("MemoryRiskRepository", native_lease[6]) if native_lease is not None else self._repository\n        if invocation.family is _SourceFamily.RISK_LISTING:')
old = '''                and self._owner is owner
                and any(item is operations for item in self._operations)
                and (native_check() if native_update is not None else operations._valid(completed))  # noqa: SLF001 - legacy path only; native predicate is already fixed'''
new = '''                and (native_check() if native_update is not None else (
                    self._owner is owner and operations in self._operations
                    and operations._valid(completed)))  # noqa: SLF001 - dynamic dispatch belongs to the unchanged legacy path only'''
assert text.count(old) == 1
text = text.replace(old, new)
text = text.replace('from typing import TYPE_CHECKING, Callable', 'from typing import TYPE_CHECKING, Callable, cast')
path.write_bytes(text.encode())
