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
    )
    return VenueCore.restore_snapshot(
        snapshot,
        clock,
        initial_wallet=initial_wallet,
        initial_collateral=initial_collateral,
        initial_leverage=initial_leverage,
    )


def apply_observation(core: VenueCore, frame: MarketFrame, *, new_book: bool) -> None:
    """A mark-only publication cannot replenish the last book's consumed budget."""
    if new_book:
        core.observe(frame)
        return
    core.observe_mark(frame)


# Defining completion for the finite MARKET clock DATA constructor/readers.
# It issues no time, Source, Task, send or financial authority.
from collections.abc import Callable as _ClockCallable  # noqa: E402 -- defining EOF only
from types import FunctionType as _ClockFunction  # noqa: E402 -- defining EOF only


def _complete_native_paper_operation_clock() -> tuple[
    object, _ClockCallable[[object], type[PaperOperationClock]], tuple[object, ...]
]:
    namespace = globals()
    kind = PaperOperationClock
    mro = kind.__mro__
    layout = tuple((base, tuple(vars(base).items())) for base in mro)

    def original_function(name: str) -> _ClockFunction:
        value: object = vars(kind).get(name)
        if type(value) is not _ClockFunction:
            raise ValueError("PAPER_MARKET_ORIGINAL_CLOCK_DEFINITION_REQUIRED")
        return value

    methods = tuple(
        (name, fn, fn.__code__, fn.__globals__)
        for name in ("__init__", "now_utc_ns", "monotonic_ns", "now_utc")
        for fn in (original_function(name),)
    )
    access = tuple(
        (base, name, vars(base).get(name))
        for base in mro
        for name in ("__getattribute__", "__getattr__", "__setattr__", "__delattr__", "__new__")
    )
    issued = object()
    role_box: list[tuple[object, ...]] = []

    def require(candidate: object) -> type[PaperOperationClock]:
        if candidate is not issued:
            raise ValueError("PAPER_MARKET_UNISSUED_CLOCK_DEFINITION")
        if (
            namespace.get("_NATIVE_PAPER_OPERATION_CLOCK_COMPLETION") is not issued
            or namespace.get("_NATIVE_PAPER_OPERATION_CLOCK_ROLE") is not role_box[0]
            or namespace.get("_require_native_paper_operation_clock") is not require
            or namespace.get("PaperOperationClock") is not kind
            or kind.__mro__ != mro
            or any(
                len(vars(base)) != len(original)
                or any(vars(base).get(name) is not value for name, value in original)
                for base, original in layout
            )
            or any(vars(base).get(name) is not value for base, name, value in access)
            or any(
                vars(kind).get(name) is not fn
                or fn.__code__ is not code
                or fn.__globals__ is not module_globals
                for name, fn, code, module_globals in methods
            )
        ):
            raise ValueError("PAPER_MARKET_ORIGINAL_CLOCK_DEFINITION_REQUIRED")
        return kind

    role = (
        require,
        require.__code__,
        require.__globals__,
        require.__closure__,
        tuple(cell.cell_contents for cell in require.__closure__ or ()),
    )
    role_box.append(role)
    return issued, require, role


(
    _NATIVE_PAPER_OPERATION_CLOCK_COMPLETION,
    _require_native_paper_operation_clock,
    _NATIVE_PAPER_OPERATION_CLOCK_ROLE,
) = _complete_native_paper_operation_clock()
del _complete_native_paper_operation_clock
