"""Layer L0: ids, Decimal money, events, reason codes, schemas, state enums, table metadata, and
the one clock module.

Owner document: GLOSSARY.md (names and enumerations, GL 0.5 data conventions, GL 2.x) and
    ARCHITECTURE.md section 6 and AR-DB-03.
Filled in: Phase 1 (AR-P-01, Step 1b: clock and helpers); extended by every later phase that
    owns a vocabulary item.
Step 1b adds nothing here unless the phase above names Phase 1.
"""

# Fixed defining origins for the single quality-copy DATA completion.  This is
# own-package executable provenance, never a quality graph or financial grant.
import sys as _read_sys
from types import BuiltinFunctionType as _ReadBuiltin
from types import FunctionType as _ReadFunction
from types import ModuleType as _ReadModule
from typing import Any as _ReadAny
from typing import cast as _read_cast

_quality_getframe = vars(_read_sys)["_getframe"]


class _QualityCopyOrigin(tuple[_ReadAny, ...]):
    __slots__ = ()


def _quality_copy_function_role(function: object) -> tuple[object, ...]:
    if type(function) is not _ReadFunction:
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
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


def _quality_copy_check_role(role: tuple[object, ...]) -> _ReadFunction:
    absent = object()
    function, code, home, cells, values, defaults, kwdefaults, kwitems = role
    if (
        type(function) is not _ReadFunction
        or function.__code__ is not code
        or function.__globals__ is not home
        or function.__closure__ is not cells
        or type(values) is not tuple
        or len(function.__closure__ or ()) != len(values)
        # The same exact identity test at C level: equal id() of two live objects is `is`.
        or not all(
            map(
                int.__eq__,
                map(id, map(getattr, function.__closure__ or (), ("cell_contents",) * len(values))),
                map(id, values),
            )
        )
        or function.__defaults__ is not defaults
        or function.__kwdefaults__ is not kwdefaults
        or type(kwitems) is not tuple
        # Each generator runs only when its iterable is not empty, exactly as before.
        or (function.__kwdefaults__ and any(type(n) is not str for n in function.__kwdefaults__))
        or len(function.__kwdefaults__ or {}) != len(kwitems)
        or (
            kwitems
            and any((function.__kwdefaults__ or {}).get(n, absent) is not v for n, v in kwitems)
        )
    ):
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    return function


def _quality_copy_parent_current(context: tuple[_ReadAny, ...]) -> None:
    namespace, module, kind, kind_image, completed, _issued = context
    mro, image, access, absent = kind_image
    operations = completed["operations"]
    helpers = completed["definitions"]
    if type(operations) is not tuple or type(helpers) is not tuple:
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    if (
        type(module) is not _ReadModule
        or _read_sys.modules.get("trader_domain") is not module
        or vars(module) is not namespace
        or namespace.get("_QualityCopyOrigin") is not kind
        or len(_read_cast("type", kind).__mro__) != len(mro)
        or any(a is not b for a, b in zip(_read_cast("type", kind).__mro__, mro, strict=True))
        or len(vars(kind)) != len(image)
        or any(vars(kind).get(n, absent) is not v for n, v in image)
        or any(vars(base).get(n, absent) is not v for base, n, v in access)
        or namespace.get("_QUALITY_COPY_ORIGIN_OPERATIONS") is not operations
        or namespace.get("_QUALITY_COPY_ORIGIN_DEFINITIONS") is not helpers
    ):
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    for name, role in _read_cast("tuple[tuple[str, tuple[object, ...]], ...]", operations):
        if namespace.get(name) is not _quality_copy_check_role(role):
            raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    for name, role in _read_cast("tuple[tuple[str, tuple[object, ...]], ...]", helpers):
        if namespace.get(name) is not _quality_copy_check_role(role):
            raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")


def _quality_copy_declare(tag: str, context: tuple[_ReadAny, ...]) -> _QualityCopyOrigin:
    _namespace, _module, kind, _kind_image, _completed, issued = context
    absent = context[3][3]
    _quality_copy_parent_current(context)
    if tag in issued:
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    if tag != "QUALITY":
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    child_name = "trader_domain.market_source"
    completion_name = "_QUALITY_PASS_UPDATE_COMPLETION"
    holder_name = "_QualityPassOperations"
    require_name = "_require_quality_pass_update"
    child = _read_sys.modules.get(child_name)
    if type(child) is not _ReadModule:
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    home = vars(child)
    if (
        type(_quality_getframe) is not _ReadBuiltin
        or _quality_getframe.__module__ != "sys"
        or _quality_getframe.__name__ != "_getframe"
        or _quality_getframe.__self__ is not _read_sys
        or vars(_read_sys).get("_getframe") is not _quality_getframe
    ):
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    caller = _read_cast("_ReadAny", _quality_getframe)(2)
    try:
        if (
            caller.f_globals is not home
            or caller.f_locals is not home
            or caller.f_code.co_name != "<module>"
        ):
            raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    finally:
        del caller
    completion, holder = home.get(completion_name), home.get(holder_name)
    original_require = home.get(require_name)
    if (
        type(holder) is not type
        or completion is None
        or type(original_require) is not _ReadFunction
    ):
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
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
        _quality_copy_function_role(fn)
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
            _quality_copy_function_role(original_require),
            surfaces,
            methods,
        ),
    )
    issued[tag] = record
    return _read_cast("_QualityCopyOrigin", record)


def _quality_copy_require(tag: str, context: tuple[_ReadAny, ...]) -> _QualityCopyOrigin:
    _namespace, _module, kind, _kind_image, _completed, issued = context
    absent = context[3][3]
    _quality_copy_parent_current(context)
    record = issued.get(tag)
    if record is None or type(record) is not kind:
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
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
    child_name = "trader_domain.market_source"
    if type(child) is not _ReadModule or _read_sys.modules.get(child_name) is not child:
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    if vars(child) is not home or not isinstance(home, dict):
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    if (
        home.get(completion_name) is not completion
        or home.get(holder_name) is not holder
        or home.get(require_name) is not _quality_copy_check_role(role)
    ):
        raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    for owner, mro, image, access in surfaces:
        if (
            len(owner.__mro__) != len(mro)
            or any(a is not b for a, b in zip(owner.__mro__, mro, strict=True))
            or len(vars(owner)) != len(image)
            or any(vars(owner).get(n, absent) is not v for n, v in image)
            or any(vars(base).get(n, absent) is not v for base, n, v in access)
        ):
            raise RuntimeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    for method in methods:
        _quality_copy_check_role(method)
    return _read_cast("_QualityCopyOrigin", record)


def _complete_quality_copy_origin() -> tuple[_ReadAny, ...]:
    namespace = globals()
    module = _read_sys.modules[__name__]
    kind = _QualityCopyOrigin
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
    issued: dict[str, _QualityCopyOrigin] = {}
    roles: tuple[tuple[str, tuple[object, ...]], ...] = ()
    definitions: tuple[tuple[str, tuple[object, ...]], ...] = ()
    completed: dict[str, tuple[tuple[str, tuple[object, ...]], ...]] = {}
    context = (namespace, module, kind, kind_image, completed, issued)

    def declare_quality() -> _QualityCopyOrigin:
        return _quality_copy_declare("QUALITY", context)

    def require_quality() -> object:
        record = _quality_copy_require("QUALITY", context)
        # The original child require is authenticated above BEFORE invocation.
        return _quality_copy_check_role(record[8])(record[6])

    functions = (
        ("_declare_quality_copy_origin", declare_quality),
        ("_require_quality_copy_origin", require_quality),
    )
    definitions = tuple(
        (name, _quality_copy_function_role(fn))
        for name, fn in (
            ("_quality_copy_function_role", _quality_copy_function_role),
            ("_quality_copy_check_role", _quality_copy_check_role),
            ("_quality_copy_parent_current", _quality_copy_parent_current),
            ("_quality_copy_declare", _quality_copy_declare),
            ("_quality_copy_require", _quality_copy_require),
        )
    )
    roles = tuple((name, _quality_copy_function_role(fn)) for name, fn in functions)
    completed["operations"] = roles
    completed["definitions"] = definitions
    return roles, definitions, declare_quality, require_quality


(
    _QUALITY_COPY_ORIGIN_OPERATIONS,
    _QUALITY_COPY_ORIGIN_DEFINITIONS,
    _declare_quality_copy_origin,
    _require_quality_copy_origin,
) = _complete_quality_copy_origin()
