"""Fixed native PAPER protection issuer, distinct from ENTRY and SETTINGS.

The nominal declaration captures defining operations, not a registration API.
Only a completed original protection actor can supply a native SYSTEM capture;
the existing publisher still owns every physical job and FULL receipt.
"""

from __future__ import annotations

import sys
import weakref
from dataclasses import dataclass
from types import FunctionType, ModuleType
from typing import TYPE_CHECKING, Any, cast

from trader.risk.memory_store import InvalidCommit
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_machine import LocalAction, LocalEvidence
from trader_domain.paper_protection import protection_journal_data

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.risk.native_paper import (
        NativePaperMachineSnapshot,
        PaperSystemCalculation,
        _NativePaperSystemInput,
    )


_ACTOR_MODULE = "trader.sys.service.paper_protection_records"
_OPERATIONS = (
    "_owned",
    "_retiring_owned",
    "_cleanup_owned",
    "_engine",
    "_task",
    "_snapshot",
    "_system_request",
    "_corrected_sample",
    "_system_capture_current",
    "_system_runtime_metadata",
    "_system_runtime_storage",
    "_finish_system_capture",
    "_system_outcome_json",
    "_source_stage",
    "_source_method",
    "_ledger_actor",
    "initial_binding",
    "cover_bytes",
    "protection_cover_type",
    "decode_cover",
    "check_reducing_dispatch",
)


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _ProtectionIssuer:
    module: ModuleType
    actor: type[object]
    namespace: tuple[tuple[str, object], ...]
    operations: tuple[tuple[str, FunctionType, object, object], ...]
    dependencies: tuple[tuple[str, object], ...]

    def check(self) -> None:
        _issuer_originals()
        original = _ISSUED.get(self)
        if (
            type(self) is not _ProtectionIssuer
            or original is None
            or any(
                left is not right
                for left, right in zip(
                    (self.module, self.actor, self.namespace, self.operations, self.dependencies),
                    original,
                    strict=True,
                )
            )
        ):
            raise InvalidCommit("PAPER_PROTECTION_UNISSUED_ISSUER")
        namespace = vars(self.module)
        if (
            sys.modules.get(_ACTOR_MODULE) is not self.module
            or namespace.get("_NATIVE_PAPER_PROTECTION_ISSUER") is not self
            or namespace.get("NativePaperProtectionRecords") is not self.actor
            or tuple(vars(self.actor)) != tuple(name for name, _value in self.namespace)
            or any(vars(self.actor).get(name) is not value for name, value in self.namespace)
            or any(namespace.get(name) is not value for name, value in self.dependencies)
        ):
            raise InvalidCommit("PAPER_PROTECTION_DEFINING_ACTOR_CHANGED")
        # Independently issued actor metadata retains the resolver dependency;
        # its mutable defining alias or a replaced closure cannot attest itself.
        resolver, code, scope, closure, cells, defaults, kwdefaults, token = cast(
            "tuple[Any, ...]", dict(self.dependencies)["_ACCESS_DEFINITION"]
        )
        if (
            type(resolver) is not FunctionType
            or resolver.__code__ is not code
            or resolver.__globals__ is not scope
            or resolver.__closure__ is not closure
            or resolver.__defaults__ is not defaults
            or resolver.__kwdefaults__ is not kwdefaults
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), cells, strict=True)
            )
            or namespace.get("_access_require") is not resolver
            or namespace.get("_ACCESS_TOKEN") is not token
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SOURCE_RESOLVER_CHANGED")
        for name, operation, code, globals_ in self.operations:
            if (
                type(operation) is not FunctionType
                or name not in namespace
                or namespace[name] is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not globals_
                or globals_ is not namespace
            ):
                raise InvalidCommit("PAPER_PROTECTION_DEFINING_OPERATION_CHANGED")


_ISSUED: weakref.WeakKeyDictionary[_ProtectionIssuer, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)
_ISSUER_CLASS = _ProtectionIssuer
_ISSUER_NAMESPACE = tuple(vars(_ProtectionIssuer).items())
_ISSUER_MRO = _ProtectionIssuer.__mro__
_ISSUER_FUNCTIONS = tuple(
    (value, value.__code__, value.__globals__)
    for value in vars(_ProtectionIssuer).values()
    if type(value) is FunctionType
)


def _issuer_originals() -> None:
    if (
        _ProtectionIssuer is not _ISSUER_CLASS
        or _ProtectionIssuer.__mro__ != _ISSUER_MRO
        or tuple(vars(_ProtectionIssuer)) != tuple(name for name, _value in _ISSUER_NAMESPACE)
        or any(vars(_ProtectionIssuer).get(name) is not value for name, value in _ISSUER_NAMESPACE)
        or any(
            operation.__code__ is not code or operation.__globals__ is not namespace
            for operation, code, namespace in _ISSUER_FUNCTIONS
        )
    ):
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ISSUER_DEFINITION_REQUIRED")


def complete_protection_actor() -> _ProtectionIssuer:
    """Zero-argument, one defining declaration; no caller-selected class/callback."""
    _issuer_originals()
    module = sys.modules.get(_ACTOR_MODULE)
    if type(module) is not ModuleType:
        raise InvalidCommit("PAPER_PROTECTION_DEFINING_MODULE_REQUIRED")
    namespace = vars(module)
    caller = sys._getframe(1)  # noqa: SLF001 -- Actual defining module frame, not caller-supplied metadata.
    if caller.f_globals is not namespace or caller.f_code.co_name != "<module>":
        raise InvalidCommit("PAPER_PROTECTION_DEFINING_ACTOR_EOF_REQUIRED")
    actor = namespace.get("NativePaperProtectionRecords")
    if not isinstance(actor, type) or "_NATIVE_PAPER_PROTECTION_ISSUER" in namespace:
        raise InvalidCommit("PAPER_PROTECTION_ONCE_DEFINING_DECLARATION_REQUIRED")
    constructor = vars(actor).get("__init__")
    if type(constructor) is not FunctionType or constructor.__globals__ is not namespace:
        raise InvalidCommit("PAPER_PROTECTION_DEFINING_CONSTRUCTOR_REQUIRED")
    operations = []
    for name in _OPERATIONS:
        operation = namespace.get(name)
        if type(operation) is not FunctionType or operation.__globals__ is not namespace:
            raise InvalidCommit("PAPER_PROTECTION_COMPLETE_DEFINING_OPERATIONS_REQUIRED")
        operations.append((name, operation, operation.__code__, operation.__globals__))
    dependencies = tuple(
        (name, namespace[name])
        for name in (
            "_OWNERS",
            "_COVER",
            "_COVER_SURFACE",
            "_LEDGER_SURFACE",
            "_ACTOR_SURFACE",
            "_OWNER_SURFACE",
            "_STATE_SURFACE",
            "_TASK_SURFACE",
            "_CAPTURE_FIELDS",
            "_access_require",
            "_ACCESS_TOKEN",
            "_ACCESS_DEFINITION",
        )
    )
    issuer = _ProtectionIssuer(
        module, actor, tuple(vars(actor).items()), tuple(operations), dependencies
    )
    _ISSUED[issuer] = (module, actor, issuer.namespace, issuer.operations, issuer.dependencies)
    return issuer


def protection_actor_operation(captured: _NativePaperSystemInput, name: str) -> FunctionType | None:
    """Resolve only the distinct original actor; a foreign actor gains no route."""
    _issuer_originals()
    module = sys.modules.get(_ACTOR_MODULE)
    if module is None:
        return None
    if type(module) is not ModuleType:
        raise InvalidCommit("PAPER_PROTECTION_DEFINING_MODULE_REQUIRED")
    issuer = vars(module).get("_NATIVE_PAPER_PROTECTION_ISSUER")
    if type(issuer) is not _ProtectionIssuer:
        raise InvalidCommit("PAPER_PROTECTION_COMPLETED_ISSUER_REQUIRED")
    issuer.check()
    if type(captured.actor) is not weakref.ReferenceType:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ACTOR_REFERENCE_REQUIRED")
    if type(captured.actor()) is not issuer.actor:
        return None
    for label, operation, _code, _namespace in issuer.operations:
        if label == name:
            return operation
    raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_OPERATION_UNAVAILABLE")


def protection_data_operation(name: str) -> FunctionType:
    """Closed immutable DATA codec access; no actor, capture or write authority."""
    _issuer_originals()
    if name not in {"protection_cover_type", "cover_bytes", "decode_cover"}:
        raise InvalidCommit("PAPER_PROTECTION_DATA_OPERATION_ONLY")
    module = sys.modules.get(_ACTOR_MODULE)
    if type(module) is not ModuleType:
        raise InvalidCommit("PAPER_PROTECTION_DEFINING_MODULE_REQUIRED")
    issuer = vars(module).get("_NATIVE_PAPER_PROTECTION_ISSUER")
    if type(issuer) is not _ProtectionIssuer:
        raise InvalidCommit("PAPER_PROTECTION_COMPLETED_ISSUER_REQUIRED")
    issuer.check()
    return next(
        operation for label, operation, _code, _namespace in issuer.operations if label == name
    )


def prepare_protection_system(
    captured: _NativePaperSystemInput,
    machine: NativePaperMachineSnapshot,
    *,
    parent: str,
) -> PaperSystemCalculation:
    """Distinct reducing DATA calculation; physical publication stays original."""
    from trader.risk.native_paper import native_paper_system_calculation_type  # noqa: PLC0415 -- Same native package completes before this DATA calculation.

    operation = protection_actor_operation(captured, "_system_capture_current")
    if operation is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ACTOR_REQUIRED")
    operation(captured, caller=False, current=True)
    data = protection_journal_data(captured.origin_json)
    if (
        machine != captured.machine
        or parent != machine.risk_digest
        or data.record != captured.record
        or data.phase != captured.phase.value
    ):
        raise InvalidCommit("PAPER_PROTECTION_CURRENT_MACHINE_OR_RECORD_CHANGED")
    old = dict(machine.dispatches).get(data.record.key)
    state = dict(machine.dispatch_states).get(data.record.key)
    if old is not None and old != canonical_bytes(data.record.body()).decode("ascii"):
        raise InvalidCommit("PAPER_PROTECTION_IMMUTABLE_DISPATCH_CHANGED")
    evidence = captured.evidence
    if data.phase == "TX1":
        if evidence is not None or captured.outcome is not None:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TX1_REQUIRED")
        applied = old is None
    elif data.phase == "TX2":
        if (
            old is None
            or type(evidence) is not LocalEvidence
            or evidence.action is not LocalAction.TX2_COMMITTED
            or state not in {"CREATED", "SENT"}
            or captured.outcome is not None
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TX2_REQUIRED")
        applied = state == "CREATED"
    elif data.phase == "O2":
        if (
            old is None
            or type(evidence) is not LocalEvidence
            or evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
            or state not in {"CREATED", "NOT_SENT"}
            or captured.outcome is not None
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_O2_REQUIRED")
        applied = state == "CREATED"
    else:
        if (
            old is None
            or state not in {"SENT", "OUTCOME"}
            or evidence is not None
            or captured.outcome is None
        ):
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_OUTCOME_REQUIRED")
        outcome_operation = protection_actor_operation(captured, "_system_outcome_json")
        if outcome_operation is None or outcome_operation(captured) != data.outcome_json:
            raise InvalidCommit("PAPER_PROTECTION_SOURCE_OUTCOME_CHANGED")
        applied = state == "SENT"
    return native_paper_system_calculation_type()(
        before=captured.root,
        record=captured.record,
        phase=captured.phase,
        evidence=evidence,
        origin_json=captured.origin_json,
        outcome_json=data.outcome_json,
        applied=applied,
    )


def _make_protection_producer_declaration() -> tuple[
    Callable[[], object], Callable[[], tuple[type[object], dict[str, FunctionType]]]
]:
    issued: list[
        tuple[
            object,
            ModuleType,
            type[object],
            tuple[tuple[str, object], ...],
            tuple[tuple[str, FunctionType, object, object, bool], ...],
            tuple[tuple[str, object], ...],
        ]
    ] = []
    frame = sys._getframe  # noqa: SLF001 -- Fixed interpreter defining-module frame, never supplied evidence.

    def declare() -> object:
        module = sys.modules.get("trader.sys.service.paper_protection")
        if type(module) is not ModuleType or issued:
            raise InvalidCommit("PAPER_PROTECTION_ONCE_PRODUCER_DECLARATION_REQUIRED")
        namespace = vars(module)
        caller = frame(1)
        if (
            caller.f_globals is not namespace
            or caller.f_code.co_name != "<module>"
            or "_PROTECTION_PRODUCER_DECLARATION" in namespace
        ):
            raise InvalidCommit("PAPER_PROTECTION_DEFINING_PRODUCER_EOF_REQUIRED")
        kind = namespace.get("NativePaperProtection")
        if type(kind) is not type:
            raise InvalidCommit("PAPER_PROTECTION_COMPLETE_PRODUCER_REQUIRED")
        layout = tuple(vars(kind).items())
        functions = tuple(
            (name, function, function.__code__, function.__globals__, bound)
            for values, bound in ((namespace, False), (vars(kind), True))
            for name, function in values.items()
            if type(function) is FunctionType and function.__globals__ is namespace
        )
        marker = object()
        fixed = tuple(
            (name, namespace[name])
            for name in (
                "_OWNERS",
                "_PRODUCER_SURFACE",
                "_OWNER_SURFACE",
                "_DESK_SURFACE",
                "_GUARD_SURFACE",
                "_WRITER_SURFACE",
                "_NO_ENTRY_SURFACE",
                "_UNCERTAINTY_SURFACE",
                "source_module",
                "records_module",
                "ProtectionDesk",
                "Guard",
                "NativePaperProtectionRecords",
            )
        )
        issued.append((marker, module, kind, layout, functions, fixed))
        return marker

    def require() -> tuple[type[object], dict[str, FunctionType]]:
        if len(issued) != 1:
            raise InvalidCommit("PAPER_PROTECTION_PRODUCER_NOT_DECLARED")
        marker, module, kind, layout, functions, fixed = issued[0]
        namespace = vars(module)
        if (
            sys.modules.get("trader.sys.service.paper_protection") is not module
            or namespace.get("NativePaperProtection") is not kind
            or namespace.get("_PROTECTION_PRODUCER_DECLARATION") is not marker
            or tuple(vars(kind).items()) != layout
            or any(namespace.get(name) is not value for name, value in fixed)
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PRODUCER_CHANGED")
        operations: dict[str, FunctionType] = {}
        for item in functions:
            name, function, code, globals_, bound = item
            current = vars(kind) if bound else namespace
            if (
                current.get(name) is not function
                or function.__code__ is not code
                or function.__globals__ is not globals_
            ):
                raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_PRODUCER_METHOD_CHANGED")
            operations[name] = function
        return kind, operations

    return declare, require


complete_protection_producer, protection_producer_operations = (
    _make_protection_producer_declaration()
)
