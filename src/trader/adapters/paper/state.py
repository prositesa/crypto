"""Complete typed Core codec/candidate state; never serialize a clock or authority.

The fixed Core54f record ABI is explicit here. Decoding validates fresh typed
records, every linkage and the canonical round-trip; no cached-instance waiver.
"""
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel

from trader_domain.canonical_json import loads_strict
from trader_domain.clock import Clock
from trader_domain.exchange_models import Side
from trader_domain.paper_ports import PaperBudget, PaperEngineRecord, PaperState, PaperTransition
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.venue_core import MarketFrame, VenueCore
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


def _canonical_model(value: BaseModel) -> bytes:
    # Concrete model serializers retain native Decimal/Fraction semantics.
    raw = value.model_dump_json(warnings="error").encode("utf-8")
    return canonical_json(plain_object(loads_strict(raw))).encode("ascii")


def encode_state(value: PaperState) -> bytes:
    if type(value) is not PaperState:
        raise TypeError("exact PaperState required")
    raw = _canonical_model(value)
    fresh = PaperState.model_validate_json(raw, strict=True)
    if _canonical_model(fresh) != raw:
        raise ValueError("state is not a lossless native canonical record")
    return raw


def decode_state(raw: bytes) -> PaperState:
    if type(raw) is not bytes or canonical_json(plain_object(loads_strict(raw))).encode("ascii") != raw:
        raise ValueError("canonical state bytes required")
    value = PaperState.model_validate_json(raw, strict=True)
    if _canonical_model(value) != raw:
        raise ValueError("noncanonical, missing or discarded state field")
    return value


def encode_transition(value: PaperTransition) -> bytes:
    if type(value) is not PaperTransition:
        raise TypeError("exact PaperTransition required")
    raw = _canonical_model(value)
    fresh = PaperTransition.model_validate_json(raw, strict=True)
    if _canonical_model(fresh) != raw:
        raise ValueError("transition is not a complete native canonical record")
    return raw


def decode_transition(raw: bytes) -> PaperTransition:
    if type(raw) is not bytes or canonical_json(plain_object(loads_strict(raw))).encode("ascii") != raw:
        raise ValueError("canonical transition bytes required")
    value = PaperTransition.model_validate_json(raw, strict=True)
    if _canonical_model(value) != raw:
        raise ValueError("noncanonical, missing or discarded transition field")
    return value


def capture_engine(
    core: VenueCore, *, book_update_id: int | None, mark_event_ms: int | None,
    captured_utc_ns: int,
) -> PaperEngineRecord:
    if type(core) is not VenueCore:
        raise TypeError("exact shared VenueCore required")
    return PaperEngineRecord(
        profile=core.profile, wallet=core.wallet, collateral=core.collateral,
        leverage=core.leverage, quantity=core.quantity, entry_price=core.entry_price,
        frame=core.frame, orders=tuple(core.orders.values()), algos=tuple(core.algos.values()),
        fills=tuple(core.fills), income=tuple(core.income),
        budget=tuple(PaperBudget(side=side.value, price=price, quantity=quantity)
                     for (side, price), quantity in sorted(core._budget.items(), key=lambda x: (x[0][0].value, x[0][1]))),
        funding_ids=tuple(sorted(core._funding_ids)), serial=core._serial,
        last_time_ns=core._last_time, captured_utc_ns=captured_utc_ns,
        book_update_id=book_update_id, mark_event_ms=mark_event_ms,
    )


def restore_engine(
    record: PaperEngineRecord, clock: Clock, configured_profile: VenueProfile, *,
    initial_wallet: Decimal, initial_collateral: Decimal, initial_leverage: int,
) -> VenueCore:
    if type(record) is not PaperEngineRecord or type(configured_profile) is not VenueProfile:
        raise TypeError("exact decoded engine/profile required")
    # The only changing profile input is the explicitly measured wire latency.
    original = configured_profile.model_dump(mode="python", warnings="error")
    stored = record.profile.model_dump(mode="python", warnings="error")
    original.pop("latency_ns"); stored.pop("latency_ns")
    if original != stored or clock.now_utc_ns() < record.last_time_ns:
        raise ValueError("profile changed or current captured time precedes state")
    core = VenueCore(record.profile, clock, wallet=initial_wallet,
                     isolated_collateral=initial_collateral, leverage=initial_leverage)
    core.wallet, core.collateral = record.wallet, record.collateral
    core.quantity, core.entry_price = record.quantity, record.entry_price
    core.leverage, core.frame = record.leverage, record.frame
    core.orders = {row.order_id: row for row in record.orders}
    core.algos = {row.algo_id: row for row in record.algos}
    core.fills, core.income = list(record.fills), list(record.income)
    core._budget = {(Side(row.side), row.price): row.quantity for row in record.budget}
    core._funding_ids = set(record.funding_ids)
    core._serial, core._last_time = record.serial, record.last_time_ns
    return core


def apply_observation(core: VenueCore, frame: MarketFrame, *, new_book: bool) -> None:
    """A mark-only publication cannot replenish the last book's consumed budget."""
    if new_book:
        core.observe(frame)
        return
    previous = core.frame
    if previous is None or frame.bids != previous.bids or frame.asks != previous.asks or frame.sequence <= previous.sequence or frame.utc_ns != core.clock.now_utc_ns():
        raise ValueError("mark-only observation changed book or chronology")
    core.frame = frame
    # Same shared implementation/order as Core.observe; only budget reset omitted.
    core._check_liquidation()
    core._triggers()
    core.advance()
