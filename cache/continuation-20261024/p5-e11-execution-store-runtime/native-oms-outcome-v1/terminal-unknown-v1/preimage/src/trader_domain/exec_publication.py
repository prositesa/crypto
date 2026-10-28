"""Pure sealed data for an actual Store-prepared OMS fill; no I/O or authority."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from typing import ClassVar, Final

from pydantic import ConfigDict, TypeAdapter

from trader_domain.exec_ids import DispatchKey  # noqa: TC001 - runtime Pydantic data schema
from trader_domain.exec_machine import OrderEffect, OrderEvidence, OrderRecord, OrderState
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
)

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
