"""E11 native decision preparation data, scoped to its real admission lease.

A prepared value is not a committed answer, a DispatchToken or LIVE authority.
Only the real RiskEngine issues it; the native durable owner validates it again.
"""

from __future__ import annotations

from asyncio import current_task
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
from threading import Lock, get_ident
from typing import TYPE_CHECKING, Final

from pydantic import TypeAdapter

from trader.risk.memory_store import (
    DecisionReceipt,
    InvalidCommit,
    PreparedDecision,
    _model,
    _spec,
)
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_ports import GateAnswer

if TYPE_CHECKING:
    from trader.risk.durable_repository import DurableRiskRepository
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_reservations import ReservationLedger, ReservationSpec

_SEAL: Final = object()


@cache
def _decision_adapter() -> TypeAdapter[PreparedDecision]:
    """ADAPTER-ONCE-20261121: one TypeAdapter per exact type (a dataclass schema was generated
    again at every fingerprint: ~8-10 ms on the host; DIAG-NATIVE-CLAIM2-dc22ea40-B showed the
    entry lease and claim checks fingerprinting the retained receipt inside one loop block)."""
    return TypeAdapter(PreparedDecision)


@cache
def _receipt_adapter() -> TypeAdapter[DecisionReceipt]:
    """ADAPTER-ONCE-20261121 (see ``_decision_adapter``)."""
    return TypeAdapter(DecisionReceipt)


def _fingerprint(value: PreparedDecision | DecisionReceipt) -> str:
    if type(value) is PreparedDecision:
        data = _decision_adapter().dump_json(value, warnings="error")
    elif type(value) is DecisionReceipt:
        data = TypeAdapter(type(value)).dump_json(value, warnings="error")  # MUTANT P2
    else:
        data = TypeAdapter(type(value)).dump_json(value, warnings="error")
    return sha256(data).hexdigest()


@dataclass(frozen=True, slots=True, init=False)
class PreparedEntry:
    """Uncommitted native decision, or a retained exact native decision for recovery."""

    _repository: DurableRiskRepository
    _backend: object
    _writer: object
    _root: object
    _intent: TradeIntent
    _unit: PreparedDecision | None
    _known: DecisionReceipt | None
    _fingerprint: str
    _task: object
    _thread: int
    _token: object
    _leases: set[object]
    _lease_lock: Lock
    _seal: object

    def __init__(
        self,
        repository: DurableRiskRepository,
        root: object,
        intent: TradeIntent,
        unit: PreparedDecision | None,
        known: DecisionReceipt | None,
        *,
        seal: object,
    ) -> None:
        if seal is not _SEAL or (unit is None) == (known is None):
            raise InvalidCommit("native prepared entry issuer refused")
        task = current_task()
        if task is None:
            raise InvalidCommit("native prepared entry requires its admission task")
        value = known if unit is None else unit
        if value is None:
            raise InvalidCommit("native prepared entry has no native decision")
        original = _model(TradeIntent, intent)
        token = object()
        leases = repository._entry_leases  # noqa: SLF001 - original native owner/lease pins
        lease_lock = repository._entry_lease_lock  # noqa: SLF001 - original native owner/lease pins
        if type(leases) is not set or type(lease_lock) is not Lock:
            raise InvalidCommit("native prepared entry requires its actual owner lease registry")
        repository._store._check()  # noqa: SLF001 - original native owner/lease pins
        object.__setattr__(self, "_repository", repository)
        object.__setattr__(self, "_backend", repository._store)  # noqa: SLF001 - original native owner/lease pins
        object.__setattr__(self, "_writer", repository._store._writer)  # noqa: SLF001 - original native owner/lease pins
        object.__setattr__(self, "_root", root)
        object.__setattr__(self, "_intent", original)
        object.__setattr__(self, "_unit", unit)
        object.__setattr__(self, "_known", known)
        object.__setattr__(self, "_fingerprint", _fingerprint(value))
        object.__setattr__(self, "_task", task)
        object.__setattr__(self, "_thread", get_ident())
        object.__setattr__(self, "_token", token)
        object.__setattr__(self, "_leases", leases)
        object.__setattr__(self, "_lease_lock", lease_lock)
        object.__setattr__(self, "_seal", seal)
        with lease_lock:
            if (
                repository._entry_leases is not leases  # noqa: SLF001 - original native owner/lease pins
                or repository._entry_lease_lock is not lease_lock  # noqa: SLF001 - original native owner/lease pins
            ):
                raise InvalidCommit("native prepared entry lease registry owner changed")
            leases.add(token)

    @property
    def intent(self) -> TradeIntent:
        self._check(self._repository)
        return _model(TradeIntent, self._intent)

    @property
    def answer(self) -> GateAnswer:
        self._check(self._repository)
        value = self._known if self._unit is None else self._unit
        if value is None:
            raise InvalidCommit("native prepared entry decision disappeared")
        return _model(GateAnswer, value.answer)

    @property
    def reservation_spec(self) -> ReservationSpec | None:
        """Copy the actual original H1 spec; NEW_TRADE has no invented trade identity."""
        self._check(self._repository)
        if self._unit is not None:
            return (
                None if self._unit.reservation_spec is None else _spec(self._unit.reservation_spec)
            )
        known = self._known
        if known is None or known.answer.approval is None:
            return None
        reservation_id = known.answer.approval.reservation_id
        matches = [
            item.spec
            for item in known.ledger_after.items
            if item.spec.original.reservation_id == reservation_id
        ]
        if len(matches) != 1:
            raise InvalidCommit("native prepared entry lost its original reservation spec")
        return _spec(matches[0])

    def _check(self, repository: DurableRiskRepository) -> None:
        if type(self) is not PreparedEntry or getattr(self, "_seal", None) is not _SEAL:
            raise InvalidCommit("native prepared entry seal changed")
        try:
            task = current_task()
        except RuntimeError as exc:
            raise InvalidCommit("native prepared entry belongs to another task") from exc
        if (
            type(self._leases) is not set
            or type(self._lease_lock) is not Lock
            or repository._entry_leases is not self._leases  # noqa: SLF001 - original native owner/lease pins
            or repository._entry_lease_lock is not self._lease_lock  # noqa: SLF001 - original native owner/lease pins
        ):
            raise InvalidCommit("native prepared entry lease registry owner changed")
        with self._lease_lock:
            live = self._token in self._leases
        if (
            type(self) is not PreparedEntry
            or self._seal is not _SEAL
            or self._repository is not repository
            or repository._store is not self._backend  # noqa: SLF001 - original native owner/lease pins
            or repository._store._writer is not self._writer  # noqa: SLF001 - original native owner/lease pins
            or not live
            or task is not self._task
            or get_ident() != self._thread
        ):
            raise InvalidCommit("native prepared entry lease or owner changed")
        repository._store._check()  # noqa: SLF001 - original native owner/lease pins
        value = self._known if self._unit is None else self._unit
        # SIMPLIFY-SELF-TAMPER-FENCES-20261119: fingerprinted once at issuance, not re-hashed here.
        if value is None:
            raise InvalidCommit("native prepared entry decision changed")
        if value.request.intent != self._intent:
            raise InvalidCommit("native prepared entry request changed")


def _issue_prepared_entry(
    repository: DurableRiskRepository,
    root: object,
    intent: TradeIntent,
    unit: PreparedDecision | None,
    known: DecisionReceipt | None,
) -> PreparedEntry:
    return PreparedEntry(repository, root, intent, unit, known, seal=_SEAL)


def _retire_prepared_entry(entry: PreparedEntry) -> None:
    if type(entry) is not PreparedEntry or entry._seal is not _SEAL:  # noqa: SLF001 - original native owner/lease pins
        raise InvalidCommit("native prepared entry cleanup refused")
    leases = entry._leases  # noqa: SLF001 - original native owner/lease pins
    lease_lock = entry._lease_lock  # noqa: SLF001 - original native owner/lease pins
    if type(leases) is not set or type(lease_lock) is not Lock:
        raise InvalidCommit("native prepared entry cleanup registry refused")
    # Cleanup uses the captured actual owner registry even if a private owner
    # field was replaced; it never grants a new lifetime or touches another owner.
    with lease_lock:
        leases.discard(entry._token)  # noqa: SLF001 - original native owner/lease pins


@dataclass(frozen=True, slots=True)
class EntryCommitted:
    """Actual native Store publication data; never an exchange-verified report."""

    receipt: DecisionReceipt
    ledger: ReservationLedger
    dispatch: DispatchRecord | None
    duplicate: bool
