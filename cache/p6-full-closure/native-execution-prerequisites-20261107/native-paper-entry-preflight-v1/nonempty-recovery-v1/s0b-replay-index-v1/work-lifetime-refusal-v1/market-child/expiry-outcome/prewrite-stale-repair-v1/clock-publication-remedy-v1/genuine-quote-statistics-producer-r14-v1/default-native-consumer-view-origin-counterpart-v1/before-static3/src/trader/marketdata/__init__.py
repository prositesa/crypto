"""MarketData: streams, candles, order-book integrity, market.db writer.

Owner document: MARKET_INTELLIGENCE.md.
Filled in: Phase 3 (AR-P-03).
Step 1b adds nothing here unless the phase above names Phase 1.

The hub of public market data (read side only). It imports ``trader_domain`` and nothing else of the
project (contract AR-D-08-MD): the Binance codecs, the REST client and the WebSocket transport are
handed in by the composition root behind the Protocols of ``trader_domain.market_ports`` and
``trader_domain.stream_seam``. Task T10 added the passive, synchronous core: ``settings``
(``MarketSettings``, no defaults), ``state`` (the state store and the market view), ``universe``
(listing changes, the watch set, reference symbols), ``feeds`` (bounded queues with loss policies),
``health`` (the counters and the picture of the whole hub) and ``loopmon`` (the event lag and the
event loop lag monitors). Task T11 added the connection supervisor: ``subscriptions`` (the plan of
each connection and the ledger of its control messages), ``link`` (the pure policy: states, backoff,
host budget, watchdog decisions, resume guard), ``ingest`` (frame to decoder to store),
``rotation`` (make-before-break) and ``supervisor`` (the asyncio shell with an idempotent ``start``
and ``stop``). Task T12 added the local order books: ``book_sync`` (the synchronous
``BookSynchroniser``: builds, keeps and withdraws the books of the watch set, per connection
generation), ``resync`` (the hourly allowance, the backoff and the common cause rule), ``topcheck``
(the late-binding cross-check of a book top with the ``bookTicker`` stream) and ``snapshots`` (the
asyncio shell: the paced snapshot scheduler and the make-before-break hook of the books). Task T13
assembled the hub: ``session`` (``MarketHub``, the public API Phase 4 and the commands use, and
``MarketSession``, which owns one task group with an idempotent start and stop), ``publisher`` (the
verdict pass, once per second), ``reconcile`` (the REST proofs of the streams and what a late stream
costs), ``clock_sync`` (the offset to the exchange clock), ``refresh`` (the listing, the trading
schedule and the mark price fallback), ``restmeter`` (the round trip of the small REST reads) and
``events`` (bounded, filtered subscriptions to what the hub sees). Task T14 added the candle
keeping: ``candle_series`` (packed series of closed bars and the memory of their holes),
``candle_store`` (the ``CandleStore``: stream klines, aggregation upward, continuity, back-fill,
the comparison with REST, the candle facts of the verdict publisher), ``history`` (the
``HistoryBootstrap``: the pages of a history plan inside the weight budget) and
``candle_keeper`` (the asyncio shell that runs the small reads and the bootstrap of the watch
set).
"""

# Fixed defining origins for the two native PAPER read completions.  This is
# own-package executable provenance, never a Hub instance or financial grant.
import sys as _read_sys
from collections.abc import Callable as _ReadCallable
from types import FunctionType as _ReadFunction
from types import ModuleType as _ReadModule
from typing import Any as _ReadAny
from typing import cast as _read_cast


class _NativePaperReadOrigin(tuple[_ReadAny, ...]):
    __slots__ = ()


def _paper_read_function_role(function: object) -> tuple[object, ...]:
    if type(function) is not _ReadFunction:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    return (
        function,
        function.__code__,
        function.__globals__,
        function.__closure__,
        tuple(c.cell_contents for c in function.__closure__ or ()),
        function.__defaults__,
        function.__kwdefaults__,
        tuple((function.__kwdefaults__ or {}).items()),
    )


def _paper_read_check_role(role: tuple[object, ...]) -> _ReadFunction:
    absent = object()
    function, code, home, cells, values, defaults, kwdefaults, kwitems = role
    if (
        type(function) is not _ReadFunction
        or function.__code__ is not code
        or function.__globals__ is not home
        or function.__closure__ is not cells
        or type(values) is not tuple
        or len(function.__closure__ or ()) != len(values)
        or any(
            c.cell_contents is not v
            for c, v in zip(function.__closure__ or (), values, strict=True)
        )
        or function.__defaults__ is not defaults
        or function.__kwdefaults__ is not kwdefaults
        or type(kwitems) is not tuple
        or any(type(name) is not str for name in (function.__kwdefaults__ or {}))
        or len(function.__kwdefaults__ or {}) != len(kwitems)
        or any((function.__kwdefaults__ or {}).get(n, absent) is not v for n, v in kwitems)
    ):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    return function


def _paper_read_parent_current(context: tuple[_ReadAny, ...]) -> None:
    namespace, module, kind, kind_image, completed, _issued, view_origin = context
    mro, image, access, absent = kind_image
    view_definition, view_role, view_operands = view_origin
    for scope, builtin, name, present, value in view_operands:
        if (name in scope) is not present or (
            scope.get(name) is not value if present else builtin.get(name) is not value
        ):
            raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    _paper_read_check_role(view_role)(view_definition)
    operations = completed["operations"]
    helpers = completed["definitions"]
    if type(operations) is not tuple or type(helpers) is not tuple:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    if (
        type(module) is not _ReadModule
        or _read_sys.modules.get("trader.marketdata") is not module
        or vars(module) is not namespace
        or namespace.get("_NativePaperReadOrigin") is not kind
        or len(_read_cast("type", kind).__mro__) != len(mro)
        or any(a is not b for a, b in zip(_read_cast("type", kind).__mro__, mro, strict=True))
        or len(vars(kind)) != len(image)
        or any(vars(kind).get(n, absent) is not v for n, v in image)
        or any(vars(base).get(n, absent) is not v for base, n, v in access)
        or namespace.get("_NATIVE_PAPER_READ_ORIGIN_OPERATIONS") is not operations
        or namespace.get("_NATIVE_PAPER_READ_ORIGIN_DEFINITIONS") is not helpers
    ):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    for name, role in _read_cast("tuple[tuple[str, tuple[object, ...]], ...]", operations):
        if namespace.get(name) is not _paper_read_check_role(role):
            raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    for name, role in _read_cast("tuple[tuple[str, tuple[object, ...]], ...]", helpers):
        if namespace.get(name) is not _paper_read_check_role(role):
            raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")


def _paper_read_declare(tag: str, context: tuple[_ReadAny, ...]) -> _NativePaperReadOrigin:
    _namespace, _module, kind, _kind_image, _completed, issued, _view_origin = context
    absent = context[3][3]
    _paper_read_parent_current(context)
    if tag in issued:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    # Exactly two already-loading own-package modules; no resolver/import.
    child_name, completion_name, holder_name, require_name = (
        (
            "trader.marketdata.universe",
            "_NATIVE_PAPER_UNIVERSE_READ_COMPLETION",
            "_NativePaperUniverseReads",
            "_require_native_paper_universe_reads",
        )
        if tag == "UNIVERSE"
        else (
            "trader.marketdata.session",
            "_NATIVE_PAPER_HUB_READ_COMPLETION",
            "NativePaperHubReads",
            "_require_native_paper_hub_reads",
        )
    )
    child = _read_sys.modules.get(child_name)
    if type(child) is not _ReadModule:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    home = vars(child)
    completion, holder = home.get(completion_name), home.get(holder_name)
    original_require = home.get(require_name)
    if (
        type(holder) is not type
        or completion is None
        or type(original_require) is not _ReadFunction
    ):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    completion_kind = type(completion)
    surfaces = tuple(
        (
            owner,
            owner.__mro__,
            tuple(vars(owner).items()),
            tuple(
                (base, n, vars(base).get(n, absent))
                for base in owner.__mro__
                for n in ("__getattribute__", "__getattr__", "__hash__", "__eq__")
            ),
        )
        for owner in dict.fromkeys((holder, completion_kind))
    )
    methods = tuple(
        _paper_read_function_role(fn)
        for owner, _mro, image, _access in surfaces
        for _name, value in image
        for fn in ((value.fget,) if type(value) is property else (value,))
        if type(fn) is _ReadFunction
    )
    record = tuple.__new__(
        kind,
        (
            tag,
            child,
            home,
            completion_name,
            holder_name,
            require_name,
            completion,
            holder,
            _paper_read_function_role(original_require),
            surfaces,
            methods,
        ),
    )
    issued[tag] = record
    return _read_cast("_NativePaperReadOrigin", record)


def _paper_read_require(tag: str, context: tuple[_ReadAny, ...]) -> _NativePaperReadOrigin:
    _namespace, _module, kind, _kind_image, _completed, issued, _view_origin = context
    absent = context[3][3]
    _paper_read_parent_current(context)
    record = issued.get(tag)
    if record is None or type(record) is not kind:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    (
        _tag,
        child,
        home,
        completion_name,
        holder_name,
        require_name,
        completion,
        holder,
        role,
        surfaces,
        methods,
    ) = record
    # All values originate solely from this completed declaration, not callers.
    child_name = "trader.marketdata.universe" if tag == "UNIVERSE" else "trader.marketdata.session"
    if type(child) is not _ReadModule or _read_sys.modules.get(child_name) is not child:
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    if vars(child) is not home or not isinstance(home, dict):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    if (
        home.get(completion_name) is not completion
        or home.get(holder_name) is not holder
        or home.get(require_name) is not _paper_read_check_role(role)
    ):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    for owner, mro, image, access in surfaces:
        if (
            len(owner.__mro__) != len(mro)
            or any(a is not b for a, b in zip(owner.__mro__, mro, strict=True))
            or len(vars(owner)) != len(image)
            or any(vars(owner).get(n, absent) is not v for n, v in image)
            or any(vars(base).get(n, absent) is not v for base, n, v in access)
        ):
            raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    for method in methods:
        _paper_read_check_role(method)
    return _read_cast("_NativePaperReadOrigin", record)


def _paper_view_class(kind: type, selected: set[str]) -> tuple[_ReadAny, ...]:
    mro = type.__getattribute__(kind, "__mro__")
    meta_mro = type.__getattribute__(type(kind), "__mro__")
    images = tuple(
        (base, tuple(type.__getattribute__(base, "__dict__").items())) for base in (*mro, *meta_mro)
    )
    methods = []
    for _base, image in images:
        for name, item in image:
            if name not in selected | {"__getattribute__", "__getattr__"}:
                continue
            candidate = item.fget if type(item) is property else item
            if type(candidate) in (staticmethod, classmethod):
                candidate = candidate.__func__
            if type(candidate) is _ReadFunction:
                methods.append(candidate)
    return (kind, type(kind), mro, meta_mro), images, methods


def _paper_view_operation(operation: _ReadFunction) -> tuple[_ReadAny, ...]:
    role = _paper_read_function_role(operation)
    functions = [
        cell.cell_contents
        for cell in operation.__closure__ or ()
        if type(cell.cell_contents) is _ReadFunction
    ]
    operands, classes = [], []
    if not (operation.__module__ or "").startswith(("trader.marketdata.", "trader_domain.")):
        return role, operands, functions, classes, ()
    scope = operation.__globals__
    builtin = object.__getattribute__(operation, "__builtins__")
    for name in operation.__code__.co_names:
        present = name in scope
        value = scope.get(name) if present else builtin.get(name)
        operands.append((scope, builtin, name, present, value))
        if type(value) is _ReadFunction:
            functions.append(value)
        elif isinstance(value, type) and type.__getattribute__(value, "__module__").startswith(
            "trader_domain."
        ):
            names = {
                key
                for key, item in type.__getattribute__(value, "__dict__").items()
                if type(item) is property
            }
            if type.__getattribute__(value, "__module__") == "trader_domain.market_quality":
                names.update(("__init__", "__post_init__"))
            classes.append((value, names))
    return role, operands, functions, classes, (scope, builtin)


def _close_paper_view_definition(
    builders: tuple[_ReadAny, _ReadAny] = (_paper_view_class, _paper_view_operation),
) -> _ReadCallable[[], tuple[_ReadAny, ...]]:
    capture_class, capture_operation = builders

    def _paper_view_definition() -> tuple[_ReadAny, ...]:
        """The fixed producer graph only, never a caller-supplied collection."""
        from trader.marketdata import state as state_module  # noqa: PLC0415 -- Own-package defining completion.

        home = vars(state_module)
        roots = [
            (home["MarketViewImpl"], {"__init__", "symbol", "verdict"}),
            (home["MarketStateStore"], {"snapshot", "record", "stored_verdict"}),
            (home["_PublishedQuality"], set()),
            (
                home["ContractRecord"],
                {"is_trading", "status", "family", "session_group", "underlying"},
            ),
        ]
        pending = [home["aggregate_symbol"], home["excluded_verdict"]]
        classes, functions, operands, layouts, namespaces = [], [], [], [], []
        seen_classes, seen_functions, seen_layouts, seen_namespaces = set(), set(), set(), set()
        while roots or pending:
            if roots:
                kind, selected = roots.pop()
                if id(kind) in seen_classes:
                    continue
                seen_classes.add(id(kind))
                row, images, methods = capture_class(kind, selected)
                classes.append(row)
                pending.extend(methods)
                for base, image in images:
                    if id(base) not in seen_layouts:
                        seen_layouts.add(id(base))
                        layouts.append((base, image))
                continue
            operation = pending.pop()
            if type(operation) is not _ReadFunction or id(operation) in seen_functions:
                continue
            seen_functions.add(id(operation))
            role, calls, methods, kinds, scopes = capture_operation(operation)
            functions.append(role)
            operands.extend(calls)
            pending.extend(methods)
            roots.extend(kinds)
            for namespace in scopes:
                if id(namespace) not in seen_namespaces:
                    seen_namespaces.add(id(namespace))
                    namespaces.append(namespace)
        bindings = tuple(
            (name, home[name])
            for name in ("MarketViewImpl", "MarketStateStore", "_PublishedQuality")
        )
        return (
            state_module,
            home,
            bindings,
            tuple(classes),
            tuple(layouts),
            tuple(functions),
            tuple(operands),
            tuple(namespaces),
        )

    return _paper_view_definition


_paper_view_definition = _close_paper_view_definition()
del _close_paper_view_definition, _paper_view_class, _paper_view_operation


def _paper_view_current(definition: tuple[_ReadAny, ...]) -> None:
    module, home, bindings, classes, layouts, functions, operands, namespaces = definition
    if (
        type(module) is not _ReadModule
        or _read_sys.modules.get("trader.marketdata.state") is not module
        or vars(module) is not home
    ):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    if any(type(name) is not str for name in home):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    # Alias identity precedes every class namespace/metaclass access.
    if any(home.get(name) is not original for name, original in bindings):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    if any(
        type(kind) is not metatype
        or type.__getattribute__(kind, "__mro__") is not mro
        or type.__getattribute__(metatype, "__mro__") is not meta_mro
        for kind, metatype, mro, meta_mro in classes
    ):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    if any(
        any(type.__getattribute__(base, "__dict__").get(name) is not value for name, value in image)
        or any(
            name not in dict(image)
            and not (
                name == "__slotnames__"
                and type(value) is list
                and all(type(item) is str for item in value)
                and tuple(value)
                == tuple(
                    item
                    for parent in type.__getattribute__(base, "__mro__")
                    for item in type.__getattribute__(parent, "__dict__").get("__slots__", ())
                    if item not in {"__dict__", "__weakref__"}
                )
            )
            for name, value in type.__getattribute__(base, "__dict__").items()
        )
        for base, image in layouts
    ):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    for role in functions:
        _paper_read_check_role(role)
    if any(any(type(key) is not str for key in namespace) for namespace in namespaces):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")
    if any(
        (name in scope) is not present
        or (scope.get(name) is not value if present else builtin.get(name) is not value)
        for scope, builtin, name, present, value in operands
    ):
        raise RuntimeError("PAPER_READ_DEFINING_ORIGIN_REQUIRED")


def _close_paper_read_constructor(
    builders: tuple[_ReadAny, _ReadAny] = (_paper_view_definition, _paper_view_current),
) -> _ReadCallable[[], tuple[_ReadAny, ...]]:
    view_builder, view_guard = builders

    def _complete_native_paper_read_origins() -> tuple[
        tuple[tuple[str, tuple[object, ...]], ...],
        tuple[tuple[str, tuple[object, ...]], ...],
        _ReadAny,
        _ReadAny,
        _ReadAny,
        _ReadAny,
    ]:
        namespace = globals()
        module = _read_sys.modules[__name__]
        kind = _NativePaperReadOrigin
        absent = object()
        kind_image = (
            kind.__mro__,
            tuple(vars(kind).items()),
            tuple(
                (base, name, vars(base).get(name, absent))
                for base in kind.__mro__
                for name in ("__getattribute__", "__getattr__", "__hash__", "__eq__")
            ),
            absent,
        )
        issued: dict[str, _NativePaperReadOrigin] = {}
        roles: tuple[tuple[str, tuple[object, ...]], ...] = ()
        definitions: tuple[tuple[str, tuple[object, ...]], ...] = ()
        completed: dict[str, tuple[tuple[str, tuple[object, ...]], ...]] = {}
        view_scope = view_guard.__globals__
        view_builtin = object.__getattribute__(view_guard, "__builtins__")
        view_operands = tuple(
            (
                view_scope,
                view_builtin,
                name,
                name in view_scope,
                view_scope.get(name) if name in view_scope else view_builtin.get(name),
            )
            for name in view_guard.__code__.co_names
        )
        view_origin = (
            view_builder(),
            _paper_read_function_role(view_guard),
            view_operands,
        )
        context = (namespace, module, kind, kind_image, completed, issued, view_origin)

        def declare_universe() -> _NativePaperReadOrigin:
            return _paper_read_declare("UNIVERSE", context)

        def declare_hub() -> _NativePaperReadOrigin:
            return _paper_read_declare("HUB", context)

        def require_universe() -> _NativePaperReadOrigin:
            return _paper_read_require("UNIVERSE", context)

        def require_hub() -> _NativePaperReadOrigin:
            return _paper_read_require("HUB", context)

        functions = (
            ("_declare_native_paper_universe_read_origin", declare_universe),
            ("_declare_native_paper_hub_read_origin", declare_hub),
            ("_require_native_paper_universe_read_origin", require_universe),
            ("_require_native_paper_hub_read_origin", require_hub),
        )
        definitions = tuple(
            (name, _paper_read_function_role(fn))
            for name, fn in (
                ("_paper_read_function_role", _paper_read_function_role),
                ("_paper_read_check_role", _paper_read_check_role),
                ("_paper_read_parent_current", _paper_read_parent_current),
                ("_paper_read_declare", _paper_read_declare),
                ("_paper_read_require", _paper_read_require),
            )
        )
        roles = tuple((name, _paper_read_function_role(fn)) for name, fn in functions)
        completed["operations"] = roles
        completed["definitions"] = definitions
        return roles, definitions, declare_universe, declare_hub, require_universe, require_hub

    return _complete_native_paper_read_origins


_complete_native_paper_read_origins = _close_paper_read_constructor()
del _close_paper_read_constructor


(
    _NATIVE_PAPER_READ_ORIGIN_OPERATIONS,
    _NATIVE_PAPER_READ_ORIGIN_DEFINITIONS,
    _declare_native_paper_universe_read_origin,
    _declare_native_paper_hub_read_origin,
    _require_native_paper_universe_read_origin,
    _require_native_paper_hub_read_origin,
) = _complete_native_paper_read_origins()


del _paper_view_definition, _paper_view_current
