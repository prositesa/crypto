"""RiskEngine and Portfolio: the current RiskLimitSet applied to every Trade Intent.

Owner document: RISK_PORTFOLIO.md.
Filled in: Phase 4 (AR-P-04).
Step 1b adds nothing here unless the phase above names Phase 1.
"""

# One fixed defining origin for the operating STATE bridge. No instance grant.
import sys as _operating_sys
from types import BuiltinFunctionType as _OperatingBuiltin
from types import FunctionType as _OperatingFunction
from types import ModuleType as _OperatingModule
from typing import Any as _OperatingAny


class _NativeOperatingExecutionOrigin(tuple[_OperatingAny, ...]):
    __slots__ = ()


def _complete_native_operating_execution_origin() -> tuple[_OperatingAny, ...]:
    native_type, native_tuple, native_vars = type, tuple, vars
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
        if _OperatingFunction is not function_type or native_type(function) is not _OperatingFunction:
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
        ):
            raise original_error("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")

    def declare() -> _NativeOperatingExecutionOrigin:
        check()
        caller = frame(1)
        store = system.modules.get("trader.store.runtime")
        if native_type(store) is module_type and caller.f_globals is native_vars(store):
            home = native_vars(store)
            if (
                "store" in completed
                or caller.f_code.co_name != "<module>"
                or caller.f_code.co_filename != home.get("__file__")
            ):
                raise original_error("PAPER_INPUTS_STORE_DEFINING_EOF_REQUIRED")
            declaration = home.get("_PAPER_SERVICE_OPEN_ORIGINALS")
            if (
                native_type(declaration) is not home.get("_PaperServiceProviderDeclaration")
                or native_tuple.__len__(declaration) != ("tag", "namespace", "export", "image", "roles", "operations", "checker").__len__()
                or native_tuple.__getitem__(declaration, 0) != "STORE"
            ):
                raise original_error("PAPER_INPUTS_STORE_DEFINING_COMPLETION_REQUIRED")
            canonical = native_tuple.__getitem__(declaration, 6)[0]
            constructor = native_vars(home["ExecutionStoreRuntime"])["open_paper_repository"]
            collector = (
                row[1][0] for row in native_tuple.__getitem__(declaration, 5)
                if row[0] == "collector"
            ).__next__()
            witness = native_tuple.__new__(
                kind, (store, home, declaration, native_tuple(role(fn) for fn in (canonical, constructor, collector)))
            )
            completed["store"] = witness
            return witness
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
        witness = native_tuple.__new__(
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
        child = system.modules.get("trader.risk.native_paper")
        if (
            native_type(child) is not module_type
            or child is not witness[0]
            or native_vars(child) is not witness[1]
            or native_vars(child).get("_NATIVE_OPERATING_EXECUTION_ORIGIN") is not witness
        ):
            raise original_error("PAPER_OPERATING_EXECUTION_ISSUED_ORIGIN_REQUIRED")
        if native_type(witness) is not _NativeOperatingExecutionOrigin:
            raise original_error("PAPER_OPERATING_EXECUTION_ISSUED_ORIGIN_REQUIRED")
        return witness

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
