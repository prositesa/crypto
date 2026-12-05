"""Pure sealed data for an actual Store-prepared OMS fill; no I/O or authority."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from hashlib import sha256
from typing import ClassVar, Final

from pydantic import ConfigDict, TypeAdapter

from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.outcomes import ClassifiedOutcome, ClassifiedWriteOutcome
from trader_domain.recon_model import (
    ReadSet,
    ReconLocalState,
    ReconPolicy,
    ReconVerdicts,
    compare,
)
from trader_domain.recovered_primary import RecoveredPrimary
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
)
from trader_domain.venue_models import VenueFill

_FILL_SEAL: Final = object()
_TERMINAL_STEPS: Final = 2


class FillDisposition(StrEnum):
    FRESH = "FRESH"
    RETAINED = "RETAINED"


@dataclass(frozen=True, slots=True)
class FillPublicationData:
    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    key: DispatchKey
    before: OrderRecord
    after: OrderRecord
    evidence: OrderEvidence
    effects: tuple[OrderEffect, ...]
    ledger_before: ReservationLedger
    ledger_after: ReservationLedger
    reservation_id: str
    order_sha256: str
    fill_sha256: str | None
    disposition: FillDisposition
    events: tuple[ReservationEvent, ...]

    def __post_init__(self) -> None:
        if type(self.disposition) is not FillDisposition:
            raise ValueError("native fill disposition required")
        if self.ledger_before.book is not self.ledger_after.book:
            raise ValueError("native fill ledger book changed")
        if self.disposition is FillDisposition.RETAINED:
            if self.events or self.ledger_before != self.ledger_after or self.fill_sha256 is None:
                raise ValueError("retained fill cannot replay lifecycle input")
        elif (
            len(self.events) != (_TERMINAL_STEPS if self.after.state is OrderState.FILLED else 1)
            or self.events[0].kind is not ReservationEventKind.FILL
            or (
                len(self.events) == _TERMINAL_STEPS
                and self.events[1].kind is not ReservationEventKind.TERMINAL
            )
            or self.fill_sha256 is not None
        ):
            raise ValueError("fresh fill needs only its actual native lifecycle steps")


def _fill_bytes(data: FillPublicationData) -> bytes:
    if type(data) is not FillPublicationData:
        raise ValueError("exact native fill publication data required")
    return TypeAdapter(FillPublicationData).dump_json(data, warnings="error")


@dataclass(frozen=True, slots=True, init=False)
class PreparedFill:
    """Audited read data from the exact OMS issuer, fenced again before any effect."""

    _writer: object
    _data: FillPublicationData
    _sha256: str
    _seal: object

    def __init__(self, writer: object, data: FillPublicationData, *, seal: object) -> None:
        if seal is not _FILL_SEAL:
            raise ValueError("native OMS preparation issuer refused")
        raw = _fill_bytes(data)
        object.__setattr__(self, "_writer", writer)
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "_sha256", sha256(raw).hexdigest())
        object.__setattr__(self, "_seal", seal)

    def check(self, writer: object) -> None:
        if (
            type(self) is not PreparedFill
            or getattr(self, "_seal", None) is not _FILL_SEAL
            or self._writer is not writer
            or sha256(_fill_bytes(self._data)).hexdigest() != self._sha256
        ):
            raise ValueError("native OMS preparation owner or payload changed")

    @property
    def data(self) -> FillPublicationData:
        self.check(self._writer)
        return TypeAdapter(FillPublicationData).validate_json(_fill_bytes(self._data), strict=True)


def _issue_prepared_fill(writer: object, data: FillPublicationData) -> PreparedFill:
    return PreparedFill(writer, data, seal=_FILL_SEAL)


_OUTCOME_SEAL: Final = object()


NEVER_SENT_ACTIONS: Final = frozenset({LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2})
"""The local facts (O2) that end a CREATED order with no byte handed to the gate."""


class OutcomeDisposition(StrEnum):
    FRESH = "FRESH"
    RETAINED = "RETAINED"


class OrderOutcomeKind(StrEnum):
    CANCELED = "ORDER_CANCELED"
    REJECTED = "ORDER_REJECTED"
    EXPIRED = "ORDER_EXPIRED"
    UNKNOWN = "ORDER_OUTCOME_UNKNOWN"


@dataclass(frozen=True, slots=True)
class OrderOutcomeData:
    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    key: DispatchKey
    before: OrderRecord
    after: OrderRecord
    evidence: OrderEvidence | LocalEvidence
    effects: tuple[OrderEffect, ...]
    ledger_before: ReservationLedger
    ledger_after: ReservationLedger
    reservation_id: str
    order_sha256: str
    cause_event_id: str
    kind: OrderOutcomeKind
    disposition: OutcomeDisposition
    lifecycle: ReservationEvent | None

    def __post_init__(self) -> None:
        if (
            type(self.kind) is not OrderOutcomeKind
            or type(self.disposition) is not OutcomeDisposition
        ):
            raise ValueError("exact native order outcome kind and disposition required")
        if type(self.evidence) is LocalEvidence and (
            self.evidence.action not in NEVER_SENT_ACTIONS
            or self.before.state is not OrderState.CREATED
            or self.kind is not OrderOutcomeKind.REJECTED
        ):
            raise ValueError("local order outcome is only a never-sent CREATED rejection")
        expected = {
            OrderOutcomeKind.CANCELED: OrderState.CANCELED,
            OrderOutcomeKind.REJECTED: OrderState.REJECTED,
            OrderOutcomeKind.EXPIRED: OrderState.EXPIRED,
            OrderOutcomeKind.UNKNOWN: OrderState.UNKNOWN,
        }[self.kind]
        if (
            self.after.state is not expected
            or self.ledger_before.book is not self.ledger_after.book
        ):
            raise ValueError("native order outcome state or ledger book changed")
        if self.disposition is OutcomeDisposition.RETAINED:
            if self.lifecycle is not None or self.ledger_before != self.ledger_after:
                raise ValueError("retained outcome cannot replay native lifecycle input")
        elif self.lifecycle is None or self.lifecycle.kind is not (
            ReservationEventKind.UNKNOWN
            if self.kind is OrderOutcomeKind.UNKNOWN
            else ReservationEventKind.TERMINAL
        ):
            raise ValueError("fresh order outcome needs its exact native lifecycle step")


def _outcome_bytes(data: OrderOutcomeData) -> bytes:
    if type(data) is not OrderOutcomeData:
        raise ValueError("exact native order outcome data required")
    observed = data.evidence.result if type(data.evidence) is OrderEvidence else None
    if observed is not None and type(observed.outcome) not in {
        ClassifiedOutcome,
        ClassifiedWriteOutcome,
    }:
        raise ValueError("exact native read or write outcome required")
    # Keep every declared native serializer, including exact rational units.
    # The separately typed write payload binds every subclass field as well.
    raw = TypeAdapter(OrderOutcomeData).dump_json(data, warnings="error")
    if observed is not None and type(observed.outcome) is ClassifiedWriteOutcome:
        native = TypeAdapter(ClassifiedWriteOutcome).dump_json(observed.outcome, warnings="error")
        return raw + b"\0ClassifiedWriteOutcome\0" + native
    return raw


@dataclass(frozen=True, slots=True, init=False)
class PreparedOrderOutcome:
    """Original native observations read by the exact OMS owner, never authority."""

    _writer: object
    _data: OrderOutcomeData
    _sha256: str
    _seal: object

    def __init__(self, writer: object, data: OrderOutcomeData, *, seal: object) -> None:
        if seal is not _OUTCOME_SEAL:
            raise ValueError("native OMS outcome preparation issuer refused")
        raw = _outcome_bytes(data)
        object.__setattr__(self, "_writer", writer)
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "_sha256", sha256(raw).hexdigest())
        object.__setattr__(self, "_seal", seal)

    def check(self, writer: object) -> None:
        if (
            type(self) is not PreparedOrderOutcome
            or getattr(self, "_seal", None) is not _OUTCOME_SEAL
            or self._writer is not writer
            or sha256(_outcome_bytes(self._data)).hexdigest() != self._sha256
        ):
            raise ValueError("native OMS outcome preparation owner or data changed")

    @property
    def data(self) -> OrderOutcomeData:
        self.check(self._writer)
        raw = _outcome_bytes(self._data)
        data_adapter = TypeAdapter(OrderOutcomeData)
        copied = data_adapter.validate_json(
            data_adapter.dump_json(self._data, warnings="error"), strict=True
        )
        if type(copied.evidence) is not type(self._data.evidence):
            raise ValueError("native order outcome evidence kind changed during copy")
        original = (
            self._data.evidence.result if type(self._data.evidence) is OrderEvidence else None
        )
        if original is not None and type(copied.evidence) is OrderEvidence:
            target = copied.evidence.result
            if target is None:
                raise ValueError("native order outcome disappeared during copy")
            if type(original.outcome) is ClassifiedWriteOutcome:
                adapter = TypeAdapter(ClassifiedWriteOutcome)
                classified = adapter.validate_json(
                    adapter.dump_json(original.outcome, warnings="error"), strict=True
                )
                copied = replace(
                    copied,
                    evidence=replace(copied.evidence, result=replace(target, outcome=classified)),
                )
            copied_result = (
                copied.evidence.result if type(copied.evidence) is OrderEvidence else None
            )
            if copied_result is None or type(copied_result.outcome) is not type(original.outcome):
                raise ValueError("native order outcome type changed during copy")
        if _outcome_bytes(copied) != raw:
            raise ValueError("native order outcome full payload changed during copy")
        return copied


def _issue_prepared_order_outcome(writer: object, data: OrderOutcomeData) -> PreparedOrderOutcome:
    return PreparedOrderOutcome(writer, data, seal=_OUTCOME_SEAL)


_RECON_HASH_HEX_LEN: Final = 64


@dataclass(frozen=True, slots=True)
class ReconOrderData:
    """An untrusted query transition; it grants neither adoption nor dispatch."""

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    key: DispatchKey
    before: OrderRecord
    after: OrderRecord
    evidence: OrderEvidence

    def __post_init__(self) -> None:
        if (
            type(self.key) is not DispatchKey
            or type(self.before) is not OrderRecord
            or type(self.after) is not OrderRecord
            or type(self.evidence) is not OrderEvidence
            or self.evidence.source is not EvidenceSource.QUERY
        ):
            raise ValueError("native reconciliation query data required")
        observed = self.evidence.result
        if observed is None or type(observed.outcome) is not ClassifiedOutcome:
            raise ValueError("reconciliation query needs its original read classification")
        if apply_evidence(self.before, self.evidence)[0] != self.after:
            raise ValueError("reconciliation query transition changed")
        if (self.before.scope, self.before.key, self.before.client_id) != (
            self.after.scope,
            self.after.key,
            self.after.client_id,
        ):
            raise ValueError("reconciliation order identity changed")


@dataclass(frozen=True, slots=True)
class ReconLifecycleData:
    """Original reservation mathematics input, not authenticated read evidence."""

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    reservation_id: str
    event: ReservationEvent

    def __post_init__(self) -> None:
        if type(self.reservation_id) is not str or not self.reservation_id:
            raise ValueError("reconciliation reservation identity required")
        if type(self.event) is not ReservationEvent or self.event.kind not in {
            ReservationEventKind.FILL,
            ReservationEventKind.TERMINAL,
            ReservationEventKind.UNKNOWN,
        }:
            raise ValueError("reconciliation cannot invent another lifecycle kind")


@dataclass(frozen=True, slots=True)
class ReconPublicationData:
    """Closed full-pass DATA. A matching hash or consistent verdict is not authority.

    The native publisher must still authenticate the genuine captured pass,
    current account/Clock/Store generation and financial predecessor before any
    FULL transaction. No field here can assert RESTORED or release entry holds.
    """

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    financial_before: str
    local: ReconLocalState
    read: ReadSet
    policy: ReconPolicy
    verdicts: ReconVerdicts
    orders: tuple[ReconOrderData, ...]
    fills: tuple[VenueFill, ...]
    ledger_before: ReservationLedger
    ledger_after: ReservationLedger
    lifecycle: tuple[ReconLifecycleData, ...]
    recovered: tuple[RecoveredPrimary, ...] = ()

    def __post_init__(self) -> None:
        if (
            type(self.financial_before) is not str
            or len(self.financial_before) != _RECON_HASH_HEX_LEN
            or any(char not in "0123456789abcdef" for char in self.financial_before)
            or type(self.local) is not ReconLocalState
            or type(self.read) is not ReadSet
            or type(self.policy) is not ReconPolicy
            or type(self.verdicts) is not ReconVerdicts
            or type(self.ledger_before) is not ReservationLedger
            or type(self.ledger_after) is not ReservationLedger
        ):
            raise ValueError("complete reconciliation publication data required")
        scope = self.read.book, self.read.venue_id
        if (
            (self.local.book, self.local.venue_id) != scope
            or (self.verdicts.book, self.verdicts.venue_id) != scope
            or self.ledger_before.book is not self.read.book
            or self.ledger_after.book is not self.read.book
        ):
            raise ValueError("reconciliation publication scope changed")
        if compare(self.local, self.read, self.policy) != self.verdicts:
            raise ValueError("reconciliation verdict data differs from original comparison")
        self._check_rows()

    def _check_rows(self) -> None:
        if (
            type(self.orders) is not tuple
            or any(type(row) is not ReconOrderData for row in self.orders)
            or type(self.fills) is not tuple
            or any(type(row) is not VenueFill for row in self.fills)
            or type(self.lifecycle) is not tuple
            or any(type(row) is not ReconLifecycleData for row in self.lifecycle)
            or type(self.recovered) is not tuple
            or any(type(row) is not RecoveredPrimary for row in self.recovered)
        ):
            raise ValueError("reconciliation batch rows must be exact immutable tuples")
        if len({row.key for row in self.orders}) != len(self.orders):
            raise ValueError("reconciliation order keys repeat")
        updates = {row.client_id: row for row in self.verdicts.order_updates}
        if {row.after.client_id: row.after for row in self.orders} != updates:
            raise ValueError("reconciliation batch omits or changes an order proposal")
        if any(
            (row.after.scope.book, row.after.scope.venue_id) != (self.read.book, self.read.venue_id)
            for row in self.orders
        ) or any(
            (row.scope.book, row.scope.venue_id) != (self.read.book, self.read.venue_id)
            for row in self.fills
        ):
            raise ValueError("reconciliation batch contains foreign scope data")
        if len({(row.key, row.trade_id) for row in self.fills}) != len(self.fills):
            raise ValueError("reconciliation fill identities repeat")


_RECON_SEAL: Final = object()


def _recon_bytes(data: ReconPublicationData) -> bytes:
    if type(data) is not ReconPublicationData:
        raise TypeError("exact closed reconciliation DATA required")
    return TypeAdapter(ReconPublicationData).dump_json(data, warnings="error")


@dataclass(frozen=True, slots=True, init=False)
class PreparedReconPublication:
    """Native read preparation, still not a captured-pass/adoption capability."""

    _writer: object
    _data: ReconPublicationData
    _sha256: str
    _seal: object

    def __init__(self, writer: object, data: ReconPublicationData, *, seal: object) -> None:
        if seal is not _RECON_SEAL:
            raise ValueError("native reconciliation preparation issuer refused")
        raw = _recon_bytes(data)
        object.__setattr__(self, "_writer", writer)
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "_sha256", sha256(raw).hexdigest())
        object.__setattr__(self, "_seal", seal)

    def check(self, writer: object) -> None:
        if (
            type(self) is not PreparedReconPublication
            or getattr(self, "_seal", None) is not _RECON_SEAL
            or self._writer is not writer
            or sha256(_recon_bytes(self._data)).hexdigest() != self._sha256
        ):
            raise ValueError("native reconciliation preparation owner or DATA changed")

    @property
    def data(self) -> ReconPublicationData:
        self.check(self._writer)
        raw = _recon_bytes(self._data)
        copied = TypeAdapter(ReconPublicationData).validate_json(raw, strict=True)
        if _recon_bytes(copied) != raw:
            raise ValueError("native reconciliation DATA changed during copy")
        return copied


def _issue_prepared_recon(writer: object, data: ReconPublicationData) -> PreparedReconPublication:
    return PreparedReconPublication(writer, data, seal=_RECON_SEAL)
