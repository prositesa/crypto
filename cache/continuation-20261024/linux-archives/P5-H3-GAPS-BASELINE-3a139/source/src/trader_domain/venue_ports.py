"""L0 execution ports (Phase 5 E1, C-19, AMEND4/5).

These are injected protocols, never an HTTP/signing implementation. Every query
has an explicit caller deadline and every write takes its dispatch capability
first. Core's eventual adapter ends at the safe-box gateway (AMEND5); no endpoint
or credential is carried by these ports.

VenueEvents exposes the concrete partial UserEvent union. It is an injected async
iterator contract, not a private-stream transport or reconciliation implementation.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

from trader_domain.exec_ids import DispatchKey
from trader_domain.risk_inputs import BracketTable
from trader_domain.user_events import UserEvent
from trader_domain.venue_models import (
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    SettingRequest,
    VenueAlgo,
    VenueBalance,
    VenueCapabilities,
    VenueConfig,
    VenueFill,
    VenueIncome,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey

__all__ = ("DispatchToken", "VenueCapabilities", "VenueEvents", "VenueReads", "VenueWrites")


@dataclass(frozen=True, slots=True)
class DispatchToken:
    """A dispatch-key capability, constructed only in execution/dispatch.py.

    The existing architecture rule enforces constructor ownership. The real
    dispatcher must issue it after durable tx2; this vocabulary neither commits
    that transaction nor turns the record into cryptographic send authority.
    """

    key: DispatchKey

    def __post_init__(self) -> None:
        if type(self.key) is not DispatchKey:
            raise TypeError("DispatchToken needs a native DispatchKey")
        copied = DispatchKey(self.key.intent_id, self.key.purpose, self.key.attempt, self.key.slice)
        object.__setattr__(self, "key", copied)


class VenueReads(Protocol):
    """The exact eighteen planned queries; snapshots are native facts, not adoption."""

    @property
    def scope(self) -> VenueScope: ...

    async def order_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...

    async def algo_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]: ...

    async def working_orders(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]: ...

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]: ...

    async def positions(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenuePosition, ...]]: ...

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]: ...

    async def fills_since(
        self,
        key: InstrumentKey,
        since_ms: int,
        *,
        until_ms: int | None,
        deadline_ns: int,
    ) -> VenueResult[tuple[VenueFill, ...]]: ...

    async def orders_since(
        self,
        key: InstrumentKey,
        since_ms: int,
        *,
        until_ms: int | None,
        deadline_ns: int,
    ) -> VenueResult[tuple[VenueOrder, ...]]: ...

    async def algos_since(
        self,
        key: InstrumentKey,
        since_ms: int,
        *,
        until_ms: int | None,
        deadline_ns: int,
    ) -> VenueResult[tuple[VenueAlgo, ...]]: ...

    async def liquidations_since(
        self,
        key: InstrumentKey | None,
        since_ms: int,
        *,
        until_ms: int | None,
        deadline_ns: int,
    ) -> VenueResult[tuple[VenueFill, ...]]: ...

    async def income_window(
        self, start_ms: int, end_ms: int, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueIncome, ...]]: ...

    async def symbol_config(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]: ...

    async def account_config(self, *, deadline_ns: int) -> VenueResult[VenueConfig]: ...

    async def position_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]: ...

    async def asset_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]: ...

    async def trading_status(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]: ...

    async def brackets(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[BracketTable]: ...

    async def commission(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]: ...


class VenueWrites(Protocol):
    """Seven explicit verbs; capability first, typed request next, caller deadline last."""

    @property
    def scope(self) -> VenueScope: ...

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...

    async def submit_algo(
        self, token: DispatchToken, request: AlgoRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]: ...

    async def cancel_order(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...

    async def cancel_algo(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]: ...

    async def amend_order(
        self, token: DispatchToken, request: AmendRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]: ...

    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]: ...

    async def set_margin_type(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]: ...


class VenueEvents(Protocol):
    """Scoped partial observations; the provider owns its actual private-stream lifecycle."""

    @property
    def scope(self) -> VenueScope: ...

    def events(self) -> AsyncIterator[UserEvent]: ...
