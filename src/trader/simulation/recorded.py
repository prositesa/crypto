"""Recorded book/print transport through the original owned simulation driver.

This is a T2 feed slice, not the full BT14 campaign or sim_parity verdict. It
retains the existing SIMULATION book and job-local journal policy. Candidate
commands, funding/ADL scenarios, complete trace comparison and the P5 campaign
invariant binding remain with their original owners. No Lab module imports Core.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from trader.sys.service.tool_simulation import ConfiguredSimulationJob
from trader_domain.exchange_models import Side
from trader_domain.replay_events import AggTradePrint, ReplayEvent, event_order_key
from trader_domain.replay_merge import OrderKey
from trader_domain.venue_core import CoreTrade, MarketFrame


class RecordedBook(Protocol):
    """The existing native book binding, without another wire or parser."""

    @property
    def before_event(self) -> OrderKey: ...

    @property
    def frame(self) -> MarketFrame: ...

    @property
    def book_sequence(self) -> int | None: ...


@dataclass(frozen=True, slots=True)
class AppliedSimulationInput:
    """A returned model operation, never a native receipt or parity assertion."""

    event_key: OrderKey
    operation: Literal["BOOK", "TRADE"]
    applied_utc_ns: int
    native_sequence: int | None
    source_ref: str


class SimulationFeedInterruptedError(RuntimeError):
    def __init__(self, applied: AppliedSimulationInput, cause: BaseException) -> None:
        super().__init__("SIMULATION_INPUT_APPLIED_BEFORE_PROCESSING_INTERRUPTION")
        self.applied, self.cause = applied, cause


class RecordedSimulationFeed:
    def __init__(self, job: ConfiguredSimulationJob, *, check_budget: Callable[[], None]) -> None:
        self.job, self._check_budget = job, check_budget

    def _completed(self, applied: AppliedSimulationInput) -> AppliedSimulationInput:
        try:
            self._check_budget()
        except BaseException as cause:
            raise SimulationFeedInterruptedError(applied, cause) from cause
        return applied

    async def book(
        self,
        event: ReplayEvent,
        binding: RecordedBook,
        *,
        source_event_ref: str,
        deadline_ns: int,
    ) -> AppliedSimulationInput:
        self._check_budget()
        if (
            binding.before_event != event_order_key(event)
            or binding.frame.utc_ns > event.available_ns
        ):
            raise ValueError("original book binding must precede its actual recorded event")
        await self.job.observe_frame(
            event.key,
            binding.frame,
            book_sequence=binding.book_sequence,
            deadline_ns=deadline_ns,
        )
        return self._completed(
            AppliedSimulationInput(
                event_order_key(event),
                "BOOK",
                binding.frame.utc_ns,
                binding.book_sequence,
                source_event_ref,
            )
        )

    async def trade(
        self,
        event: AggTradePrint,
        *,
        native_sequence: int,
        source_event_ref: str,
        deadline_ns: int,
    ) -> AppliedSimulationInput:
        self._check_budget()
        trade = CoreTrade(
            native_sequence,
            event.exchange_ns,
            event.price,
            event.quantity,
            Side.SELL if event.buyer_maker else Side.BUY,
            source_event_ref,
        )
        await self.job.observe_trade(
            event.key, trade, available_ns=event.available_ns, deadline_ns=deadline_ns
        )
        return self._completed(
            AppliedSimulationInput(
                event_order_key(event),
                "TRADE",
                event.available_ns,
                native_sequence,
                source_event_ref,
            )
        )
