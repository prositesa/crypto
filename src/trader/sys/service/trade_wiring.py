"""Actual audited Store ownership facts for E11 intake, never trading authority.

The native financial owner and the fixed Store query share their original FULL
writer. A result is one coherent past observation; Engine still needs its own
admission ordering/CAS, actual risk decision and reconciliation. Missing lineage,
clock/account freshness or a restored financial book raises instead of returning
an empty ownership map. No ID spelling is used as ownership evidence.
"""

from __future__ import annotations

from fractions import Fraction
from typing import TYPE_CHECKING

from trader.execution.intake import OccupiedInstruments
from trader.risk.durable_repository import DurableRiskRepository, native_method_matches
from trader.store.journal_db import key_text
from trader.store.repos.execution import IntentRepository, OwnershipSnapshot, intent_row
from trader.store.repos.native import intent_copy
from trader.store.repos.reservations import _row as reservation_row
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ClockOffsetState
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import AlgoState, OrderState, TradeState
from trader_domain.guard_wire import GateOrigin, WriteRequest
from trader_domain.guard_wire import decode as decode_write
from trader_domain.risk_book import BookTerms
from trader_domain.risk_intent import NEW_TRADE, IntentOrigin, TradeIntent, parse_intent_json
from trader_domain.risk_records import canonical_json
from trader_domain.risk_reservations import ReservationPhase
from trader_domain.risk_state import StateStatus
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from trader.store.repos.models import (
        AccountSnapshotRow,
        DispatchRow,
        OrderRow,
        PositionRow,
        RiskReservationRow,
        TradeIntentRow,
        TradeLegRow,
        TradeRow,
    )
    from trader_domain.contract_family import ContractVenue
    from trader_domain.risk_reservations import ReservationLedger
    from trader_domain.venues import VenueId


class OwnershipUnavailableError(ValueError):
    """A complete current native ownership observation cannot be established."""


def _require(*, value: bool, reason: str) -> None:
    if not value:
        raise OwnershipUnavailableError(reason)


def _present[T](value: T | None, reason: str) -> T:
    if value is None:
        raise OwnershipUnavailableError(reason)
    return value


def _key(
    row: OrderRow | PositionRow | TradeRow | TradeLegRow | RiskReservationRow | DispatchRow,
) -> InstrumentKey:
    key = InstrumentKey(row.venue, row.symbol)
    _require(value=row.venue_id is key.venue, reason="OWNERSHIP_LISTING_ACCOUNT_CHANGED")
    return key


def _intents(rows: tuple[TradeIntentRow, ...]) -> dict[str, TradeIntent]:
    result = {}
    for row in rows:
        intent = parse_intent_json(row.intent_json)
        _require(value=type(intent) is TradeIntent, reason="OWNERSHIP_NATIVE_INTENT_REQUIRED")
        expected = intent_row(intent, row.ts_utc_ns)
        ignored = {"state", "revision", "ts_utc_ns"}
        _require(
            value=row.model_dump(exclude=ignored) == expected.model_dump(exclude=ignored),
            reason="OWNERSHIP_INTENT_NATIVE_PROJECTION_CHANGED",
        )
        _require(value=row.intent_id not in result, reason="OWNERSHIP_INTENT_REPEATED")
        result[row.intent_id] = intent
    return result


def _add(
    owners: dict[InstrumentKey, IntentOrigin], key: InstrumentKey, origin: IntentOrigin
) -> None:
    previous = owners.get(key)
    _require(
        value=previous is None or previous is origin, reason="OWNERSHIP_CONFLICTING_NATIVE_ORIGINS"
    )
    owners[key] = origin


def _system_records(snapshot: OwnershipSnapshot) -> dict[str, DispatchRecord]:
    result = {}
    for row in snapshot.dispatches:
        record = DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
        _require(
            value=(
                key_text(record.key) == row.dk
                and record.key.intent_id == row.intent_id
                and record.scope.book is row.book
                and record.instrument == _key(row)
                and record.origin.value == row.origin
                and record.client_id == row.client_id
                and record.trade_id == row.trade_id
                and record.request_hash == row.request_hash
                and record.canonical_request.decode("ascii") == row.canonical_request
                and canonical_json(record.body()) == row.record_json
            ),
            reason="OWNERSHIP_DISPATCH_NATIVE_PROJECTION_CHANGED",
        )
        if record.origin is not GateOrigin.SYSTEM or record.client_id is None:
            continue
        wire = decode_write(WriteRequest, record.canonical_request)
        close = wire.params.get("closePosition")
        _require(
            value=(
                (record.reduce_only and wire.params.get("reduceOnly") == "true") or close == "true"
            )
            and record.trade_id is not None,
            reason="OWNERSHIP_SYSTEM_REDUCE_OR_PARENT_UNPROVEN",
        )
        _require(value=record.client_id not in result, reason="OWNERSHIP_SYSTEM_CLIENT_REPEATED")
        result[record.client_id] = record
    return result


def _provenance(
    snapshot: OwnershipSnapshot,
) -> tuple[
    dict[str, TradeIntent], dict[str, TradeRow], dict[str, IntentOrigin], dict[str, DispatchRecord]
]:
    intents = _intents(snapshot.intents)
    systems = _system_records(snapshot)
    orders = {row.client_id: row for row in snapshot.orders}
    trades = {row.trade_id: row for row in snapshot.trades}
    for row in snapshot.orders:
        _require(value=row.cum_qty >= 0, reason="OWNERSHIP_ORDER_QUANTITY_REFUSED")
        if row.origin == GateOrigin.SYSTEM.value:
            record = _present(systems.get(row.client_id), "OWNERSHIP_SYSTEM_JOURNAL_LINK_MISSING")
            _require(
                value=record.key.intent_id == row.intent_id and record.instrument == _key(row),
                reason="OWNERSHIP_SYSTEM_ORDER_CHANGED",
            )
            continue
        intent = _present(intents.get(row.intent_id), "OWNERSHIP_ORDER_INTENT_MISSING_OR_FOREIGN")
        _require(
            value=row.book is intent.book
            and _key(row) == intent.instrument_key
            and row.origin == intent.origin.value,
            reason="OWNERSHIP_ORDER_PROVENANCE_CHANGED",
        )

    lineage: dict[str, IntentOrigin] = {}
    for leg in snapshot.trade_legs:
        trade = _present(trades.get(leg.trade_id), "OWNERSHIP_TRADE_LEG_PARENT_MISSING_OR_FOREIGN")
        _require(value=_key(leg) == _key(trade), reason="OWNERSHIP_TRADE_LEG_LISTING_CHANGED")
        if leg.kind != "ENTRY":
            continue
        order = orders.get(leg.client_id) if leg.client_id is not None else None
        order = _present(order, "OWNERSHIP_ENTRY_LEG_ORDER_MISSING")
        _require(value=_key(order) == _key(trade), reason="OWNERSHIP_ENTRY_LEG_ORDER_CHANGED")
        _require(
            value=order.origin != GateOrigin.SYSTEM.value,
            reason="OWNERSHIP_SYSTEM_ENTRY_CANNOT_ESTABLISH_OWNER",
        )
        origin = _present(intents.get(order.intent_id), "OWNERSHIP_ENTRY_INTENT_MISSING").origin
        previous = lineage.get(trade.trade_id)
        _require(
            value=previous is None or previous is origin, reason="OWNERSHIP_TRADE_ORIGIN_CONFLICT"
        )
        lineage[trade.trade_id] = origin

    return intents, trades, lineage, systems


def _working(row: OrderRow) -> bool:
    normal_terminal = {
        OrderState.FILLED,
        OrderState.CANCELED,
        OrderState.EXPIRED,
        OrderState.REJECTED,
        OrderState.ABSENT,
    }
    algo_terminal = {AlgoState.FILLED, AlgoState.CANCELED, AlgoState.EXPIRED, AlgoState.REJECTED}
    if JournalOrderKind(row.kind) is JournalOrderKind.ORDER:
        return OrderState(row.state) not in normal_terminal
    if JournalOrderKind(row.kind) is JournalOrderKind.ALGO:
        return AlgoState(row.state) not in algo_terminal
    raise OwnershipUnavailableError("OWNERSHIP_UNKNOWN_ORDER_KIND")


def _intent_origin(
    intent: TradeIntent, trades: dict[str, TradeRow], lineage: dict[str, IntentOrigin]
) -> IntentOrigin:
    if intent.trade_ref == NEW_TRADE:
        return intent.origin
    parent = _present(trades.get(intent.trade_ref), "OWNERSHIP_NATIVE_TRADE_PROVENANCE_MISSING")
    owner = _present(lineage.get(intent.trade_ref), "OWNERSHIP_NATIVE_ORIGIN_MISSING")
    _require(
        value=_key(parent) == intent.instrument_key,
        reason="OWNERSHIP_NATIVE_TRADE_LISTING_CHANGED",
    )
    _require(value=intent.origin is owner, reason="OWNERSHIP_NATIVE_TRADE_OWNER_CONFLICT")
    return owner


def _order_origin(
    row: OrderRow,
    intents: dict[str, TradeIntent],
    trades: dict[str, TradeRow],
    lineage: dict[str, IntentOrigin],
    systems: dict[str, DispatchRecord],
) -> IntentOrigin:
    if row.origin != GateOrigin.SYSTEM.value:
        return _intent_origin(intents[row.intent_id], trades, lineage)
    record = systems[row.client_id]
    trade_id = _present(record.trade_id, "OWNERSHIP_SYSTEM_PARENT_UNPROVEN")
    parent = _present(trades.get(trade_id), "OWNERSHIP_SYSTEM_TRADE_MISSING")
    owner = _present(lineage.get(parent.trade_id), "OWNERSHIP_SYSTEM_OWNER_UNPROVEN")
    _require(value=_key(parent) == _key(row), reason="OWNERSHIP_SYSTEM_TRADE_LISTING_CHANGED")
    return owner


def _closed_trades(
    snapshot: OwnershipSnapshot, trades: dict[str, TradeRow], lineage: dict[str, IntentOrigin]
) -> dict[str, int]:
    """Keep the actual past flat proof after a later position replaces that row."""
    sequences = dict(snapshot.trade_sequences)
    _require(
        value=len(sequences) == len(snapshot.trade_sequences) and set(sequences) == set(trades),
        reason="OWNERSHIP_TRADE_AUDIT_INVENTORY_CHANGED",
    )
    current = {_key(row): row for row in snapshot.positions}
    result = {}
    for trade in snapshot.trades:
        if (
            TradeState(trade.state) is not TradeState.CLOSED
            or trade.opened_qty <= 0
            or trade.closed_qty != trade.opened_qty
            or trade.trade_id not in lineage
            or trade.closed_utc_ns is None
            or not trade.opened_utc_ns <= trade.closed_utc_ns <= snapshot.observed_utc_ns
        ):
            continue
        position = current.get(_key(trade))
        if position is None or position.ts_utc_ns > snapshot.observed_utc_ns:
            continue  # A missing current row is never evidence of a flat listing.
        entry_units = sum(
            (
                Fraction(leg.qty)
                for leg in snapshot.trade_legs
                if leg.trade_id == trade.trade_id and leg.kind == "ENTRY"
            ),
            Fraction(0),
        )
        if entry_units <= 0 or entry_units > Fraction(trade.opened_qty):
            continue
        witnessed = [
            observed.audit_sequence
            for observed in snapshot.position_history
            if _key(observed.row) == _key(trade)
            and observed.row.family is trade.family
            and observed.row.margin_asset == trade.margin_asset
            and observed.row.signed_qty == 0
            and observed.audit_sequence > sequences[trade.trade_id]
            and trade.closed_utc_ns <= observed.row.ts_utc_ns <= snapshot.observed_utc_ns
        ]
        if witnessed:
            result[trade.trade_id] = max(witnessed)
    return result


def _closed_orders(
    snapshot: OwnershipSnapshot,
    intents: dict[str, TradeIntent],
    systems: dict[str, DispatchRecord],
    closed: dict[str, int],
) -> set[str]:
    current_sequences = dict(snapshot.order_sequences)
    sequences = dict(snapshot.order_economic_sequences)
    _require(
        value=len(sequences) == len(snapshot.order_economic_sequences)
        and len(current_sequences) == len(snapshot.order_sequences)
        and set(sequences) == set(current_sequences) == {row.client_id for row in snapshot.orders}
        and all(1 <= sequence <= current_sequences[key] for key, sequence in sequences.items()),
        reason="OWNERSHIP_ORDER_AUDIT_INVENTORY_CHANGED",
    )
    result = set()
    for row in snapshot.orders:
        if _working(row) or row.cum_qty <= 0:
            continue
        if row.origin == GateOrigin.SYSTEM.value:
            parent = systems[row.client_id].trade_id
            parents = set() if parent is None else {parent}
        elif intents[row.intent_id].trade_ref != NEW_TRADE:
            parents = {intents[row.intent_id].trade_ref}
        else:
            legs = [leg for leg in snapshot.trade_legs if leg.client_id == row.client_id]
            if (
                not legs
                or any(leg.kind != "ENTRY" or leg.qty <= 0 for leg in legs)
                or sum((Fraction(leg.qty) for leg in legs), Fraction(0)) != Fraction(row.cum_qty)
            ):
                continue
            parents = {leg.trade_id for leg in legs}
        if parents and all(closed.get(parent, 0) > sequences[row.client_id] for parent in parents):
            result.add(row.client_id)
    return result


def _owners(
    snapshot: OwnershipSnapshot, ledger: ReservationLedger, subject: InstrumentKey
) -> OccupiedInstruments:
    intents, trades, lineage, systems = _provenance(snapshot)
    closed_trades = _closed_trades(snapshot, trades, lineage)
    closed_orders = _closed_orders(snapshot, intents, systems, closed_trades)
    orders = {row.client_id: row for row in snapshot.orders}

    owners: dict[InstrumentKey, IntentOrigin] = {}
    native_items = {item.spec.original.reservation_id: item for item in ledger.items}
    _require(
        value=set(native_items) == {row.reservation_id for row in snapshot.reservations},
        reason="OWNERSHIP_MATERIALIZED_LEDGER_INVENTORY_CHANGED",
    )
    for reservation in snapshot.reservations:
        item = native_items[reservation.reservation_id]
        _require(
            value=reservation
            == reservation_row(item, ledger.revision, reservation.revision, reservation.ts_utc_ns),
            reason="OWNERSHIP_MATERIALIZED_RESERVATION_CHANGED",
        )
        original = item.spec.original
        intent = intents.get(original.intent_id)
        _require(
            value=intent is not None
            and intent.book is ledger.book
            and intent.instrument_key == original.key,
            reason="OWNERSHIP_RESERVATION_INTENT_MISSING_OR_FOREIGN",
        )
        intent = _present(intent, "OWNERSHIP_NATIVE_INTENT_MISSING")
        # Only a fully terminal, conflict-free historical fill can use the later
        # audited close/flat proof. The native ledger/tombstone is never changed.
        bound = orders.get(item.binding.client_order_id) if item.binding is not None else None
        historical = (
            item.phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION
            and not item.conflicts
            and item.unfilled_units == 0
            and bound is not None
            and bound.client_id in closed_orders
            and bound.reservation_id == original.reservation_id
            and Fraction(bound.cum_qty) == item.known_filled_units
        )
        if (item.retained_units > 0 or item.known_filled_units > 0) and not historical:
            _add(owners, original.key, _intent_origin(intent, trades, lineage))

    for row in snapshot.orders:
        if _working(row) or (row.cum_qty > 0 and row.client_id not in closed_orders):
            _add(owners, _key(row), _order_origin(row, intents, trades, lineage, systems))

    for trade in snapshot.trades:
        state = TradeState(trade.state)
        _require(
            value=0 <= trade.closed_qty <= trade.opened_qty,
            reason="OWNERSHIP_TRADE_QUANTITY_REFUSED",
        )
        if (
            state is not TradeState.CLOSED
            or trade.closed_qty < trade.opened_qty
            or trade.trade_id not in closed_trades
        ):
            owner = lineage.get(trade.trade_id)
            _require(value=owner is not None, reason="OWNERSHIP_OPEN_TRADE_ORIGIN_MISSING")
            owner = _present(owner, "OWNERSHIP_NATIVE_ORIGIN_MISSING")
            _add(owners, _key(trade), owner)
    for position in snapshot.positions:
        if position.owned_trade_id is not None:
            position_trade = trades.get(position.owned_trade_id)
            _require(
                value=position_trade is not None and _key(position_trade) == _key(position),
                reason="OWNERSHIP_POSITION_TRADE_MISSING_OR_FOREIGN",
            )
        if position.signed_qty != 0:
            owner = lineage.get(position.owned_trade_id) if position.owned_trade_id else None
            if position.owned_trade_id is None and _key(position) != subject:
                # D3/N11: a foreign position (no own trade lineage) on another instrument is
                # Recon's to record; it neither blocks this intent nor gains an owner here.
                continue
            _require(value=owner is not None, reason="OWNERSHIP_POSITION_ORIGIN_MISSING")
            owner = _present(owner, "OWNERSHIP_NATIVE_ORIGIN_MISSING")
            _add(owners, _key(position), owner)
    return OccupiedInstruments(owners)


class StoreOccupiedInstruments:
    """The same native financial writer supplies actual book-scoped ownership facts."""

    def __init__(
        self, intents: IntentRepository, financial: DurableRiskPublication, *, book_terms: BookTerms
    ) -> None:
        if (
            type(intents) is not IntentRepository
            or type(financial) is not DurableRiskPublication
            or type(financial.repository) is not DurableRiskRepository
            or type(book_terms) is not BookTerms
            or type(book_terms.max_account_age_ns) is not int
            or book_terms.max_account_age_ns < 0
        ):
            raise TypeError("actual native ownership collaborators and BookTerms required")
        self._intents = intents
        self._financial = financial
        self._repository = financial.repository
        self._store = self._repository._store  # noqa: SLF001 - fixed native owner binding
        self._writer = self._store._writer  # noqa: SLF001 - original writer identity
        self._clock = self._repository.clock_source()
        self._capture = self._clock.capture
        self._capture_function = type(self._clock).capture
        self._owned_clock = self._clock._clock  # noqa: SLF001 - fixed native clock port
        self._query = intents.ownership_snapshot
        self._query_function = IntentRepository.ownership_snapshot
        self._max_age_ns = book_terms.max_account_age_ns
        self._check()

    def _check(self) -> None:
        if (
            self._financial.repository is not self._repository
            or self._repository._store is not self._store  # noqa: SLF001 - native owner binding
            or self._store._writer is not self._writer  # noqa: SLF001 - original writer identity
            or self._intents.owner is not self._writer
            or self._repository.clock_source() is not self._clock
            or not native_method_matches(
                self._intents.ownership_snapshot, self._intents, self._query_function
            )
            or self._clock._clock is not self._owned_clock  # noqa: SLF001 - original clock identity
            or not native_method_matches(self._clock.capture, self._clock, self._capture_function)
        ):
            raise OwnershipUnavailableError("OWNERSHIP_ORIGINAL_NATIVE_OWNER_CHANGED")
        self._store._check()  # noqa: SLF001 - original FULL Store verification

    def occupied(self, intent: TradeIntent) -> OccupiedInstruments:
        intent = intent_copy(intent)
        self._check()
        captured = self._capture()
        with self._repository._publication:  # noqa: SLF001 - native publication/read lock order
            self._check()
            root = self._repository._root  # noqa: SLF001 - same coherent native root
            book = root.books.get(intent.book)
            _require(value=book is not None, reason="OWNERSHIP_DURABLE_BOOK_UNAVAILABLE")
            book = _present(book, "OWNERSHIP_DURABLE_BOOK_UNAVAILABLE")
            _require(
                value=root.clock.snapshot == captured.snapshot
                and captured.source is intent.instrument_key.venue,
                reason="OWNERSHIP_CLOCK_SOURCE_CHANGED_OR_FOREIGN",
            )
            expected = self._repository._digest  # noqa: SLF001 - bounded identity of this same root
            rows = self._query(intent.book, expected)
            _require(
                value=type(rows) is OwnershipSnapshot,
                reason="OWNERSHIP_NATIVE_OBSERVATION_REQUIRED",
            )
            self._check()
            _require(
                value=self._repository._root is root  # noqa: SLF001 - same native predecessor
                and rows.book is intent.book
                and rows.publication.sha256 == expected,
                reason="OWNERSHIP_OBSERVATION_PREDECESSOR_CHANGED",
            )
            monotonic = self._owned_clock.monotonic_ns()
            now = self._owned_clock.now_utc_ns()
            _require(
                value=type(now) is int and 0 <= now - rows.observed_utc_ns <= self._max_age_ns,
                reason="OWNERSHIP_OBSERVATION_CLOCK_OR_AGE_CHANGED",
            )
            estimate = captured.snapshot.project(host_utc_ns=now, monotonic_ns=monotonic).estimate
            _require(
                value=estimate.state is not ClockOffsetState.NO_TRADE
                and estimate.samples_usable > 0,
                reason="OWNERSHIP_CURRENT_CLOCK_UNAVAILABLE",
            )
            _require(
                value=bool(book.states)
                and all(
                    state.book is intent.book
                    and state.durable
                    and state.status is StateStatus.RESTORED
                    and 0 <= now - state.last_observed_ns <= self._max_age_ns
                    for state in book.states
                ),
                reason="OWNERSHIP_NATIVE_ACCOUNT_UNRESTORED_OR_STALE",
            )
            covered = {state.scope.venue for state in book.states if state.scope.venue is not None}
            _require(
                value=intent.instrument_key.venue in covered,
                reason="OWNERSHIP_ACCOUNT_SCOPE_UNAVAILABLE",
            )
            latest: dict[tuple[VenueId, ContractVenue, str], AccountSnapshotRow] = {}
            for row in rows.accounts:
                key = (row.venue_id, row.venue, row.margin_asset)
                prior = latest.get(key)
                if prior is None or row.ts_utc_ns > prior.ts_utc_ns:
                    latest[key] = row
                elif row.ts_utc_ns == prior.ts_utc_ns:
                    ignored = {"snapshot_id"}
                    _require(
                        value=row.model_dump(exclude=ignored) == prior.model_dump(exclude=ignored),
                        reason="OWNERSHIP_AMBIGUOUS_ACCOUNT_OBSERVATION",
                    )
            _require(
                value=set(covered) <= {row.venue_id for row in latest.values()}
                and all(0 <= now - row.ts_utc_ns <= self._max_age_ns for row in latest.values()),
                reason="OWNERSHIP_ACCOUNT_OBSERVATION_MISSING_OR_STALE",
            )
            result = _owners(rows, book.ledger, intent.instrument_key)
            _require(
                value={key.venue for key in result.owners} <= covered,
                reason="OWNERSHIP_EXPOSURE_ACCOUNT_SCOPE_UNAVAILABLE",
            )
            return result
