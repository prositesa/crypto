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
from typing import TYPE_CHECKING

from trader.risk.memory_store import InvalidCommit
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_machine import LocalAction, LocalEvidence
from trader_domain.paper_protection import protection_journal_data

if TYPE_CHECKING:
    from trader.risk.native_paper import _NativePaperSystemInput, NativePaperMachineSnapshot, PaperSystemCalculation


_ACTOR_MODULE = "trader.sys.service.paper_protection_records"
_OPERATIONS = (
    "_owned",
    "_retiring_owned",
    "_cleanup_owned",
    "_engine",
    "_task",
    "_snapshot",
    "_system_request",
    "_system_capture_current",
    "_system_runtime_metadata",
    "_system_runtime_storage",
    "_finish_system_capture",
    "_system_outcome_json",
    "_source_stage",
    "_ledger_actor",
    "initial_binding",
    "cover_bytes",
    "decode_cover",
    "check_reducing_dispatch",
)


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _ProtectionIssuer:
    module: ModuleType
    actor: type[object]
    namespace: tuple[tuple[str, object], ...]
    operations: tuple[tuple[str, FunctionType, object, object], ...]

    def check(self) -> None:
        _issuer_originals()
        original = _ISSUED.get(self)
        if (
            type(self) is not _ProtectionIssuer
            or original is None
            or any(
                left is not right
                for left, right in zip(
                    (self.module, self.actor, self.namespace, self.operations),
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
        ):
            raise InvalidCommit("PAPER_PROTECTION_DEFINING_ACTOR_CHANGED")
        for name, operation, code, globals_ in self.operations:
            if (
                type(operation) is not FunctionType
                or
                namespace.get(name) is not operation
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
    issuer = _ProtectionIssuer(module, actor, tuple(vars(actor).items()), tuple(operations))
    _ISSUED[issuer] = (module, actor, issuer.namespace, issuer.operations)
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


def prepare_protection_system(
    captured: _NativePaperSystemInput, machine: NativePaperMachineSnapshot, *, parent: str,
) -> PaperSystemCalculation:
    """Distinct reducing DATA calculation; physical publication stays original."""
    from trader.risk.native_paper import native_paper_system_calculation_type  # noqa: PLC0415 -- Same native package completes before this DATA calculation.

    operation = protection_actor_operation(captured, "_system_capture_current")
    if operation is None:
        raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_ACTOR_REQUIRED")
    operation(captured, caller=False, current=True)
    data = protection_journal_data(captured.origin_json)
    if machine != captured.machine or parent != machine.risk_digest or data.record != captured.record or data.phase != captured.phase.value:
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
        if old is None or type(evidence) is not LocalEvidence or evidence.action is not LocalAction.TX2_COMMITTED or state not in {"CREATED", "SENT"} or captured.outcome is not None:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_TX2_REQUIRED")
        applied = state == "CREATED"
    elif data.phase == "O2":
        if old is None or type(evidence) is not LocalEvidence or evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2} or state not in {"CREATED", "NOT_SENT"} or captured.outcome is not None:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_O2_REQUIRED")
        applied = state == "CREATED"
    else:
        if old is None or state not in {"SENT", "OUTCOME"} or evidence is not None or captured.outcome is None:
            raise InvalidCommit("PAPER_PROTECTION_ACTUAL_OUTCOME_REQUIRED")
        outcome_operation = protection_actor_operation(captured, "_system_outcome_json")
        if outcome_operation is None or outcome_operation(captured) != data.outcome_json:
            raise InvalidCommit("PAPER_PROTECTION_SOURCE_OUTCOME_CHANGED")
        applied = state == "SENT"
    return native_paper_system_calculation_type()(
        before=captured.root, record=captured.record, phase=captured.phase,
        evidence=evidence, origin_json=captured.origin_json,
        outcome_json=data.outcome_json, applied=applied,
    )
