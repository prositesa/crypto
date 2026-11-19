"""Actual shared-root source publication, strict originals and predecessor races.

These are source-association component controls, not a full ENTRY admission
certificate, current-source replay, durable restoration or source authentication.
"""

import sys
from dataclasses import fields, replace
from fractions import Fraction
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.ctl.market_source_support import BTC, USD, native_world
from tests.unit.marketdata.support import receipt_at, run_async, top_event
from tests.unit.risk.test_memory_store import _close, _close_case, _unit
from trader.marketdata.state import SourceClass
from trader.risk import market_source as source_module
from trader.risk.memory_store import Committed, Stale
from trader_domain import market_source as domain_market_source
from trader_domain.contract_family import ContractRecord
from trader_domain.market_source import (
    MarketControlKind,
    MarketSourceFrame,
    MarketSourcePublishStatus,
    OwnedListing,
    _SourceFamily,
)
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import FrameType


def _top(world: Any, update_id: int = 100) -> None:
    world.hub._store.apply_book_top(
        top_event(update_id=update_id, event_ms=world.clock.now_utc_ns() // 1_000_000),
        receipt_at(world.clock),
        source_class=SourceClass.REALTIME,
        connection="fstream/public",
    )


def test_actual_financial_clock_and_market_publications_preserve_all_sibling_children() -> None:
    world = native_world()
    repo = world.bundle.repository
    initial = repo._capture_root()
    assert initial.market is not None
    world.load()
    loaded = repo._capture_root()
    assert loaded is not initial
    assert loaded.books is initial.books
    assert loaded.clock is initial.clock
    receipt = world.financial_commit()
    financial = repo._capture_root()
    assert financial.market is loaded.market
    assert financial.clock is loaded.clock
    assert repo.lookup(receipt.receipt.request) == receipt.receipt
    before = world.finance()
    run_async(world.bundle.service.refresh_once())
    measured = repo._capture_root()
    assert measured.market is financial.market
    assert measured.books is financial.books
    assert measured.receipts is financial.receipts
    assert measured.contexts is financial.contexts
    assert measured.records is financial.records
    assert world.finance() == before
    _top(world)
    observed = repo._capture_root()
    assert observed is not measured
    assert observed.clock is measured.clock
    assert world.finance() == before
    world.bundle.service.invalidate()
    invalidated = repo._capture_root()
    assert invalidated.market is observed.market
    assert world.finance() == before


def test_public_inspection_and_fresh_getters_cannot_mint_an_operation_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    repo = world.bundle.repository
    before = repo._capture_root()
    frame = replace(world.capture())
    assert frame == world.capture()
    assert frame is not world.capture()
    selectors: tuple[Callable[[], MarketSourcePublishStatus], ...] = (
        lambda: world.source.writer.publish_listing(USD),
        lambda: world.source.writer.publish_instrument(BTC),
        lambda: world.source.writer.publish_book(BTC),
        world.source.writer.publish_connections,
        world.source.writer.publish_schedule,
        world.source.writer.publish_candle_binding,
    )
    for select in selectors:
        assert select() is MarketSourcePublishStatus.STALE
    assert repo._capture_root() is before
    with pytest.raises(RuntimeError, match="actual Store"):
        world.source.writer.begin_quality_pass()
    handles: list[Any] = []
    original = world.source.writer.begin_quality_pass

    def observe() -> Any:
        handle = original()
        handles.append(handle)
        return handle

    monkeypatch.setattr(world.source.writer, "begin_quality_pass", observe)
    world.hub._publisher.run_pass()
    assert len(handles) == 1
    assert handles[0].publish() is MarketSourcePublishStatus.STALE
    with pytest.raises(TypeError):
        handles[0].publish(frame)


def test_a_real_financial_winner_during_terminal_original_copy_stales_source_without_rebase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    repo = world.bundle.repository
    original = ContractRecord.model_validate
    winner: list[tuple[object, ...]] = []

    def validate(_cls: type[ContractRecord], /, value: Any, **kwargs: Any) -> ContractRecord:
        if not winner:
            # Mark before genuine financial work, so recursive validation cannot
            # manufacture a second winner or a fake record.
            winner.append(())
            assert repo._publication.acquire(blocking=False), "copy executed under publication lock"
            repo._publication.release()
            world.financial_commit()
            winner[0] = world.finance()
        return original(value, **kwargs)

    monkeypatch.setattr(ContractRecord, "model_validate", classmethod(validate))
    _top(world)
    assert winner
    assert winner[0] == world.finance()
    assert world.source.writer.publish_instrument(BTC) is MarketSourcePublishStatus.STALE
    frame = world.capture()
    row = next(item for item in frame.instruments if item.snapshot.record.symbol == BTC)
    assert row.snapshot.top is None, "a pre-winner candidate must not be rebased onto the winner"


def test_a_fence_closure_published_between_staging_and_cas_survives_the_row_install(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Copy-on-write lost-update protection: the row candidate is built from the staged Root's
    # fences, so a closure published before the Root CAS must survive the install attempt.
    world = native_world()
    world.load()
    repo = world.bundle.repository
    sibling = "ETHUSDT"
    finance = world.finance()
    original = ContractRecord.model_validate
    closed: list[bool] = []

    def validate(_cls: type[ContractRecord], /, value: Any, **kwargs: Any) -> ContractRecord:
        if not closed:
            closed.append(True)
            assert repo._publication.acquire(blocking=False), "copy executed under publication lock"
            repo._publication.release()
            world.source.writer.close_control(MarketControlKind.LINK_LOST, symbols=(sibling,))
        return original(value, **kwargs)

    monkeypatch.setattr(ContractRecord, "model_validate", classmethod(validate))
    _top(world)
    assert closed == [True]
    market = repo._capture_root().market
    assert market is not None
    assert source_module._market_blocked(market, _SourceFamily.INSTRUMENT, (sibling,))
    row = next(item for item in world.capture().instruments if item.snapshot.record.symbol == BTC)
    assert row.snapshot.top is None, "a candidate from the older Root must not be installed"
    assert world.finance() == finance


def test_source_publication_stales_actual_inflight_financial_root_preparation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    repo = world.bundle.repository
    prepared = _unit(repo, world.case)
    before = world.finance()
    original = repo._prepare
    calls: list[str] = []

    def prepare(*args: Any, **kwargs: Any) -> Any:
        result = original(*args, **kwargs)
        calls.append("actual-prepared-before-CAS")
        _top(world)
        return result

    monkeypatch.setattr(repo, "_prepare", prepare)
    result = repo.commit(prepared)
    assert calls == ["actual-prepared-before-CAS"]
    assert isinstance(result, Stale)
    assert world.finance() == before


def test_ordinary_point_shares_unmodified_owned_rows_and_fences() -> None:
    world = native_world()
    world.load()
    repo = world.bundle.repository
    before = repo._capture_root()
    assert before.market is not None
    sibling = InstrumentKey(USD, "ETHUSDT")
    original = before.market.observations.instruments[sibling]
    _top(world)
    after = repo._capture_root()
    assert after.market is not None
    assert after is not before
    assert after.market.observations.instruments[sibling] is original
    assert after.market.fences is before.market.fences


def test_actual_repeated_quality_and_unrelated_points_cannot_repair_a_closed_book() -> None:
    world = native_world()
    world.load()
    world.hub._store.detach_book(BTC)
    repo = world.bundle.repository
    for index in range(12):
        world.hub._publisher.run_pass()
        _top(world, index + 100)
        owned = repo._capture_root().market
        assert owned is not None
        assert source_module._market_blocked(owned, _SourceFamily.BOOK, (BTC,))
        assert world.source.writer.publish_book(BTC) is MarketSourcePublishStatus.STALE


def test_return_copy_failure_does_not_undo_a_real_installed_source_point(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    _top(world)
    repo = world.bundle.repository
    installed = repo._capture_root()
    finance = world.finance()

    def lost_return(_rows: object) -> Any:
        assert repo._publication.acquire(blocking=False)
        repo._publication.release()
        raise RuntimeError("lost-detached-source-return")

    with monkeypatch.context() as local:
        local.setattr(source_module, "_public", lost_return)
        with pytest.raises(RuntimeError, match="lost-detached-source-return"):
            world.source.reader.capture()
    assert repo._capture_root() is installed
    assert world.finance() == finance
    row = next(item for item in world.capture().instruments if item.snapshot.record.symbol == BTC)
    assert row.snapshot.top is not None
    assert row.snapshot.top.update_id == 100


def test_latest_empty_scope_closure_preserves_actual_financial_and_clock_winners() -> None:
    world = native_world()
    world.load()
    world.hub._publisher.run_pass()
    assert world.capture().quality is not None
    world.financial_commit()
    run_async(world.bundle.service.refresh_once())
    repo = world.bundle.repository
    latest = repo._capture_root()
    expected = world.finance()
    world.source.writer.close_control(MarketControlKind.LINK_LOST, symbols=())
    closed = repo._capture_root()
    assert closed is not latest
    assert closed.clock is latest.clock
    assert world.finance() == expected
    assert world.capture().quality is None
    assert world.source.writer.publish_connections() is MarketSourcePublishStatus.STALE
    assert world.capture().quality is None


def test_copy_failure_before_source_swap_never_installs_the_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    repo = world.bundle.repository
    finance, clock = world.finance(), repo._capture_root().clock
    # An instrument update is copied through the raw pass
    # (_copy_row_pass -> _copy_instrument_pass), not _copy_market_value.
    # Fail inside that actual copy at its first model field read.
    original = domain_market_source._model_fields
    copy_code = domain_market_source._copy_instrument_pass.__code__
    failures: list[str] = []

    def fail(value: Any) -> Any:
        frame: FrameType | None = sys._getframe(1)
        while frame is not None and frame.f_code is not copy_code:
            frame = frame.f_back
        if frame is None:
            return original(value)
        assert repo._publication.acquire(blocking=False)
        repo._publication.release()
        failures.append(type(value).__name__)
        raise ValueError("source-copy-failure")

    monkeypatch.setattr(domain_market_source, "_model_fields", fail)
    with pytest.raises(ValueError, match="source-copy-failure"):
        _top(world)
    assert len(failures) == 1
    assert world.finance() == finance
    assert repo._capture_root().clock is clock
    assert world.source.writer.publish_instrument(BTC) is MarketSourcePublishStatus.STALE


@pytest.mark.parametrize("field", [item.name for item in fields(MarketSourceFrame)])
def test_every_public_frame_field_is_required_even_when_its_value_is_nullable(field: str) -> None:
    frame = native_world().capture()
    values = {item.name: getattr(frame, item.name) for item in fields(frame)}
    del values[field]
    with pytest.raises(TypeError):
        MarketSourceFrame(**values)


@pytest.mark.parametrize("forgery", ["missing", "paired", "extra", "bool", "fraction"])
def test_original_policy_fields_are_checked_before_default_repair(forgery: str) -> None:
    frame = native_world().capture()
    policy = frame.quality_policy
    name = next(name for name, value in vars(policy).items() if type(value) is int)
    if forgery in {"missing", "paired"}:
        policy.__dict__.pop(name)
        if forgery == "paired":
            policy.__pydantic_fields_set__.discard(name)
    elif forgery == "extra":
        policy.__dict__["undeclared"] = 1
    else:
        policy.__dict__[name] = True if forgery == "bool" else Fraction(1)
    with pytest.raises((TypeError, ValueError)):
        replace(frame)


@pytest.mark.parametrize("forgery", ["missing", "bool", "enum", "extra"])
def test_original_listing_graph_is_not_silently_repaired(forgery: str) -> None:
    world = native_world()
    world.load()
    row = world.capture().listings[0]
    listing = row.listing
    if forgery == "missing":
        listing.__dict__.pop("fetched_utc_ns")
        listing.__pydantic_fields_set__.discard("fetched_utc_ns")
    elif forgery == "extra":
        listing.__dict__["extra"] = 1
    elif forgery == "bool":
        listing.__dict__["fetched_utc_ns"] = True
    else:
        listing.__dict__["venue"] = listing.venue.value
    with pytest.raises((TypeError, ValueError)):
        OwnedListing(listing, row.accepted_mono_ns, row.read_time_basis)


def test_caller_and_two_outward_captures_have_independent_nested_originals() -> None:
    world = native_world()
    world.load()
    _top(world)
    first, second, pristine = world.capture(), world.capture(), world.capture()
    first.quality_policy.__dict__["max_age_top_ms"] = 1
    first.listings[0].listing.records[0].__dict__["symbol"] = "FORGED"
    snapshot = next(
        item.snapshot for item in first.instruments if item.snapshot.record.symbol == BTC
    )
    assert snapshot.top is not None
    object.__setattr__(snapshot, "top", None)
    assert second == pristine == world.capture()
    assert first != pristine


def test_mutating_the_actual_local_producer_graph_does_not_rewrite_owned_history() -> None:
    world = native_world()
    world.load()
    _top(world)
    pristine = world.capture()
    actual = world.hub._store.snapshot(BTC)
    assert actual is not None
    assert actual.top is not None
    actual.record.__dict__["symbol"] = "FORGED"
    object.__setattr__(actual, "top", None)
    world.hub._policy.__dict__["max_age_top_ms"] = 1
    assert world.capture() == pristine


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("source", "BINANCE"),
        ("store_epoch", True),
        ("watched", []),
        ("series_source", "ABSENT"),
        ("quality_policy", {}),
    ],
)
def test_public_frame_never_coerces_raw_enum_bool_tuple_or_model_fields(
    name: str, bad: Any
) -> None:
    frame = native_world().capture()
    with pytest.raises((TypeError, ValueError)):
        replace(frame, **{name: bad})


def test_exact_financial_duplicate_and_minimal_reduction_need_no_new_source_pull(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    repo = world.bundle.repository
    prepared = _unit(repo, world.case)
    first = repo.commit(prepared)
    assert isinstance(first, Committed)
    before = world.finance()

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("a duplicate/reduction must not pull a new market source")

    monkeypatch.setattr(type(world.source.reader), "capture", forbidden)
    duplicate = repo.commit(prepared)
    assert isinstance(duplicate, Committed)
    assert duplicate.duplicate is True
    assert duplicate.receipt == first.receipt
    assert world.finance() == before
    close_case = _close_case()
    close = repo.commit(_close(repo, close_case))
    assert isinstance(close, Committed)
    assert close.receipt.answer.approval is None
