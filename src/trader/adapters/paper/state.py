"""Complete typed Core codec/candidate state; never serialize a clock or authority.

The fixed Core54f record ABI is explicit here. Decoding validates fresh typed
records, every linkage and the canonical round-trip; no cached-instance waiver.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from trader_domain.clock import Clock
from trader_domain.exchange_models import Side
from trader_domain.paper_ports import PaperBudget, PaperEngineRecord
from trader_domain.venue_core import CoreSnapshot, MarketFrame, VenueCore
from trader_domain.venue_profile import VenueProfile


class PaperOperationClock:
    """One captured operation instant, not an estimate or host-time fallback."""

    def __init__(self, utc_ns: int, mono_ns: int) -> None:
        if type(utc_ns) is not int or utc_ns < 0 or type(mono_ns) is not int or mono_ns < 0:
            raise ValueError("native captured clock readings required")
        self.utc_ns, self.mono_ns = utc_ns, mono_ns

    def now_utc_ns(self) -> int:
        return self.utc_ns

    def monotonic_ns(self) -> int:
        return self.mono_ns

    def now_utc(self) -> datetime:
        return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(
            seconds=self.utc_ns // 1_000_000_000,
            microseconds=(self.utc_ns % 1_000_000_000) // 1000,
        )


def capture_engine(
    core: VenueCore,
    *,
    book_update_id: int | None,
    mark_event_ms: int | None,
    captured_utc_ns: int,
    contract_event_ms: int | None = None,
) -> PaperEngineRecord:
    if type(core) is not VenueCore:
        raise TypeError("exact shared VenueCore required")
    snapshot = core.export_state()
    return PaperEngineRecord(
        profile=snapshot.profile,
        wallet=snapshot.wallet,
        collateral=snapshot.collateral,
        leverage=snapshot.leverage,
        quantity=snapshot.quantity,
        entry_price=snapshot.entry_price,
        frame=snapshot.frame,
        orders=snapshot.orders,
        algos=snapshot.algos,
        fills=snapshot.fills,
        income=snapshot.income,
        budget=tuple(
            PaperBudget(side="BUY" if side is Side.BUY else "SELL", price=price, quantity=quantity)
            for side, price, quantity in snapshot.budget
        ),
        funding_ids=snapshot.funding_ids,
        serial=snapshot.serial,
        last_time_ns=snapshot.last_time_ns,
        captured_utc_ns=captured_utc_ns,
        book_update_id=book_update_id,
        mark_event_ms=mark_event_ms,
        contract_event_ms=contract_event_ms,
        native_allocation=snapshot.native_allocation,
        maker_queues=snapshot.maker_queues,
        fill_audits=snapshot.fill_audits,
        book_sequence=snapshot.book_sequence,
        trade_sequence=snapshot.trade_sequence,
    )


def restore_engine(
    record: PaperEngineRecord,
    clock: Clock,
    configured_profile: VenueProfile,
    *,
    initial_wallet: Decimal,
    initial_collateral: Decimal,
    initial_leverage: int,
) -> VenueCore:
    if type(record) is not PaperEngineRecord or type(configured_profile) is not VenueProfile:
        raise TypeError("exact decoded engine/profile required")
    # The only changing profile input is the explicitly measured wire latency.
    original = configured_profile.model_dump(mode="python", warnings="error")
    stored = record.profile.model_dump(mode="python", warnings="error")
    original.pop("latency_ns")
    stored.pop("latency_ns")
    if original != stored or clock.now_utc_ns() < record.last_time_ns:
        raise ValueError("profile changed or current captured time precedes state")
    snapshot = CoreSnapshot(
        record.profile,
        record.wallet,
        record.collateral,
        record.leverage,
        record.quantity,
        record.entry_price,
        record.frame,
        record.orders,
        record.algos,
        record.fills,
        record.income,
        tuple((Side(row.side), row.price, row.quantity) for row in record.budget),
        record.funding_ids,
        record.serial,
        record.last_time_ns,
        record.native_allocation,
        record.maker_queues,
        record.fill_audits,
        record.book_sequence,
        record.trade_sequence,
    )
    return VenueCore.restore_snapshot(
        snapshot,
        clock,
        initial_wallet=initial_wallet,
        initial_collateral=initial_collateral,
        initial_leverage=initial_leverage,
    )


def apply_observation(
    core: VenueCore, frame: MarketFrame, *, new_book: bool, book_sequence: int | None = None
) -> None:
    """A mark-only publication cannot replenish the last book's consumed budget."""
    if new_book:
        core.observe(frame, book_sequence=book_sequence)
        return
    core.observe_mark(frame)
