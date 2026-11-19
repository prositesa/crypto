"""Legacy whole-pass association, not corrected judgment time or source authority.

The real publisher and captured listing produce the positive graphs. Forgery cases change
those detached originals only after construction, so constructor repair cannot hide the
new copy boundary. No test promises transactional hysteresis or cross-thread ownership.
"""

import sys
from dataclasses import fields, replace
from decimal import Decimal
from types import CodeType
from typing import Any

import pytest

import trader.marketdata.publisher as publisher_module
from tests.unit.marketdata.support import estimate, make_settings
from tests.unit.marketdata.test_publisher import (
    BTC,
    ETH,
    PUBLIC,
    SETTLING,
    TRADING,
    World,
    make_world,
    silent_world,
)
from trader.marketdata.state import MarketViewImpl
from trader_domain import quality_publication
from trader_domain.clock import NS_PER_MS, NS_PER_S, ClockOffsetState, OffsetEstimate, OffsetReason
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import Listing
from trader_domain.market_quality import (
    Admission,
    GlobalVerdict,
    InputVerdict,
    Reason,
    SymbolVerdict,
    aggregate_global,
    aggregate_symbol,
)
from trader_domain.quality_publication import (
    LegacyQualityTime,
    QualityPassPublication,
    QualityPassRow,
    QualityPublicationStatus,
)


def _published() -> tuple[World, QualityPassPublication]:
    world = make_world()
    world.healthy()
    world.pass_()
    result = world.store.capture_quality_pass()
    assert result is not None
    return world, result


def _named(publication: QualityPassPublication, symbol: str = BTC) -> QualityPassRow:
    return next(row for row in publication.rows if row.snapshot.record.symbol == symbol)


def _listing(world: World, venue: ContractVenue = ContractVenue.USD_M) -> Listing:
    return Listing(
        venue=venue,
        records=tuple(s.record for s in world.store.snapshots() if s.record.venue is venue),
        fetched_utc_ns=world.clock.now_utc_ns(),
    )


def _legacy(world: World) -> tuple[tuple[SymbolVerdict | None, ...], GlobalVerdict | None]:
    return (
        tuple(world.store.stored_verdict(symbol) for symbol in (*TRADING, SETTLING)),
        world.store.stored_global_verdict(),
    )


def _fail(*args: object, **kwargs: object) -> Any:
    del args, kwargs
    raise AssertionError("a captured publication must not read the clock or re-evaluate")


def test_actual_pass_retains_every_original_row_and_actual_aggregate_operands(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = make_world()
    world.healthy()
    originals = world.store.snapshots()
    actual_symbol = aggregate_symbol
    actual_global = aggregate_global
    symbol_calls: list[tuple[str, SymbolVerdict]] = []
    global_operands: list[tuple[SymbolVerdict, ...]] = []
    actual_breadth = world.publisher._breadth

    def symbol_call(*args: Any, **kwargs: Any) -> SymbolVerdict:
        result = actual_symbol(*args, **kwargs)
        symbol_calls.append((args[0].symbol, result))
        return result

    def breadth_call(rows: Any) -> InputVerdict:
        global_operands.append(tuple(rows))
        return actual_breadth(rows)

    globals_seen: list[GlobalVerdict] = []

    def global_call(*args: Any, **kwargs: Any) -> GlobalVerdict:
        result = actual_global(*args, **kwargs)
        globals_seen.append(result)
        return result

    monkeypatch.setattr(publisher_module, "aggregate_symbol", symbol_call)
    monkeypatch.setattr(publisher_module, "aggregate_global", global_call)
    monkeypatch.setattr(world.publisher, "_breadth", breadth_call)
    result = world.pass_()
    publication = world.store.capture_quality_pass()
    assert publication is not None
    assert tuple(row.snapshot for row in publication.rows) == originals
    assert len(publication.rows) == len(TRADING) + 1
    assert tuple(row.provisional for row in publication.rows) == global_operands[0]
    assert publication.global_verdict == globals_seen[0] == result.global_verdict
    count = len(originals)
    assert tuple(row.provisional for row in publication.rows) == tuple(
        item for _, item in symbol_calls[:count]
    )
    assert tuple(row.final for row in publication.rows) == tuple(
        item for _, item in symbol_calls[count:]
    )
    assert dict(result.verdicts) == {
        row.snapshot.record.symbol: row.final for row in publication.rows if not row.final.excluded
    }
    excluded = _named(publication, SETTLING)
    assert excluded.admission is Admission.EXCLUDED
    assert excluded.final.excluded
    assert excluded.provisional.excluded
    assert not excluded.provisional.provisional
    assert world.store.stored_verdict(SETTLING) is None
    assert publication.time.evaluation_mono_ns == result.as_of_mono_ns
    assert publication.time.judgment_utc_ns is None


def test_actual_listing_unknown_is_retained_without_fabricated_optional_requirements() -> None:
    world = make_world()
    world.healthy()
    world.advance(3 * make_settings().exchange_info_refresh_s + 1)
    world.live()
    world.global_samples()
    result = world.pass_()
    publication = world.store.capture_quality_pass()
    assert publication is not None
    unknown = tuple(row for row in publication.rows if row.admission is Admission.LISTING_UNKNOWN)
    assert len(unknown) == len(TRADING) + 1
    assert result.listing_unknown == len(unknown)
    for row in unknown:
        assert not row.final.excluded
        assert not row.final.gate_open
        assert not row.final.book_judged
        assert row.final == result.verdicts[row.snapshot.record.symbol]
    assert _named(publication, SETTLING).admission is Admission.LISTING_UNKNOWN
    assert not _named(publication, SETTLING).final.excluded


@pytest.mark.parametrize(
    ("host", "offset", "expected"),
    [(1_999_999, 1, 1), (2_000_001, -1, 1), (1_999_999, -1_000_001, -1)],
)
def test_legacy_time_keeps_exact_signed_split_floor_not_new_corrected_arithmetic(
    host: int, offset: int, expected: int
) -> None:
    supplied = replace(estimate(), offset_ns=offset)
    time = LegacyQualityTime(
        evaluation_mono_ns=17,
        later_host_utc_ns=host,
        estimate=supplied,
        exchange_now_ms=expected,
        present_ms=expected,
    )
    assert expected == host // NS_PER_MS + offset // NS_PER_MS
    assert expected != (host + offset) // NS_PER_MS
    assert time.judgment_utc_ns is None
    assert time.estimate == supplied
    assert time.estimate is not supplied


@pytest.mark.parametrize("mode", ["missing", "no-sample", "uncertain", "alarm"])
def test_legacy_signing_usable_alarm_is_not_an_entry_health_claim(mode: str) -> None:
    supplied = {
        "missing": None,
        "no-sample": estimate(usable=False),
        "uncertain": estimate(offset_ms=2, too_uncertain=True),
        "alarm": replace(
            estimate(offset_ms=2),
            state=ClockOffsetState.NO_TRADE,
            reasons=(OffsetReason.OFFSET_ALARM,),
        ),
    }[mode]
    expected = 12 if mode == "alarm" else None
    time = LegacyQualityTime(
        evaluation_mono_ns=23,
        later_host_utc_ns=10_999_999,
        estimate=supplied,
        exchange_now_ms=expected,
        present_ms=10 if expected is None else expected,
    )
    assert time.exchange_now_ms == expected
    assert time.judgment_utc_ns is None
    if mode == "alarm":
        assert time.estimate is not None
        assert time.estimate.state is ClockOffsetState.NO_TRADE


def test_actual_publisher_retains_original_m0_and_later_u_without_extra_observations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = make_world()
    world.healthy()
    calls: list[str] = []
    m0 = world.now
    u = world.clock.now_utc_ns() + 2_000_000_001
    supplied = replace(estimate(), offset_ns=-1)

    class ReadSpy:
        def monotonic_ns(self) -> int:
            calls.append("M0")
            return m0

        def now_utc_ns(self) -> int:
            calls.append("U")
            return u

    def current_estimate() -> OffsetEstimate:
        calls.append("estimate")
        world.clock.advance_ns(NS_PER_S)
        return supplied

    monkeypatch.setattr(world.publisher, "_clock", ReadSpy())
    monkeypatch.setattr(world.publisher, "_estimate", current_estimate)
    world.pass_()
    publication = world.store.capture_quality_pass()
    assert publication is not None
    assert calls == ["M0", "estimate", "U"]
    assert publication.time.evaluation_mono_ns == m0
    assert publication.time.later_host_utc_ns == u
    assert publication.time.exchange_now_ms == u // NS_PER_MS - 1
    assert publication.time.judgment_utc_ns is None
    assert publication.global_verdict.clock_state is supplied.state
    assert all(row.final.as_of_mono_ns == m0 for row in publication.rows)
    with pytest.raises(TypeError):
        LegacyQualityTime(**vars_for_time(publication.time), judgment_utc_ns=u)  # type: ignore[call-arg]


def vars_for_time(time: LegacyQualityTime) -> dict[str, Any]:
    return {field.name: getattr(time, field.name) for field in fields(time)}


def test_capture_does_not_read_clock_renew_age_or_synthesize_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = make_world()
    view = MarketViewImpl(world.store, world.clock, verdict_max_age_ns=NS_PER_S)
    assert world.store.capture_quality_pass() is None
    world.healthy()
    world.pass_()
    original = world.store.capture_quality_pass()
    assert original is not None
    world.advance(2)
    unknown = view.verdict(BTC)
    assert not unknown.gate_open
    assert unknown.as_of_mono_ns > original.time.evaluation_mono_ns
    monkeypatch.setattr(world.clock, "monotonic_ns", _fail)
    monkeypatch.setattr(world.clock, "now_utc_ns", _fail)
    monkeypatch.setattr(publisher_module, "aggregate_symbol", _fail)
    monkeypatch.setattr(publisher_module, "aggregate_global", _fail)
    assert world.store.capture_quality_pass() == original


def test_only_judgment_verdict_times_are_m0_older_since_and_nullable_receipts_survive() -> None:
    world, first = _published()
    world.advance(1)
    world.live()
    world.global_samples()
    world.pass_()
    second = world.store.capture_quality_pass()
    assert second is not None
    later = second.time.evaluation_mono_ns
    row = _named(second)
    assert row.snapshot.top_received_mono_ns == first.time.evaluation_mono_ns < later
    assert row.snapshot.session is None
    assert row.snapshot.session_received_mono_ns is None
    assert any(item.since_mono_ns is not None and item.since_mono_ns < later for item in row.inputs)
    assert row.provisional.as_of_mono_ns == row.final.as_of_mono_ns == later
    assert second.global_verdict.as_of_mono_ns == later


def test_normal_market_tick_preserves_original_capture_instead_of_backfilling() -> None:
    world, original = _published()
    before = _named(original).snapshot
    world.advance(1)
    world.top(BTC, 101, shift_ticks=1)
    world.mark(BTC)
    assert world.store.snapshot(BTC) != before
    assert world.store.capture_quality_pass() == original


@pytest.mark.parametrize("kind", ["complete", "partial", "unknown"])
def test_direct_legacy_publication_never_creates_complete_association(kind: str) -> None:
    world, original = _published()
    values = {row.final.symbol: row.final for row in original.rows if not row.final.excluded}
    if kind == "partial":
        values = {BTC: values[BTC]}
    elif kind == "unknown":
        values = {"ZZZUSDT": replace(values[BTC], symbol="ZZZUSDT")}
    world.store.publish_verdicts(values, original.global_verdict)
    assert world.store.capture_quality_pass() is None
    for symbol, value in values.items():
        assert world.store.stored_verdict(symbol) == value
    assert world.store.stored_global_verdict() == original.global_verdict


def test_invalid_direct_legacy_key_preserves_current_whole_publication() -> None:
    world, original = _published()
    before = _legacy(world)
    with pytest.raises(ValueError, match="symbol"):
        world.store.publish_verdicts({ETH: _named(original).final}, original.global_verdict)
    assert world.store.capture_quality_pass() == original
    assert _legacy(world) == before


def test_equal_listing_refresh_retains_original_time_and_complete_rows() -> None:
    world, original = _published()
    world.advance(12)
    refreshed = _listing(world)
    result = world.store.set_listing(refreshed)
    assert not result.added
    assert not result.removed
    assert not result.updated
    assert world.store.capture_quality_pass() == original
    assert original.time.later_host_utc_ns < refreshed.fetched_utc_ns


@pytest.mark.parametrize("change", ["add", "remove", "same-symbol"])
def test_actual_listing_change_invalidates_complete_capture(change: str) -> None:
    world, original = _published()
    listing = _listing(world)
    records = list(listing.records)
    if change == "add":
        records.append(
            ContractRecord.model_validate(
                {**records[0].model_dump(), "symbol": "ZZZUSDT", "pair": "ZZZUSDT"}
            )
        )
    elif change == "remove":
        records = [record for record in records if record.symbol != BTC]
    else:
        records = [
            record.model_copy(update={"status_raw": "SETTLING"}) if record.symbol == BTC else record
            for record in records
        ]
    world.store.set_listing(listing.model_copy(update={"records": tuple(records)}))
    assert world.store.capture_quality_pass() is None
    assert world.store.stored_global_verdict() == original.global_verdict
    if change == "remove":
        assert world.store.stored_verdict(BTC) is None
    else:
        assert world.store.stored_verdict(BTC) == _named(original).final


@pytest.mark.parametrize("link", [PUBLIC, "dstream/market", "fstream/unused"])
def test_any_valid_disconnect_clears_association_even_without_affected_rows(link: str) -> None:
    world, original = _published()
    affected = world.store.mark_connection_down(link)
    assert bool(affected) == (link == PUBLIC)
    assert world.store.capture_quality_pass() is None
    assert world.store.stored_global_verdict() == original.global_verdict
    if not affected:
        assert world.store.stored_verdict(BTC) == _named(original).final
    else:
        assert world.store.stored_verdict(BTC) is None
        snapshot = world.store.snapshot(BTC)
        assert snapshot is not None
        assert snapshot.top is None
        assert snapshot.mark is not None


def test_invalidate_all_clears_batch_and_legacy_outputs() -> None:
    world, _ = _published()
    count = world.store.invalidate_all("actual clock step")
    assert count == len(TRADING) + 1
    assert world.store.capture_quality_pass() is None
    assert world.store.stored_global_verdict() is None
    assert all(world.store.stored_verdict(symbol) is None for symbol in TRADING)


@pytest.mark.parametrize("operation", ["disconnect", "invalidate"])
def test_rejected_control_does_not_clear_previous_association(operation: str) -> None:
    world, original = _published()
    action = (
        world.store.mark_connection_down
        if operation == "disconnect"
        else world.store.invalidate_all
    )
    with pytest.raises(ValueError, match=r"connection|reason"):
        action("")
    assert world.store.capture_quality_pass() == original


@pytest.mark.parametrize(
    "forgery",
    [
        "bool-time",
        "wrong-time",
        "duplicate-row",
        "rows-list",
        "wrong-symbol",
        "wrong-family",
        "wrong-session",
        "final-aggregate",
        "provisional-aggregate",
        "global-aggregate",
        "clock-binding",
        "missing-book-judged",
        "missing-snapshot-time",
        "missing-record-default",
        "record-extra",
        "record-number-string",
        "record-enum-string",
        "record-subclass",
        "input-tuple-list",
        "input-bool-evidence",
        "requirements-int",
        "missing-estimate",
        "estimate-bool",
    ],
)
def test_forged_original_graph_cannot_replace_any_component(forgery: str) -> None:
    world, original = _published()
    supplied = world.store.capture_quality_pass()
    assert supplied is not None
    outer = {
        "bool-time",
        "wrong-time",
        "duplicate-row",
        "rows-list",
        "wrong-symbol",
        "wrong-family",
        "wrong-session",
        "final-aggregate",
        "provisional-aggregate",
        "global-aggregate",
        "clock-binding",
    }
    if forgery in outer:
        _forge_association(supplied, forgery)
    else:
        _forge_native_original(supplied, forgery)
    before = _legacy(world)
    writer = world.store._begin_quality_pass()
    with pytest.raises((ValueError, TypeError)):
        writer.publish(supplied)
    assert world.store.capture_quality_pass() == original
    assert _legacy(world) == before


def _forge_association(supplied: QualityPassPublication, forgery: str) -> None:
    row = _named(supplied)
    if forgery == "bool-time":
        object.__setattr__(supplied.time, "evaluation_mono_ns", True)
    elif forgery == "wrong-time":
        object.__setattr__(row.final, "as_of_mono_ns", row.final.as_of_mono_ns + 1)
    elif forgery == "duplicate-row":
        object.__setattr__(supplied, "rows", (*supplied.rows, row))
    elif forgery == "rows-list":
        object.__setattr__(supplied, "rows", list(supplied.rows))
    elif forgery == "wrong-symbol":
        object.__setattr__(row.final, "symbol", ETH)
    elif forgery == "wrong-family":
        object.__setattr__(row.final, "family", _named(supplied, "BTCUSD_PERP").final.family)
    elif forgery == "wrong-session":
        object.__setattr__(
            row.final, "session_group", _named(supplied, "XAUUSDT").final.session_group
        )
    elif forgery == "final-aggregate":
        object.__setattr__(row.final, "gate_open", not row.final.gate_open)
    elif forgery == "provisional-aggregate":
        object.__setattr__(row.provisional, "book_judged", not row.provisional.book_judged)
    elif forgery == "global-aggregate":
        object.__setattr__(supplied.global_verdict, "floor_reasons", (Reason.INPUT_MISSING,))
    elif forgery == "clock-binding":
        object.__setattr__(supplied.time.estimate, "state", ClockOffsetState.DEGRADED)
    else:
        raise AssertionError(f"unknown association forgery {forgery}")


def _forge_native_original(supplied: QualityPassPublication, forgery: str) -> None:
    row = _named(supplied)
    if forgery == "missing-book-judged":
        object.__delattr__(row.final, "book_judged")
    elif forgery == "missing-snapshot-time":
        object.__delattr__(row.snapshot, "session_received_mono_ns")
    elif forgery == "missing-record-default":
        del row.snapshot.record.__dict__["contract_value"]
        row.snapshot.record.__pydantic_fields_set__.discard("contract_value")
    elif forgery == "record-extra":
        row.snapshot.record.__dict__["new_source_field"] = 1
    elif forgery == "record-number-string":
        row.snapshot.record.__dict__["tick_size"] = str(row.snapshot.record.tick_size)
    elif forgery == "record-enum-string":
        row.snapshot.record.__dict__["venue"] = row.snapshot.record.venue.value
    elif forgery == "record-subclass":

        class UnexpectedRecord(ContractRecord):
            pass

        different_type = UnexpectedRecord.model_validate(row.snapshot.record.model_dump())
        object.__setattr__(row.snapshot, "record", different_type)
    elif forgery == "input-tuple-list":
        object.__setattr__(row, "inputs", list(row.inputs))
    elif forgery == "input-bool-evidence":
        object.__setattr__(row.inputs[0], "evidence", (("new-number", True),))
    elif forgery == "requirements-int":
        object.__setattr__(row.requirements, "book", 0)
    elif forgery == "missing-estimate":
        object.__delattr__(supplied.time.estimate, "sample_age_ns")
    else:
        assert forgery == "estimate-bool"
        object.__setattr__(supplied.time.estimate, "samples_held", True)


@pytest.mark.parametrize("field", ["evaluation_mono_ns", "later_host_utc_ns", "present_ms"])
@pytest.mark.parametrize("value", [True, "17", Decimal(17)])
def test_legacy_time_rejects_coercible_original_scalar(field: str, value: object) -> None:
    _, original = _published()
    values = vars_for_time(original.time)
    values[field] = value
    with pytest.raises((ValueError, TypeError)):
        LegacyQualityTime(**values)


def test_public_data_classes_are_required_frozen_slots_and_keyword_only() -> None:
    for cls in (LegacyQualityTime, QualityPassRow, QualityPassPublication):
        with pytest.raises(TypeError):
            cls()  # type: ignore[call-arg]
    _, publication = _published()
    assert not hasattr(publication, "__dict__")
    with pytest.raises(AttributeError):
        publication.rows = ()  # type: ignore[misc]
    with pytest.raises(TypeError):
        QualityPassPublication(publication.time, publication.rows, publication.global_verdict)  # type: ignore[call-arg]


def test_input_and_two_outward_graphs_are_detached_from_legacy_getters() -> None:
    world, supplied = _published()
    writer = world.store._begin_quality_pass()
    assert writer.publish(supplied) is QualityPublicationStatus.ASSOCIATED
    first = world.store.capture_quality_pass()
    second = world.store.capture_quality_pass()
    assert first is not None
    assert second is not None
    scalar = _named(second).snapshot.record.tick_size
    original_gate = _named(second).final.gate_open
    _named(supplied).snapshot.record.__dict__["tick_size"] = Decimal(123)
    object.__setattr__(supplied.time.estimate, "offset_ns", 456)
    object.__setattr__(_named(supplied).final, "gate_open", not original_gate)
    assert world.store.capture_quality_pass() == second
    _named(first).snapshot.record.__dict__["tick_size"] = Decimal(999)
    object.__setattr__(first.time.estimate, "offset_ns", 789)
    object.__setattr__(_named(first).inputs[0], "since_mono_ns", 0)
    assert _named(second).snapshot.record.tick_size == scalar
    assert world.store.capture_quality_pass() == second
    legacy = world.store.stored_verdict(BTC)
    global_legacy = world.store.stored_global_verdict()
    assert legacy is not None
    assert global_legacy is not None
    object.__setattr__(legacy, "gate_open", not original_gate)
    object.__setattr__(global_legacy, "clock_state", None)
    assert _named(second).final.gate_open == original_gate
    assert world.store.capture_quality_pass() == second
    object.__setattr__(_named(first).final, "gate_open", original_gate)
    assert legacy.gate_open is not original_gate


def test_actual_publisher_original_record_graph_does_not_alias_private_capture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = make_world()
    world.healthy()
    # A fresh original graph avoids poisoning cached captured-listing fixtures.
    snapshots = tuple(
        replace(s, record=ContractRecord.model_validate_json(s.record.model_dump_json()))
        for s in world.store.snapshots()
    )
    monkeypatch.setattr(world.store, "snapshots", lambda: snapshots)
    world.pass_()
    before = world.store.capture_quality_pass()
    assert before is not None
    next(s for s in snapshots if s.record.symbol == BTC).record.__dict__["tick_size"] = Decimal(123)
    assert world.store.capture_quality_pass() == before


def test_original_decimal_encodings_and_framework_cached_properties_are_preserved() -> None:
    world, supplied = _published()
    record = _named(supplied).snapshot.record
    original = record.tick_size
    parts = original.as_tuple()
    assert isinstance(parts.exponent, int)
    precise = Decimal((parts.sign, (*parts.digits, 0), parts.exponent - 1))
    assert precise == original
    assert precise.as_tuple() != original.as_tuple()
    record.__dict__["min_price"] = Decimal("-0E-8")
    record.__dict__["tick_size"] = precise
    # Classification properties may populate caches; they are not extra source fields.
    assert record.family is _named(supplied).final.family
    assert record.status is not None
    assert (
        world.store._begin_quality_pass().publish(supplied) is QualityPublicationStatus.ASSOCIATED
    )
    result = world.store.capture_quality_pass()
    assert result is not None
    copied = _named(result).snapshot.record
    assert copied.min_price.as_tuple() == Decimal("-0E-8").as_tuple()
    assert copied.tick_size.as_tuple() == precise.as_tuple()


@pytest.mark.parametrize(
    "control", ["disconnect-empty", "disconnect", "invalidate", "listing-aba", "direct", "nested"]
)
def test_actual_reentrant_control_prevents_outer_complete_association(
    control: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, original = _published()
    old_listing = _listing(world)
    reentered = False

    def current_estimate() -> OffsetEstimate:
        nonlocal reentered
        if not reentered:
            reentered = True
            if control == "disconnect-empty":
                assert world.store.mark_connection_down("dstream/market") == ()
            elif control == "disconnect":
                world.store.mark_connection_down(PUBLIC)
            elif control == "invalidate":
                world.store.invalidate_all("synchronous source invalidation")
            elif control == "listing-aba":
                changed = tuple(
                    r.model_copy(update={"status_raw": "SETTLING"}) if r.symbol == BTC else r
                    for r in old_listing.records
                )
                world.store.set_listing(old_listing.model_copy(update={"records": changed}))
                world.store.set_listing(old_listing)
            elif control == "direct":
                world.store.publish_verdicts({BTC: _named(original).final}, original.global_verdict)
            else:
                assert control == "nested"
                world.pass_()
                assert world.store.capture_quality_pass() is not None
        return estimate()

    monkeypatch.setattr(world.publisher, "_estimate", current_estimate)
    result = world.pass_()
    assert reentered
    assert world.store.capture_quality_pass() is None
    assert world.store.stored_global_verdict() == result.global_verdict
    assert all(world.store.stored_verdict(k) == v for k, v in result.verdicts.items())


def test_equal_refresh_during_pass_does_not_invalidate_actual_predecessor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world, _ = _published()
    listing = _listing(world)

    def refresh() -> OffsetEstimate:
        world.store.set_listing(listing)
        return estimate()

    monkeypatch.setattr(world.publisher, "_estimate", refresh)
    result = world.pass_()
    publication = world.store.capture_quality_pass()
    assert publication is not None
    assert publication.global_verdict == result.global_verdict


def test_writer_predecessor_is_captured_before_original_m0_callback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world, _ = _published()
    reads: list[str] = []

    class ReentrantClock:
        def monotonic_ns(self) -> int:
            reads.append("M0")
            assert world.store.mark_connection_down("dstream/market") == ()
            return world.clock.monotonic_ns()

        def now_utc_ns(self) -> int:
            reads.append("U")
            return world.clock.now_utc_ns()

    monkeypatch.setattr(world.publisher, "_clock", ReentrantClock())
    result = world.pass_()
    assert reads == ["M0", "U"]
    assert world.store.capture_quality_pass() is None
    assert world.store.stored_global_verdict() == result.global_verdict


def test_actual_early_proof_request_is_not_rolled_back_by_reentrant_invalidation() -> None:
    requested: list[tuple[ContractVenue, int]] = []
    world: World

    def request(venue: ContractVenue, now: int) -> bool:
        requested.append((venue, now))
        world.store.mark_connection_down("dstream/market")
        return True

    world = silent_world(request)
    world.proofs[BTC] = ()
    result = world.pass_()
    assert requested == [(ContractVenue.USD_M, result.as_of_mono_ns)]
    assert world.store.capture_quality_pass() is None
    assert world.store.stored_global_verdict() == result.global_verdict


def test_private_writer_detects_copy_time_reentrancy_after_all_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world, supplied = _published()
    writer = world.store._begin_quality_pass()
    original_validate = ContractRecord.model_validate
    did_control = False

    def validating(
        cls: type[ContractRecord], /, value: Any, *args: Any, **kwargs: Any
    ) -> ContractRecord:
        nonlocal did_control
        assert cls is ContractRecord
        if not did_control:
            did_control = True
            world.store.mark_connection_down("dstream/market")
        return original_validate(value, *args, **kwargs)

    monkeypatch.setattr(ContractRecord, "model_validate", classmethod(validating))
    status = writer.publish(supplied)
    assert did_control
    assert status is QualityPublicationStatus.INVALIDATED_DURING_PASS
    assert world.store.capture_quality_pass() is None
    assert world.store.stored_global_verdict() == supplied.global_verdict


def test_failed_publication_preserves_previous_batch_without_hysteresis_rollback_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world, original = _published()
    writer_type = type(world.store._begin_quality_pass())
    error = RuntimeError("before publication")

    def failing_publish(*args: object, **kwargs: object) -> Any:
        del args, kwargs
        raise error

    monkeypatch.setattr(writer_type, "publish", failing_publish)
    with pytest.raises(RuntimeError) as caught:
        world.pass_()
    assert caught.value is error
    assert world.store.capture_quality_pass() == original


def test_copy_failure_retains_latest_reentrant_legacy_publication_not_initial_pointer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world, original = _published()
    writer = world.store._begin_quality_pass()
    replacement_global = replace(
        original.global_verdict, as_of_mono_ns=original.time.evaluation_mono_ns + 1
    )
    replacement_row = _named(original, ETH).final
    error = RuntimeError("copy failed after actual reentrant legacy replacement")

    def validating(cls: type[ContractRecord], /, *args: object, **kwargs: object) -> Any:
        assert cls is ContractRecord
        del args, kwargs
        world.store.publish_verdicts({ETH: replacement_row}, replacement_global)
        raise error

    monkeypatch.setattr(ContractRecord, "model_validate", classmethod(validating))
    with pytest.raises(RuntimeError) as caught:
        writer.publish(original)
    assert caught.value is error
    assert world.store.capture_quality_pass() is None
    assert world.store.stored_verdict(BTC) is None
    assert world.store.stored_verdict(ETH) == replacement_row
    assert world.store.stored_global_verdict() == replacement_global


def test_failure_after_store_does_not_mislabel_completed_publication_unpublished(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world, original = _published()
    world.advance(1)
    error = RuntimeError("after publication in result bookkeeping")

    def changes(*args: object, **kwargs: object) -> Any:
        del args, kwargs
        raise error

    monkeypatch.setattr(world.publisher, "_changes", changes)
    with pytest.raises(RuntimeError) as caught:
        world.pass_()
    assert caught.value is error
    publication = world.store.capture_quality_pass()
    assert publication is not None
    assert publication.time.evaluation_mono_ns > original.time.evaluation_mono_ns
    assert world.store.stored_global_verdict() == publication.global_verdict


# -- repair 4b (Q1): one input copy per row source, reused only while still witnessed -------


def _row_sources(row: QualityPassRow) -> dict[str, Any]:
    return {item.name: getattr(row, item.name) for item in fields(QualityPassRow)}


def _shared(row: QualityPassRow) -> list[tuple[int, int]]:
    """Positions (row input, final input) of the very same source object."""
    return [
        (index, position)
        for index, item in enumerate(row.inputs)
        for position, other in enumerate(row.final.inputs)
        if other is item
    ]


def test_row_inputs_are_copied_once_and_shared_by_the_verdicts_of_the_same_row() -> None:
    _world, publication = _published()
    for source in publication.rows:
        built = QualityPassRow(**_row_sources(source))
        # The same values as the original per-verdict copies, and the original refusal-free path.
        assert built.inputs == tuple(source.inputs)
        assert built.provisional == quality_publication.copy_symbol_verdict(source.provisional)
        assert built.final == quality_publication.copy_symbol_verdict(source.final)
        assert built == source
        for index, position in _shared(source):
            assert built.final.inputs[position] is built.inputs[index]
            assert built.inputs[index] is not source.inputs[index]
    assert any(_shared(row) for row in publication.rows)
    copied = quality_publication.copy_quality_pass(publication)
    assert copied == publication
    assert copied is not publication


def test_a_source_changed_between_the_row_and_verdict_copies_gets_a_fresh_copy() -> None:
    _world, publication = _published()
    source = next(row for row in publication.rows if _shared(row))
    index, position = _shared(source)[0]
    changed = source.inputs[index]
    before = changed.since_mono_ns
    after = (before or 0) + 1
    code = quality_publication._symbol_verdict.__code__
    monitor = sys.monitoring
    tool = next(value for value in range(5, -1, -1) if monitor.get_tool(value) is None)
    seen: list[int] = []

    def entered(actual: CodeType, _offset: int) -> None:
        if actual is code and not seen:
            seen.append(1)
            object.__setattr__(changed, "since_mono_ns", after)

    monitor.use_tool_id(tool, "quality-row-witness")
    monitor.register_callback(tool, monitor.events.PY_START, entered)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        built = QualityPassRow(**_row_sources(source))
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        object.__setattr__(changed, "since_mono_ns", before)
    assert seen == [1]
    assert built.inputs[index].since_mono_ns == before
    assert built.final.inputs[position].since_mono_ns == after
    assert built.final.inputs[position] is not built.inputs[index]


@pytest.mark.parametrize("damage", ["kind", "missing"])
def test_a_malformed_shared_input_keeps_the_original_refusal(damage: str) -> None:
    _world, publication = _published()
    source = next(row for row in publication.rows if _shared(row))
    index, _position = _shared(source)[0]
    damaged = source.inputs[index]
    slot = vars(InputVerdict)["kind"]
    kept = slot.__get__(damaged, InputVerdict)
    try:
        if damage == "kind":
            object.__setattr__(damaged, "kind", "LATENCY")
        else:
            slot.__delete__(damaged)
        with pytest.raises((TypeError, ValueError)) as old:
            quality_publication.copy_symbol_verdict(source.final)
        with pytest.raises((TypeError, ValueError)) as new:
            QualityPassRow(**_row_sources(source))
    finally:
        slot.__set__(damaged, kept)
    assert type(new.value) is type(old.value)
    assert str(new.value) == str(old.value)
    assert QualityPassRow(**_row_sources(source)) == source
