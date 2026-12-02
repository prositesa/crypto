"""Original durable PAPER accounting into FAST input; no native census acceptance."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.paper import DEADLINE, order
from tests.unit.paper.test_financial_root import counts, financial_rig, open_position
from tests.unit.risk.support import ARMING_ID, TRADE_ID, make_intent
from tests.unit.service.test_native_paper_initial_state import initial_inputs, physical_census
from tests.unit.service.test_native_paper_read_data import _active_case
from trader.sys.service.paper_fast_use import (
    PaperFastTradeCensus,
    PaperFastUseBounds,
    PaperFastUseUnavailableError,
    _accepted_entries,
    _entry_reference,
    _live_entries,
    paper_fast_book_use,
    paper_fast_financials,
    paper_fast_native_census,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.paper_cash import (
    USD,
    PaperCashAmount,
    PaperCashPart,
    PaperCashScalarUnavailableError,
)
from trader_domain.paper_financial import encode_financial
from trader_domain.risk_inputs import FastBookUse, NativePaperSource, NativePaperSourceV2
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.paper.test_financial_root import FinancialRig
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.risk.native_paper import NativePaperSourceRead
    from trader_domain.risk_intent import TradeIntent

__all__ = ["initial_inputs"]

_BOUNDS = PaperFastUseBounds(
    max_venues=4,
    max_open_trades=8,
    max_cash_nodes=10_000,
    max_source_chars=1_000_000,
    max_journal_entries=1000,
)


def _source(f: FinancialRig) -> NativePaperSource:
    cut = f.account().capture()
    return NativePaperSource(
        version=1,
        cut_json=encode_financial(cut).decode("utf-8"),
        policy_json=encode_financial(f.policy).decode("utf-8"),
    )


def _census(source: NativePaperSource) -> PaperFastTradeCensus:
    """Explicit public fixture census; this is not a claimed journal producer."""
    cut, _policy = source.validated_originals()
    return PaperFastTradeCensus(source.sha256, cut.inputs.utc_ns, (TRADE_ID,))


def test_actual_fast_fee_and_funding_are_reused_without_read_writes_or_restamping(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "original-fast-use") as f:
            request = order(f.r.settings.profiles[0])
            f.source.declare(request, fast=True)
            await f.r.venue.submit_order(
                DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
            )
            f.r.inputs.publish()
            await f.r.venue.funding(
                request.key,
                "PUBLIC-PAPER-FAST-USE-FUNDING",
                Decimal("0.001"),
                utc_ns=f.r.clock.now_utc_ns(),
            )
            source = _source(f)
            census = _census(source)
            cut, _policy = source.validated_originals()
            before = counts(f)
            with localcontext() as context:
                context.prec = 2
                use = paper_fast_book_use(source, census=census, bounds=_BOUNDS)
            assert use.open_trades == 1
            assert use.day_loss_usd == Decimal("0.1505")
            assert use.day_start_equity_usd == Decimal(100000)
            assert use.as_of_utc_ns == cut.inputs.utc_ns
            assert cut.states[0].engines[0].income[0].amount == Decimal("-0.1")
            assert counts(f) == before
            assert encode_financial(f.account().capture()) == source.cut_json.encode()

    asyncio.run(scenario())


def test_actual_open_fast_position_does_not_substitute_for_missing_trade_census(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "missing-fast-census") as f:
            await open_position(f, fast=True)
            source = _source(f)
            cut, _policy = source.validated_originals()
            assert cut.account_graph.venues[0].positions[0].is_fast
            assert paper_fast_financials(source, bounds=_BOUNDS).day_loss_usd > 0
            with pytest.raises(
                PaperFastUseUnavailableError, match="COMPLETE_TRADE_CENSUS_REQUIRED"
            ):
                paper_fast_book_use(source, census=None, bounds=_BOUNDS)

    asyncio.run(scenario())


@pytest.mark.parametrize("change", ["source", "stamp", "bool-stamp", "duplicate", "invalid-id"])
def test_census_requires_its_original_cut_stamp_and_distinct_valid_trade_ids(
    tmp_path: Path, change: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / change) as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            source = _source(f)
            census = _census(source)
            if change == "source":
                census = replace(census, source_sha256="0" * 64)
            elif change == "stamp":
                census = replace(census, as_of_utc_ns=census.as_of_utc_ns + 1)
            elif change == "bool-stamp":
                census = replace(census, as_of_utc_ns=True)
            elif change == "duplicate":
                census = replace(census, entry_refs=(TRADE_ID, TRADE_ID))
            else:
                census = replace(census, entry_refs=("\x00",))
            with pytest.raises((PaperFastUseUnavailableError, ValidationError)):
                paper_fast_book_use(source, census=census, bounds=_BOUNDS)

    asyncio.run(scenario())


def test_explicit_empty_census_uses_actual_genesis_cash_but_missing_stays_unknown(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "actual-empty-book") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            source = _source(f)
            census = replace(_census(source), entry_refs=())
            use = paper_fast_book_use(source, census=census, bounds=_BOUNDS)
            assert use.open_trades == 0
            assert use.day_loss_usd == 0
            assert use.day_start_equity_usd == Decimal(100000)
            with pytest.raises(
                PaperFastUseUnavailableError, match="COMPLETE_TRADE_CENSUS_REQUIRED"
            ):
                paper_fast_book_use(source, census=None, bounds=_BOUNDS)

    asyncio.run(scenario())


@pytest.mark.parametrize("bound", ["cash", "source"])
def test_read_bounds_are_enforced_before_projecting_exact_accounting(
    tmp_path: Path, bound: str
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "bounded-fast-read") as f:
            await open_position(f, fast=True)
            source = _source(f)
            bounds = (
                replace(_BOUNDS, max_cash_nodes=1)
                if bound == "cash"
                else replace(_BOUNDS, max_source_chars=1)
            )
            with pytest.raises(PaperFastUseUnavailableError, match="READ_BOUND_EXCEEDED"):
                paper_fast_financials(source, bounds=bounds)

    asyncio.run(scenario())


def test_v2_risk_coordinates_need_their_own_same_source_census(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "v2-census") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            source = _source(f)
            cut, _policy = source.validated_originals()
            ledger = cut.inputs.reservation_ledger
            current = NativePaperSourceV2(
                version=2,
                economic_source=source,
                economic_event_id="1" * 64,
                economic_audit_sequence=1,
                risk_publication_id="2" * 64,
                risk_revision=ledger.revision,
                risk_audit_head="3" * 64,
                risk_ledger_json=canonical_bytes(
                    TypeAdapter(ReservationLedger).dump_python(ledger, mode="json")
                ).decode("ascii"),
            )
            census = replace(_census(source), entry_refs=())
            with pytest.raises(PaperFastUseUnavailableError, match="TRADE_CENSUS_CUT_CHANGED"):
                paper_fast_book_use(current, census=census, bounds=_BOUNDS)
            census = replace(census, source_sha256=current.sha256)
            use = paper_fast_book_use(current, census=census, bounds=_BOUNDS)
            assert use.as_of_utc_ns == cut.inputs.utc_ns
            assert use.open_trades == 0
            original = paper_fast_book_use(current, census=None, bounds=_BOUNDS)
            assert original == use

    asyncio.run(scenario())


@pytest.mark.parametrize("value", [0, -1, True])
def test_read_allocations_must_be_explicit_positive_integers(value: int) -> None:
    with pytest.raises(ValueError, match="EXPLICIT_POSITIVE_READ_BOUNDS"):
        replace(_BOUNDS, max_venues=value)


def test_original_native_read_joins_receipts_machine_and_source_without_a_publication(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _active_case(initial_inputs, monkeypatch) as active:
            before = await physical_census(active.case)
            read = await active.case.owner.capture_source_read_async(
                active.snapshot.stamp, max_receipts=_BOUNDS.max_journal_entries
            )
            assert read.stamp == active.snapshot.stamp
            assert read.risk_digest == read.machine.risk_digest
            assert read.machine is active.case.owner.machine_snapshot()
            assert read.machine.publication_id == read.source.risk_publication_id
            census = paper_fast_native_census(read, bounds=_BOUNDS)
            use = paper_fast_book_use(read.source, census=census, bounds=_BOUNDS)
            assert census.entry_refs == ()
            assert use.open_trades == 0
            cut, _policy = read.source.economic_source.validated_originals()
            assert use.as_of_utc_ns == cut.inputs.utc_ns
            assert await physical_census(active.case) == before

    asyncio.run(scenario())


def _declared_fast_intent(*, fast: bool = True, **changes: object) -> TradeIntent:
    """Original typed classifier DATA, not a claimed native accepted approval."""
    values: dict[str, object] = {
        "authority_kind": "ARMING" if fast else "PLAN",
        "authority_ref": ARMING_ID if fast else "dec_01JA0000000000000000000000",
    }
    values.update(changes)
    return make_intent(**values)


@pytest.mark.parametrize("fast", [False, True])
def test_live_original_fill_episode_keeps_its_entry_then_full_close_excludes_history(
    tmp_path: Path, *, fast: bool
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "current-fill-episode") as f:
            intent = _declared_fast_intent(fast=fast)
            request = order(f.r.settings.profiles[0])
            key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            fields = {name: getattr(request, name) for name in type(request).model_fields}
            fields.update(
                dispatch_key=key,
                client_id=client_id(
                    key, ClientIdRole.ENT, BookLetter.PAPER, request.key.segment, 0
                ),
            )
            request = type(request)(**fields)
            f.source.declare(request, fast=fast)
            await f.r.venue.submit_order(DispatchToken(key), request, deadline_ns=DEADLINE)
            f.r.inputs.publish()
            await f.r.venue.refresh()
            core = f.account().capture().states[0].engines[0]
            assert core.quantity == Decimal(1)
            assert _live_entries(core, {intent.intent_id: intent}) == {intent.intent_id: fast}
            with pytest.raises(PaperFastUseUnavailableError, match="ORIGINAL_ACCEPTED_ENTRY"):
                _live_entries(core, {})
            closing = order(f.r.settings.profiles[0], serial=2, side=Side.SELL, reduce_only=True)
            f.source.declare(closing, fast=fast)
            await f.r.venue.submit_order(
                DispatchToken(closing.dispatch_key), closing, deadline_ns=DEADLINE
            )
            f.r.inputs.publish()
            await f.r.venue.refresh()
            closed = f.account().capture().states[0].engines[0]
            assert closed.quantity == 0
            assert len(closed.fills) == 2
            # The historical accepted entry and its completed order still exist.
            assert _live_entries(closed, {intent.intent_id: intent}) == {}

    asyncio.run(scenario())


def test_add_keeps_the_original_unique_trade_reference_but_ambiguous_allocation_holds() -> None:
    original = _declared_fast_intent()
    adding = _declared_fast_intent(action="ADD", trade_ref=TRADE_ID, leg=1)
    assert _entry_reference(adding, {original.intent_id: True}) == original.intent_id
    assert _entry_reference(adding, {TRADE_ID: True}) == TRADE_ID
    with pytest.raises(PaperFastUseUnavailableError, match="BINDING_AMBIGUOUS"):
        _entry_reference(adding, {})
    with pytest.raises(PaperFastUseUnavailableError, match="BINDING_AMBIGUOUS"):
        _entry_reference(adding, {original.intent_id: True, "another_original_entry": True})


@pytest.mark.parametrize("present", [False, True])
def test_original_collector_carries_explicit_fast_read_and_keeps_absence_unknown(
    *, present: bool
) -> None:
    from tests.unit.risk.engine_support import entry_case  # noqa: PLC0415 -- Existing public fixture contracts.
    from tests.unit.risk.fakes import (  # noqa: PLC0415
        FakeOperatingReader,
        FixedClock,
        venue_sources_of,
    )
    from tests.unit.risk.test_collector import _guards, _stage_a, _terms  # noqa: PLC0415
    from tests.unit.risk.test_engine_app import _world  # noqa: PLC0415
    from trader.risk.inputs import RiskCollector  # noqa: PLC0415 -- Actual original collector, no replacement.
    from trader_domain.venues import VenueId  # noqa: PLC0415

    case = entry_case()
    repository, _clock, _source = _world(case)
    inputs, policy = case[1], case[5]
    use = FastBookUse(
        open_trades=3,
        day_loss_usd=Decimal("2.5"),
        day_start_equity_usd=Decimal(10000),
        as_of_utc_ns=inputs.now_utc_ns,
    )

    class Read:
        def __init__(self) -> None:
            self.books: list[RiskBook] = []

        def fast_use(self, book: RiskBook) -> FastBookUse | None:
            self.books.append(book)
            return use if present else None

    source = Read()
    collector = RiskCollector(
        repository,
        venues={VenueId.BINANCE: venue_sources_of(inputs, VenueId.BINANCE, policy.funding)},
        operating=FakeOperatingReader(inputs.operating, inputs.global_quality),
        clock=FixedClock((inputs.now_utc_ns,)),
        terms=_terms(policy),
        offline_limits=case[2],
        guards=_guards(case),
        stage_a=_stage_a(case),
        fast_use=source,
    )
    snapshot = repository.read(case[0].book)
    assert snapshot is not None
    packet = asyncio.run(collector.collect(case[0], snapshot.stamp))
    assert source.books == [case[0].book]
    assert packet.inputs.fast_use == (use if present else None)
    assert ("fast_use" in packet.inputs.model_dump(mode="json")) is present


def test_native_ports_fast_read_is_context_owned_and_absence_has_no_zero_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.service.test_native_paper_inputs import _factory_case  # noqa: PLC0415 -- Original actual service lifetime.

    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview = service.preview_inputs
            assert preview is not None
            ports = preview.ports
            assert ports.fast_use(RiskBook.PAPER) is None
            from trader.sys.service.paper_inputs import _FastUseCapture  # noqa: PLC0415 -- Actual private same-capture task scope.

            runtime = service.runtime
            assert runtime is not None
            repository = runtime.require_started_repository()
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            captured = await repository.capture_source_read_async(
                snapshot.stamp, max_receipts=_BOUNDS.max_journal_entries
            )

            async def inherited_read() -> FastBookUse | None:
                return ports.fast_use(RiskBook.PAPER)

            caller = asyncio.current_task()
            assert caller is not None
            token = ports.fast_uses.set((caller, _FastUseCapture(captured, _BOUNDS)))
            try:
                assert ports.fast_use(RiskBook.LIVE) is None
                use = ports.fast_use(RiskBook.PAPER)
                assert use is not None
                assert use.open_trades == 0
                cut, _policy = captured.source.economic_source.validated_originals()
                assert use.as_of_utc_ns == cut.inputs.utc_ns
                # Context propagation alone cannot lend the collector's snapshot
                # to another task, even while the original scope remains alive.
                assert await asyncio.create_task(inherited_read()) is None
            finally:
                ports.fast_uses.reset(token)
            assert ports.fast_use(RiskBook.PAPER) is None

    asyncio.run(scenario())


def test_original_calculated_receipt_retry_deduplicates_by_actual_intent_and_reservation() -> None:
    from tests.unit.risk.test_native_paper_entry_kernel import _entry_data  # noqa: PLC0415 -- Existing pure original calculation DATA, not a native lease.

    _root, receipt, _record, _event, _source, _parent = _entry_data()
    accepted, reservations = _accepted_entries((receipt, receipt))
    approval = receipt.answer.approval
    assert approval is not None
    assert approval.reservation_id is not None
    assert accepted == {receipt.request.intent.intent_id: receipt.request.intent}
    assert reservations == {approval.reservation_id: receipt.request.intent}


def test_partial_close_of_two_original_new_entries_requires_actual_trade_allocation(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "ambiguous-partial-allocation") as f:
            accepted = {}
            for trigger in ("opp_01JA0000000000000000000000", "opp_01JB0000000000000000000000"):
                intent = _declared_fast_intent(trigger_ref=trigger)
                request = order(f.r.settings.profiles[0])
                key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
                fields = {name: getattr(request, name) for name in type(request).model_fields}
                fields.update(
                    dispatch_key=key,
                    client_id=client_id(
                        key, ClientIdRole.ENT, BookLetter.PAPER, request.key.segment, 0
                    ),
                )
                request = type(request)(**fields)
                f.source.declare(request, fast=True)
                f.r.inputs.publish()
                await f.r.venue.submit_order(DispatchToken(key), request, deadline_ns=DEADLINE)
                accepted[intent.intent_id] = intent
            core = f.account().capture().states[0].engines[0]
            assert core.quantity == 2
            assert _live_entries(core, accepted) == dict.fromkeys(accepted, True)
            reducing = order(f.r.settings.profiles[0], serial=3, side=Side.SELL, reduce_only=True)
            f.source.declare(reducing, fast=True)
            f.r.inputs.publish()
            await f.r.venue.submit_order(
                DispatchToken(reducing.dispatch_key), reducing, deadline_ns=DEADLINE
            )
            partial = f.account().capture().states[0].engines[0]
            assert partial.quantity == 1
            with pytest.raises(PaperFastUseUnavailableError, match="TRADE_ALLOCATION_REQUIRED"):
                _live_entries(partial, accepted)

    asyncio.run(scenario())


def _nonterminating_fast_cash(source: NativePaperSource, *, negative: bool) -> PaperCashAmount:
    """Public exact-cash constructors retain an actual7/3USD component expression."""
    cut, _policy = source.validated_originals()
    root, utc = cut.transition_sha256, cut.inputs.utc_ns
    numerator = PaperCashAmount.original(
        PaperCashPart(
            component_id="FAST-EXACT-NUMERATOR",
            native_amount=Decimal(7),
            sign=-1 if negative else 1,
            unit="USD",
            dimensions=USD,
            source_id="PUBLIC-FAST-EXACT-NUMERATOR",
            source_utc_ns=utc,
            prefix_sha256=root,
        ),
        root=root,
        utc=utc,
    )
    denominator = PaperCashAmount.original(
        PaperCashPart(
            component_id="FAST-EXACT-DENOMINATOR",
            native_amount=Decimal(3),
            sign=1,
            unit="FACTOR",
            dimensions=(),
            source_id="PUBLIC-FAST-EXACT-DENOMINATOR",
            source_utc_ns=utc,
            prefix_sha256=root,
        ),
        root=root,
        utc=utc,
    )
    return numerator.combine(denominator, "DIV", unit="USD", root=root, utc=utc)


@pytest.mark.parametrize("field", ["fast_realized_pnl_usd", "day_start_equity_usd"])
def test_exact_cash_unavailable_stays_an_explicit_fast_scalar_unknown(
    tmp_path: Path, field: str
) -> None:
    with financial_rig(tmp_path / field) as f:
        original = _source(f)
        cut, _policy = original.validated_originals()
        amount = _nonterminating_fast_cash(original, negative=field == "fast_realized_pnl_usd")
        assert abs(amount.fraction()) == Fraction(7, 3)
        with pytest.raises(PaperCashScalarUnavailableError, match="COMPONENT_READER_REQUIRED"):
            amount.scalar400_exact()
        first, *others = cut.account_graph.venues
        venue = (
            replace(first, fast_realized_pnl_usd=amount)
            if field == "fast_realized_pnl_usd"
            else replace(first, day_start_equity_usd=amount)
        )
        account = replace(cut.account_graph, venues=(venue, *others))
        changed_cut = type(cut)(
            **{
                **{name: getattr(cut, name) for name in type(cut).model_fields},
                "account_graph": account,
            }
        )
        source = NativePaperSource(
            version=1,
            cut_json=encode_financial(changed_cut).decode("utf-8"),
            policy_json=original.policy_json,
        )
        with pytest.raises(
            PaperFastUseUnavailableError, match="EXACT_CASH_SCALAR_UNAVAILABLE"
        ) as failure:
            paper_fast_financials(source, bounds=_BOUNDS)
        assert isinstance(failure.value.__cause__, PaperCashScalarUnavailableError)
        assert abs(amount.fraction()) == Fraction(7, 3)


def test_native_capture_defers_fast_census_until_its_same_task_entry_port_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.service.test_native_paper_inputs import _factory_case  # noqa: PLC0415 -- Existing actual service lifetime.
    from trader.sys.service import paper_inputs  # noqa: PLC0415

    async def scenario() -> None:
        async with _factory_case(tmp_path, monkeypatch) as service:
            preview, runtime = service.preview_inputs, service.runtime
            assert preview is not None
            assert runtime is not None
            # Use the existing public construction with an explicit read allocation;
            # no second finance source, issuer or observed count is created.
            borrowed = paper_inputs.construct_native_paper_inputs(
                replace(preview.parts, fast_use_bounds=_BOUNDS)
            )
            repository = runtime.require_started_repository()
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            caller = asyncio.current_task()
            assert caller is not None
            seen: list[NativePaperSourceRead] = []
            original = paper_fast_native_census

            def observed(
                captured: NativePaperSourceRead, *, bounds: PaperFastUseBounds
            ) -> PaperFastTradeCensus:
                seen.append(captured)
                return original(captured, bounds=bounds)

            monkeypatch.setattr(paper_inputs, "paper_fast_native_census", observed)
            token = borrowed.ports.fast_uses.set((caller, None))
            try:
                projection = await borrowed.collector._capture_native_paper(
                    RiskBook.PAPER, snapshot.stamp
                )
                assert projection is not None
                assert seen == []
                assert borrowed.ports.fast_use(RiskBook.PAPER) is not None
                assert len(seen) == 1
                assert seen[0].source.sha256 == projection.source.sha256
                assert seen[0].stamp == snapshot.stamp
            finally:
                borrowed.ports.fast_uses.reset(token)
                await borrowed.quiesce()
            assert borrowed.ports.fast_uses.get(None) is None

    asyncio.run(scenario())


def test_original_valid_reduction_does_not_read_an_unavailable_exact_cash_fast_port(
    tmp_path: Path,
) -> None:
    from tests.unit.risk.fakes import FakeOperatingReader, FixedClock, venue_sources_of  # noqa: PLC0415
    from tests.unit.risk.test_collector import _guards, _reduction, _stage_a, _terms  # noqa: PLC0415
    from tests.unit.risk.test_engine_app import _world  # noqa: PLC0415
    from trader.risk.inputs import RiskCollector  # noqa: PLC0415 -- Original classification is exercised, never mocked.
    from trader_domain.risk_evaluate import classify_effect, reduce_only_valid  # noqa: PLC0415
    from trader_domain.risk_intent import IntentEffect  # noqa: PLC0415
    from trader_domain.venues import VenueId  # noqa: PLC0415

    with financial_rig(tmp_path / "exact-fast-reduction") as f:
        amount = _nonterminating_fast_cash(_source(f), negative=False)
    case = _reduction(RiskBook.PAPER, "MOVE_PROTECTION")
    assert classify_effect(case[0], case[1]) is IntentEffect.RISK_REDUCING
    assert reduce_only_valid(case[0], case[1])
    repository, _clock, _source_port = _world(case)
    inputs, policy = case[1], case[5]
    reads: list[RiskBook] = []

    class ExactCashRead:
        def fast_use(self, book: RiskBook) -> FastBookUse | None:
            reads.append(book)
            amount.scalar400_exact()
            raise AssertionError("the declared7/3 cash must never become a scalar")

    collector = RiskCollector(
        repository,
        venues={VenueId.BINANCE: venue_sources_of(inputs, VenueId.BINANCE, policy.funding)},
        operating=FakeOperatingReader(inputs.operating, inputs.global_quality),
        clock=FixedClock((inputs.now_utc_ns,)),
        terms=_terms(policy),
        offline_limits=case[2],
        guards=_guards(case),
        stage_a=_stage_a(case),
        fast_use=ExactCashRead(),
    )
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    packet = asyncio.run(collector.collect(case[0], snapshot.stamp))
    assert reads == []
    assert packet.inputs.fast_use is None
    assert packet.policy is None
    assert packet.limits is None
    assert classify_effect(case[0], packet.inputs) is IntentEffect.RISK_REDUCING
    assert reduce_only_valid(case[0], packet.inputs)
