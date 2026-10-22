"""Preserve draft11; close native fixed dispatch and captured repository CAS."""
from pathlib import Path
import ast
import hashlib
import json
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v12'
assert not SOURCE.exists()
shutil.copytree(HERE / 'candidates-v11', SOURCE)


def once(text, before, after):
    assert text.count(before) == 1, (text.count(before), before[:120])
    return text.replace(before, after)


path = SOURCE / 'src/trader/admin/ctl/market_source.py'
text = path.read_text(encoding='utf-8')
text = once(text, 'from collections import deque', 'from _thread import LockType\nfrom collections import deque')
text = once(text, 'from trader.risk.market_source import OwnedMarketController, _market_blocked',
            'from trader.risk.market_source import OwnedMarketController, _market_blocked\nfrom trader.risk.memory_store import MemoryRiskRepository')
text = once(text, '    from trader.risk.memory_store import MemoryRiskRepository, _Root',
            '    from trader.risk.memory_store import _Root')
text = once(text, '        own = _nq_values(self, BinanceMarketSource)\n        _nq_values(own["_bundle"], BinanceClockBundle)',
            '        own = _nq_values(self, BinanceMarketSource)\n        if not _nq_controller_original() or any(name in own for kind, name, _ in _NQ_METHODS if kind is BinanceMarketSource):\n            raise NativeQualityUnavailableError("native bridge dispatch changed")\n        _nq_values(own["_bundle"], BinanceClockBundle)')
text = once(text, '        self._check_links(hub)\n        return _NQ_ENTRY',
            '        _NQ_CHECK_LINKS(self, hub)\n        return _NQ_ENTRY')
text = once(text, '        publisher = _nq_values(self._hub_required(), MarketHub)["_publisher"]',
            '        source = _nq_values(self, BinanceMarketSource)\n        publisher = _nq_values(source["_hub"], MarketHub)["_publisher"]')
text = once(text, '            self._controller,\n            self,\n            invocation.expected_root,\n            _MarketDelta(completed, completed.updates),',
            '            source["_controller"],\n            self,\n            _nq_values(invocation, _ProducerInvocation)["expected_root"],\n            _MarketDelta(completed, _nq_values(completed, _ProducerCompletion)["updates"]),')
text = once(text, '        if self._controller._capture() is not expected or not _nq_current(self, invocation):',
            '        own = _nq_values(self, BinanceMarketSource)\n        if not _nq_current(self, invocation) or _NQ_CONTROLLER_CAPTURE(own["_controller"]) is not expected:')
text = once(text, '        clock = self._bundle._clock  # noqa: SLF001 - fixed native capture or detached mathematical scratch',
            '        clock = _nq_values(own["_bundle"], BinanceClockBundle)["_clock"]')
text = once(text, '        if (\n            type(publisher) is not VerdictPublisher\n            or publisher is not self._hub_required()._publisher  # noqa: SLF001 - fixed native capture or detached mathematical scratch\n        ):',
            '        own = _nq_values(self, BinanceMarketSource)\n        if (\n            type(publisher) is not VerdictPublisher\n            or publisher is not _nq_values(own["_hub"], MarketHub)["_publisher"]\n        ):')
text = once(text, '        if type(self._bundle._clock) is not SystemClock:  # noqa: SLF001 - fixed native capture or detached mathematical scratch',
            '        if type(_nq_values(own["_bundle"], BinanceClockBundle)["_clock"]) is not SystemClock:')
text = once(text, '            or raw_operations["_sink"] is not self\n        ):',
            '            or raw_operations["_sink"] is not self\n            or _nq_root_context(self, operations) is None\n        ):')
text = once(text, '                self._controller._capture() is not invocation.expected_root  # noqa: SLF001 - fixed native final candidate check\n                or not _nq_current(self, invocation)',
            '                not lease[_NQ_L_CURRENT]()\n                or _NQ_CONTROLLER_CAPTURE(own["_controller"]) is not _nq_values(invocation, _ProducerInvocation)["expected_root"]')
text = once(text, '        hub = self._hub_required()\n        self._check_links(hub)\n        store = _nq_values(hub._store, MarketStateStore)',
            '        hub = _nq_values(self, BinanceMarketSource)["_hub"]\n        _NQ_CHECK_LINKS(self, hub)\n        store = _nq_values(hub._store, MarketStateStore)')
text = once(text, '                "_hub_required",\n', '                "_hub_required",\n                "_registered",\n                "_source_begin",\n                "_source_abort",\n')
text = once(text, '_NQ_OPERATION_DICT = vars(_SourceOperations)["__dict__"]',
            '_NQ_REPOSITORY_CLASS = vars(MemoryRiskRepository)\n_NQ_REPOSITORY_NAMESPACE = tuple(_NQ_REPOSITORY_CLASS.items())\n_NQ_REPOSITORY_DICT = vars(MemoryRiskRepository)["__dict__"]\n_NQ_OPERATION_DICT = vars(_SourceOperations)["__dict__"]')
text = once(text, '_NQ_CONTROLLER_CLOSE = vars(OwnedMarketController)["_close"]',
            '_NQ_CONTROLLER_CLOSE = vars(OwnedMarketController)["_close"]\n_NQ_CONTROLLER_CAPTURE = vars(OwnedMarketController)["_capture"]\n_NQ_CHECK_LINKS = vars(BinanceMarketSource)["_check_links"]')
start = text.index('def _nq_root_context(')
end = text.index('def _nq_controller_original(', start)
text = text[:start] + '''def _nq_root_context(source: "BinanceMarketSource", operations: _SourceOperations) -> tuple[dict[str, Any], LockType, Callable[[], bool]] | None:
    if not _nq_controller_original() or not _nq_repository_original():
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
    if (raw["_owner"] is not source or type(registry) is not frozenset
            or not any(item is operations for item in registry)
            or type(repository) is not MemoryRiskRepository):
        return None
    store = _NQ_REPOSITORY_DICT.__get__(repository, MemoryRiskRepository)
    if (type(store) is not dict or any(type(key) is not str for key in store)
            or type(store.get("_publication")) is not LockType
            or store.get("_market_controller") is not controller):
        return None
    publication = store["_publication"]
    get_storage, get_repository = _NQ_CONTROLLER_DICT.__get__, _NQ_REPOSITORY_DICT.__get__

    def current() -> bool:
        return bool(
            _nq_controller_original() and _nq_repository_original()
            and get_storage(controller, OwnedMarketController) is raw
            and len(raw) == _NQ_ROOT_FIELD_COUNT and all(type(key) is str for key in raw)
            and all(key in raw for key in ("_repository", "_owner", "_operations"))
            and raw["_owner"] is source and raw["_repository"] is repository
            and raw["_operations"] is registry
            and get_repository(repository, MemoryRiskRepository) is store
            and all(type(key) is str for key in store)
            and store.get("_publication") is publication
            and store.get("_market_controller") is controller
        )

    return store, publication, current


def _nq_repository_original() -> bool:
    return len(_NQ_REPOSITORY_CLASS) == len(_NQ_REPOSITORY_NAMESPACE) and all(
        _NQ_REPOSITORY_CLASS.get(name) is value for name, value in _NQ_REPOSITORY_NAMESPACE
    )


''' + text[end:]
text = once(text, 'if root_context is None or not root_context[1]():', 'if root_context is None or not root_context[2]():')
text = once(text, '    object,\n]\n_NQ_ROOT_FIELD_COUNT', '    dict[str, Any],\n    LockType,\n]\n_NQ_ROOT_FIELD_COUNT')
text = once(text, '_nq_claimed_predicate(current, invocation, slot, completed, updates, context[1])',
            '_nq_claimed_predicate(current, invocation, slot, completed, updates, context[2])')
text = once(text, '        context[0],\n    )', '        context[0],\n        context[1],\n    )')
text = once(text, '_NQ_LEASE = _nq_checked_lease\n', '')
text += '\n\n_NQ_LEASE = _nq_checked_lease\n'
path.write_bytes(text.encode())

path = SOURCE / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
text = once(text, 'from collections.abc import Mapping', 'from collections.abc import Callable, Mapping')
text = once(text, 'from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment',
            'from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment')
text = once(text, 'if TYPE_CHECKING:\n', 'if TYPE_CHECKING:\n    from trader.admin.ctl.market_source import _NativeOperationLease\n')
text = once(text, '        market = expected_root.market\n', '        family, key = invocation.family, invocation.key\n        market = expected_root.market\n')
text = once(text, 'blocked = _index_blocked(fences, invocation.family, invocation.key)', 'blocked = _index_blocked(fences, family, key)')
# Only native-aware publish occurrences below this point are replaced.
start = text.index('    def _publish(')
before, body = text[:start], text[start:]
body = body.replace('                    invocation.family,\n                    invocation.key,', '                    family,\n                    key,')
body = body.replace('if blocked or invocation.family is _SourceFamily.QUALITY:', 'if blocked or family is _SourceFamily.QUALITY:')
body = once(body, '        repository = cast("MemoryRiskRepository", native_lease[6]) if native_lease is not None else self._repository\n        if invocation.family is _SourceFamily.RISK_LISTING:',
            '        repository = self._repository if native_update is None else None\n        native_store = None if native_lease is None else native_lease[6]\n        publication_lock = native_lease[7] if native_lease is not None else self._repository._publication\n        if family is _SourceFamily.RISK_LISTING:')
body = once(body, '        with repository._publication:  # noqa: SLF001\n', '        with publication_lock:  # noqa: SLF001 - held original native lock or unchanged legacy repository lock\n')
body = once(body, '                and repository._root is expected_root  # noqa: SLF001',
            '                and (native_store.get("_root") is expected_root if native_store is not None else repository is not None and repository._root is expected_root)  # noqa: SLF001 - exact full-root CAS')
body = once(body, '                repository._root = candidate  # noqa: SLF001\n',
            '                if native_store is not None:\n                    native_store["_root"] = candidate\n                else:\n                    assert repository is not None\n                    repository._root = candidate  # noqa: SLF001\n')
body = once(body, '                             completed: _ProducerCompletion, updates: object):',
            '                             completed: _ProducerCompletion, updates: object) -> "_NativeOperationLease | None":')
body = once(body, '                        native: bool, lease) -> bool:',
            '                        native: bool, lease: "_NativeOperationLease | None") -> bool:')
body = once(body, 'def _discard_attempt(operations: _SourceOperations, completed: _ProducerCompletion, lease) -> None:',
            'def _discard_attempt(operations: _SourceOperations, completed: _ProducerCompletion, lease: "_NativeOperationLease | None") -> None:')
text = before + body
path.write_bytes(text.encode())

path = SOURCE / 'tests/unit/ctl/test_native_quality_producer.py'
text = path.read_text(encoding='utf-8')
text = once(text, '        patch.setattr(operations, "_" + stage, fail)',
            '        patch.setattr(bridge, "_NQ_DISCARD" if stage == "discard" else "_NQ_END", fail)')
text = once(text, '        operations._end(seen[0][0])', '        seen[0][0][bridge._NQ_L_END]()')
text = once(text, '    operations = world.hub._publisher._source_operations\n    previous = _native(world).last_winner',
            '    previous = _native(world).last_winner')
path.write_bytes(text.encode())

pins = {}
for path in sorted(SOURCE.rglob('*.py')):
    ast.parse(path.read_bytes())
    pins[path.relative_to(SOURCE).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
(HERE / 'draft12-assembly.json').write_text(json.dumps({'scope':'draft-only-no-runtime','pins':pins}, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'files':len(pins), 'syntax':'PASS'}))
