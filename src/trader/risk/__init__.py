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
        if _OperatingFunction is not function_type or type(function) is not _OperatingFunction:
            raise RuntimeError("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
        return (
            function,
            function.__code__,
            function.__globals__,
            function.__closure__,
            tuple(cell.cell_contents for cell in function.__closure__ or ()),
            function.__defaults__,
            function.__kwdefaults__,
            tuple((function.__kwdefaults__ or {}).items()),
        )

    def check() -> None:
        if (
            _operating_sys is not system
            or type(module) is not _OperatingModule
            or system.modules.get("trader.risk") is not module
            or vars(module) is not namespace
            or namespace.get("_NativeOperatingExecutionOrigin") is not kind
            or kind.__mro__ != mro
            or len(vars(kind)) != len(image)
            or any(vars(kind).get(name) is not value for name, value in image)
            or namespace.get("_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA")
            is not completed.get("metadata")
        ):
            raise RuntimeError("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")

    def declare() -> _NativeOperatingExecutionOrigin:
        check()
        child = system.modules.get("trader.risk.native_paper")
        caller = frame(1)
        if (
            type(child) is not _OperatingModule
            or issued
            or caller.f_globals is not vars(child)
            or caller.f_code.co_name != "<module>"
            or caller.f_code.co_filename != vars(child).get("__file__")
        ):
            raise RuntimeError("PAPER_OPERATING_EXECUTION_DEFINING_EOF_REQUIRED")
        home = vars(child)
        functions = tuple(
            home.get(name)
            for name in ("_system_execution_originals", "_require_native_paper_system_execution")
        )
        witness = tuple.__new__(
            kind,
            (
                child,
                home,
                home.get("_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"),
                tuple(role(function) for function in functions),
            ),
        )
        issued.append(witness)
        return witness

    def require() -> _NativeOperatingExecutionOrigin:
        check()
        if len(issued) != 1 or type(issued[0]) is not kind:
            raise RuntimeError("PAPER_OPERATING_EXECUTION_ISSUED_ORIGIN_REQUIRED")
        witness = issued[0]
        child = system.modules.get("trader.risk.native_paper")
        if (
            type(child) is not _OperatingModule
            or child is not witness[0]
            or vars(child) is not witness[1]
            or vars(child).get("_NATIVE_OPERATING_EXECUTION_ORIGIN") is not witness
        ):
            raise RuntimeError("PAPER_OPERATING_EXECUTION_ISSUED_ORIGIN_REQUIRED")
        if type(witness) is not _NativeOperatingExecutionOrigin:
            raise RuntimeError("PAPER_OPERATING_EXECUTION_ISSUED_ORIGIN_REQUIRED")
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
