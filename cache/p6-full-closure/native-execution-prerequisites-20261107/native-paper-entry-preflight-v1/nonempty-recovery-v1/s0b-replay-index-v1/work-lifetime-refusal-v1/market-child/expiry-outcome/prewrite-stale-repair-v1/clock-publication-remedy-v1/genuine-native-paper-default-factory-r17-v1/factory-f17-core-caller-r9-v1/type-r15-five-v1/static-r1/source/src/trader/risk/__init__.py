"""RiskEngine and Portfolio: the current RiskLimitSet applied to every Trade Intent.

Owner document: RISK_PORTFOLIO.md.
Filled in: Phase 4 (AR-P-04).
Step 1b adds nothing here unless the phase above names Phase 1.
"""

# One fixed defining origin for the operating STATE bridge. No instance grant.
import sys as _operating_sys
from collections.abc import Callable
from types import BuiltinFunctionType as _OperatingBuiltin
from types import FunctionType as _OperatingFunction
from types import ModuleType as _OperatingModule
from typing import Any as _OperatingAny


class _NativeOperatingExecutionOrigin(tuple[_OperatingAny, ...]):
    __slots__ = ()


def _store_defining_publication(
    store: _OperatingModule,
    caller: tuple[str, str, object],
    kind: type[_NativeOperatingExecutionOrigin],
    role: Callable[[object], tuple[object, ...]],
    native: tuple[
        Callable[[object], type[object]],
        type[tuple[object, ...]],
        Callable[
            [type[_NativeOperatingExecutionOrigin], tuple[object, ...]],
            _NativeOperatingExecutionOrigin,
        ],
        type[RuntimeError],
    ],
) -> _NativeOperatingExecutionOrigin:
    caller_name, caller_file, previous = caller
    native_type, native_tuple, native_new, original_error = native
    home = store.__dict__
    if previous is not None or caller_name != "<module>" or caller_file != home.get("__file__"):
        raise original_error("PAPER_INPUTS_STORE_DEFINING_EOF_REQUIRED")
    nominated = home.get("_PAPER_SERVICE_OPEN_ORIGINALS")
    if native_type(nominated) is not home.get("_PaperServiceProviderDeclaration"):
        raise original_error("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
    declaration: tuple[object, ...] = home["_PAPER_SERVICE_OPEN_ORIGINALS"]
    if (
        declaration is not nominated
        or native_tuple.__len__(declaration)
        != ("tag", "namespace", "export", "image", "roles", "operations", "checker").__len__()
        or native_tuple.__getitem__(declaration, 0) != "STORE"
    ):
        raise original_error("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
    canonical = home["_PAPER_SERVICE_PROVIDER_CANONICAL"]
    constructor = home["ExecutionStoreRuntime"].__dict__["open_paper_repository"]
    operations = home["_PAPER_SERVICE_OPEN_ORIGINALS"][5]
    collector = (row[1][0] for row in operations if row[0] == "collector").__next__()
    witness: _NativeOperatingExecutionOrigin = native_new(
        kind,
        (
            store,
            home,
            declaration,
            native_tuple(role(fn) for fn in (canonical, constructor, collector)),
        ),
    )
    return witness


def _complete_native_operating_execution_origin() -> tuple[_OperatingAny, ...]:
    native_type, native_vars = type, vars
    native_tuple: type[tuple[object, ...]] = tuple
    native_new: Callable[
        [type[_NativeOperatingExecutionOrigin], tuple[object, ...]], _NativeOperatingExecutionOrigin
    ] = tuple.__new__
    store_builder = _store_defining_publication
    native_len, native_any, original_error = len, any, RuntimeError
    module_type = _OperatingModule
    namespace = globals()
    system, function_type = _operating_sys, _OperatingFunction
    module = system.modules[__name__]
    kind = _NativeOperatingExecutionOrigin
    mro, image = kind.__mro__, tuple(vars(kind).items())
    frame = system._getframe  # noqa: SLF001 -- Actual defining EOF only; no retained frame.
    if (
        type(frame) is not _OperatingBuiltin
        or frame.__self__ is not system
        or frame.__name__ != "_getframe"
    ):
        raise RuntimeError("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
    issued: list[_NativeOperatingExecutionOrigin] = []
    completed: dict[str, tuple[_OperatingAny, ...]] = {}

    def role(function: object) -> tuple[_OperatingAny, ...]:
        if (
            _OperatingFunction is not function_type
            or (native_type(function) is not _OperatingFunction or function.__class__ is not _OperatingFunction)
        ):
            raise original_error("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
        return (
            function,
            function.__code__,
            function.__globals__,
            function.__closure__,
            native_tuple(cell.cell_contents for cell in function.__closure__ or ()),
            function.__defaults__,
            function.__kwdefaults__,
            native_tuple((function.__kwdefaults__ or {}).items()),
        )

    store_builder_role = role(store_builder)

    def check() -> None:
        if (
            _operating_sys is not system
            or native_type(module) is not module_type
            or system.modules.get("trader.risk") is not module
            or native_vars(module) is not namespace
            or namespace.get("_NativeOperatingExecutionOrigin") is not kind
            or kind.__mro__ != mro
            or native_len(native_vars(kind)) != native_len(image)
            or native_any(native_vars(kind).get(name) is not value for name, value in image)
            or namespace.get("_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA")
            is not completed.get("metadata")
            or store_builder is not store_builder_role[0]
            or store_builder.__code__ is not store_builder_role[1]
            or store_builder.__globals__ is not store_builder_role[2]
            or store_builder.__closure__ is not store_builder_role[3]
            or store_builder.__defaults__ is not store_builder_role[5]
            or store_builder.__kwdefaults__ is not store_builder_role[6]
        ):
            raise original_error("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")

    def declare() -> _NativeOperatingExecutionOrigin:
        check()
        caller = frame(1)
        store = system.modules.get("trader.store.runtime")
        if (
            store is not None
            and native_type(store) is module_type
            and caller.f_globals is native_vars(store)
        ):
            store_witness = store_builder(
                store,
                (caller.f_code.co_name, caller.f_code.co_filename, completed.get("store")),
                kind,
                role,
                (native_type, native_tuple, native_new, original_error),
            )
            completed["store"] = store_witness
            return store_witness
        child = system.modules.get("trader.risk.native_paper")
        if (
            native_type(child) is not module_type
            or issued
            or caller.f_globals is not native_vars(child)
            or caller.f_code.co_name != "<module>"
            or caller.f_code.co_filename != native_vars(child).get("__file__")
        ):
            raise original_error("PAPER_OPERATING_EXECUTION_DEFINING_EOF_REQUIRED")
        home = native_vars(child)
        functions = native_tuple(
            home.get(name)
            for name in ("_system_execution_originals", "_require_native_paper_system_execution")
        )
        witness: _NativeOperatingExecutionOrigin = native_new(
            kind,
            (
                child,
                home,
                home.get("_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"),
                native_tuple(role(function) for function in functions),
            ),
        )
        issued.append(witness)
        return witness

    def require() -> _NativeOperatingExecutionOrigin:
        check()
        if native_len(issued) != 1 or native_type(issued[0]) is not kind:
            raise original_error("PAPER_OPERATING_EXECUTION_ISSUED_ORIGIN_REQUIRED")
        witness = issued[0]
        retained_witness: _NativeOperatingExecutionOrigin = witness
        child = system.modules.get("trader.risk.native_paper")
        if (
            native_type(child) is not module_type
            or child is not witness[0]
            or native_vars(child) is not witness[1]
            or native_vars(child).get("_NATIVE_OPERATING_EXECUTION_ORIGIN") is not witness
            or native_type(witness) is not _NativeOperatingExecutionOrigin
        ):
            raise original_error("PAPER_OPERATING_EXECUTION_ISSUED_ORIGIN_REQUIRED")
        return retained_witness

    operations = tuple(
        (name, role(function))
        for name, function in (
            ("_declare_native_operating_execution_origin", declare),
            ("_require_native_operating_execution_origin", require),
        )
    )
    metadata = (module, namespace, kind, mro, image, operations, (role(check), role(role)))
    completed["metadata"] = metadata
    return metadata, declare, require


(
    _NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA,
    _declare_native_operating_execution_origin,
    _require_native_operating_execution_origin,
) = _complete_native_operating_execution_origin()
del _complete_native_operating_execution_origin
