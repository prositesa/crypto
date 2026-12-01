"""Native PAPER protection DATA and ordinary actor/producer registration.

Every physical job and committed FULL remains owned by the native publisher and Store.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from trader.risk.memory_store import InvalidCommit
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_machine import LocalAction, LocalEvidence
from trader_domain.paper_protection import protection_journal_data

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import FunctionType

    from trader.risk.native_paper import (
        NativePaperMachineSnapshot,
        PaperSystemCalculation,
        _NativePaperSystemInput,
    )


@dataclass(frozen=True, slots=True)
class _ProtectionIssuer:
    actor: type[object]
    operations: Mapping[str, FunctionType]

    def check(self) -> None:
        """Compatibility shim until later slices remove remaining consumers."""


def _protection_actor_issuer() -> _ProtectionIssuer | None:
    """The existing completed actor owns its immutable operation table."""
    module = sys.modules.get("trader.sys.service.paper_protection_records")
    issuer: _ProtectionIssuer | None = (
        getattr(module, "_NATIVE_PAPER_PROTECTION_ISSUER", None) if module is not None else None
    )
    return issuer


def complete_protection_actor() -> _ProtectionIssuer:
    module = sys.modules["trader.sys.service.paper_protection_records"]
    names = (
        "_owned",
        "_retiring_owned",
        "_cleanup_owned",
        "_engine",
        "_task",
        "_snapshot",
        "_system_request",
        "_corrected_sample",
        "_system_capture_current",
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
    return _ProtectionIssuer(
        module.NativePaperProtectionRecords,
        MappingProxyType({name: getattr(module, name) for name in names}),
    )


def protection_actor_operation(captured: _NativePaperSystemInput, name: str) -> FunctionType | None:
    issuer = _protection_actor_issuer()
    if issuer is None or not isinstance(captured.actor(), issuer.actor):
        return None
    try:
        return issuer.operations[name]
    except KeyError as error:
        raise InvalidCommit("PAPER_PROTECTION_OPERATION_UNAVAILABLE") from error


def protection_data_operation(name: str) -> FunctionType:
    if name not in {"protection_cover_type", "cover_bytes", "decode_cover"}:
        raise InvalidCommit("PAPER_PROTECTION_DATA_OPERATION_ONLY")
    issuer = _protection_actor_issuer()
    if issuer is None:
        raise InvalidCommit("PAPER_PROTECTION_ACTOR_UNAVAILABLE")
    return issuer.operations[name]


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
