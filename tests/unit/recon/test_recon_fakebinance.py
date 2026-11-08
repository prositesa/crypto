"""P5 E13 Recon over the E8 BinanceReconReads and the E6 FakeBinance (both segments, LIVE).

The read side only: every request Recon makes is a gate.read of an allow-list READ row (sbox
builds the GET; core never names a WRITE row), a read FakeBinance does not model is UNKNOWN,
never empty, and a foreign order on a symbol we hold freezes that symbol without one request
naming it. No executor is composed: Recon itself holds no write port.
"""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import parse_qsl

import pytest

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.fixtures import order_request, world
from tests.contract.venue.wire_facts import WireRequest
from tests.unit.adapters.binance.test_recon_reads import LISTING, sent
from tests.unit.venues.test_venue_keys import permissions
from trader.adapters.base.sbox_verbs import GateReadRequest
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.config.keys import (
    EXEC_INDETERMINATE_RECHECK_MS,
    EXEC_RETRY_REDUCE_ONLY_ATTEMPTS,
    EXEC_SETTLE_WINDOW_MS,
)
from trader.recon.recon import Recon, ReconError, ReconKeys, _QuarantineProposal
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome
from trader_domain.recon_model import DriftRule, ReadSet, ReconKind, ReconLocalState, ReconVerdicts
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueFill, VenueOrder, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox import venues
from trader_safebox.venues.common import Kind
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from tests.unit.service.test_order_records import RecordsRig
    from trader.config.settings import Settings
    from trader.recon.repairs import RepairExecutor


BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")


@pytest.mark.parametrize("effect", ["release", "halt", "adopt"])
def test_quarantine_proposal_stages_original_effects_without_releasing_memory_holds(
    effect: str,
) -> None:
    """Original pure quarantine DATA, no native SQL or publication authority."""
    from tests.unit.recon import test_compare as facts  # noqa: PLC0415
    from tests.unit.recon import test_quarantine as cases  # noqa: PLC0415
    from trader_domain.recon_model import ReconPolicy, quarantine_step  # noqa: PLC0415

    _venue, clock = world()

    class QuarantineBelief(Belief):
        def __init__(self) -> None:
            super().__init__()
            self.updated: tuple[object, ...] = ()

        def update_quarantines(self, quarantines: object) -> None:
            assert type(quarantines) is tuple
            self.updated = quarantines

        def observed_quarantines(self) -> tuple[object, ...]:
            return self.updated

    belief = QuarantineBelief()
    runtime = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads={},
        clock=clock,
        corrected=Corrected(clock),
        local=belief,
        keys=ReconKeys(),
        boot_id="boot-a",
    )
    old = cases.quarantine()
    if effect == "release":
        old, _ = quarantine_step(old, cases.clear_read(59 * facts.NS), 59 * facts.NS, ReconPolicy())
        observed = cases.clear_read(60 * facts.NS)
    elif effect == "halt":
        observed = cases.clear_read(ReconPolicy().max_resolve_ns)
    else:
        observed = facts.read(segments=(facts.packet(orders=facts.capture((facts.own_order(),))),))
    local = ReconLocalState(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, quarantines=(old,))
    runtime._quarantined = frozenset({BTC})
    proposals: list[_QuarantineProposal] = []
    staged_effects = runtime._step_quarantines(
        local, observed, observed.observed_mono_ns, None, stage=proposals
    )
    assert len(proposals) == 1
    proposal = proposals[0]
    assert runtime._quarantined == frozenset({BTC})
    assert not runtime._quarantine_halt
    assert runtime.incidents == []
    assert belief.updated == ()
    expected, _effects = quarantine_step(old, observed, observed.observed_mono_ns, ReconPolicy())
    assert proposal.updated == (expected,)
    assert (
        expected.state.value
        == {"release": "RELEASED", "halt": "HALTED", "adopt": "ADOPTED"}[effect]
    )
    legacy_effects = runtime._step_quarantines(local, observed, observed.observed_mono_ns, None)
    assert legacy_effects == staged_effects
    assert runtime._quarantined == proposal.quarantined
    assert runtime._quarantine_halt == proposal.halted
    assert tuple(runtime.incidents) == proposal.incidents
    assert belief.observed_quarantines() == proposal.updated


class ReadOnlyGate:
    """sbox's gate.read: the allow-list builds the GET, FakeBinance answers it."""

    def __init__(self, venue: FakeBinance) -> None:
        self.venue = venue
        self.requests: list[GateReadRequest] = []
        self.kinds: set[Kind] = set()
        self.methods: set[str] = set()

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        del deadline_ns
        self.requests.append(request)
        canonical = venues.build_read(
            Venue.BINANCE, request.segment, request.read_id, dict(request.params)
        )
        self.kinds.add(canonical.kind)
        self.methods.add(canonical.method)
        params = tuple(parse_qsl(canonical.query, keep_blank_values=True))
        reply = self.venue.handle(WireRequest("GET", canonical.path, params))
        return sent(request.request_id, reply.body.decode("utf-8"), reply.status)


class Belief:
    def __init__(self) -> None:
        self.adopted: list[ReconVerdicts] = []

    def local_state(self) -> ReconLocalState:
        return ReconLocalState(
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
            tracked_keys=frozenset({BTC}),
            permissions=permissions(venue=VenueId.BINANCE),
        )

    def adopt(self, verdicts: ReconVerdicts, read: ReadSet) -> None:
        del read
        self.adopted.append(verdicts)

    def update_quarantines(self, quarantines: object) -> None:
        del quarantines

    def surviving_intents(self) -> tuple[()]:
        return ()

    def adopt_algos(self, rows: object) -> None:
        del rows


class Corrected:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock

    def corrected_utc_ns(self) -> int | None:
        return self.clock.now_utc_ns()


@pytest.mark.parametrize("fault", ["none", "adopt-error", "history-cancel"])
def test_fill_response_is_captured_before_later_history_and_retired_with_original_pass(
    fault: str,
) -> None:
    """Actual adapter/FakeBinance timing DATA; no native Store/adoption authority."""
    from trader_domain.venue_ports import VenueReads  # noqa: PLC0415

    venue, clock = world()
    gate = ReadOnlyGate(venue)
    captured: list[tuple[VenueReads, VenueResult[tuple[VenueFill, ...]], int]] = []
    failure = RuntimeError("DECLARED_ADOPTION_DATA_FAILURE")
    cancellation = asyncio.CancelledError("DECLARED_HISTORY_DATA_CANCELLATION")

    class LaterHistory(BinanceReconReads):
        async def orders_since(
            self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
        ) -> VenueResult[tuple[VenueOrder, ...]]:
            assert captured
            assert captured[-1][0] is self
            result = await super().orders_since(
                key, since_ms, until_ms=until_ms, deadline_ns=deadline_ns
            )
            clock.advance_ns(1_000_000_000)
            if fault == "history-cancel":
                raise cancellation
            return result

    class CapturingBelief(Belief):
        async def read_local_state(self) -> ReconLocalState:
            return self.local_state()

        async def read_surviving_intents(self) -> tuple[()]:
            return ()

        def capture_fills(
            self, reader: VenueReads, result: VenueResult[tuple[VenueFill, ...]]
        ) -> object:
            receipt = reader, result, clock.monotonic_ns()
            captured.append(receipt)
            return receipt

        def adopt(self, verdicts: ReconVerdicts, read: ReadSet) -> None:
            receipts = recon.fill_receipts(read)
            assert len(receipts) == len(captured) == 1
            assert receipts[0][0] is captured[0][0]
            assert receipts[0][1] is captured[0][1]
            assert receipts[0][2] is captured[0]
            fills = read.segments[0].fills
            assert fills is not None
            assert captured[0][2] < fills.received_mono_ns
            with pytest.raises(ReconError, match="RECON_FILL_RECEIPT_OWNER_REFUSED"):
                recon.fill_receipts(replace(read))
            if fault == "adopt-error":
                raise failure
            super().adopt(verdicts, read)

    reader = LaterHistory(
        VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
        reader=gate,
        clock=clock,
        listing=LISTING,
    )
    belief = CapturingBelief()
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads={ContractVenue.USD_M: reader},
        clock=clock,
        corrected=Corrected(clock),
        local=belief,
        async_local=belief,
        keys=ReconKeys(),
        boot_id="fill-receipt-data",
    )

    async def scenario() -> None:
        if fault == "none":
            result = await recon.full("FILL_RECEPTION_DATA", boot=True)
            assert result is not None
            assert belief.adopted == [result.verdicts]
        else:
            expected = failure if fault == "adopt-error" else cancellation
            with pytest.raises(type(expected)) as caught:
                await recon.full("FILL_RECEPTION_DATA", boot=True)
            assert caught.value is expected
            assert belief.adopted == []
        assert captured
        assert recon._fill_receipt_read is None
        assert recon._fill_receipts == ()
        assert recon._pass_task is None
        assert gate.methods == {"GET"}
        assert gate.kinds == {Kind.READ}

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", [False, True])
def test_async_report_port_owns_completion_before_adoption_and_retires_on_failure(
    *, fault: bool
) -> None:
    """Generic metadata DATA port; it supplies no native receipt or financial authority."""
    from trader_domain.recon_model import ReportIdentity  # noqa: PLC0415

    venue, clock = world()
    gate = ReadOnlyGate(venue)
    recorded: list[ReportIdentity] = []
    failure = RuntimeError("DECLARED_ASYNC_REPORT_DATA_FAILURE")

    class ForbiddenSyncReports:
        def record(
            self,
            identity: ReportIdentity,
            local: ReconLocalState,
            read: ReadSet,
            verdicts: ReconVerdicts,
        ) -> object:
            del identity, local, read, verdicts
            raise AssertionError("OWNED_ASYNC_REPORT_MUST_NOT_FALL_BACK_TO_SYNC")

    class AsyncBelief(Belief):
        async def read_local_state(self) -> ReconLocalState:
            return self.local_state()

        async def read_surviving_intents(self) -> tuple[()]:
            return ()

        async def record_report(
            self,
            identity: ReportIdentity,
            local: ReconLocalState,
            read: ReadSet,
            verdicts: ReconVerdicts,
        ) -> ReportIdentity:
            assert self.adopted == []
            assert (local.book, local.venue_id) == (read.book, read.venue_id)
            assert (verdicts.book, verdicts.venue_id) == (read.book, read.venue_id)
            assert recon.fill_receipts(read) == ()

            async def foreign_task() -> None:
                with pytest.raises(ReconError, match="RECON_FILL_RECEIPT_OWNER_REFUSED"):
                    recon.fill_receipts(read)

            await asyncio.create_task(foreign_task())
            if fault:
                raise failure
            actual = ReportIdentity(
                identity.report_id + "-owned-data", identity.trigger, identity.scope
            )
            recorded.append(actual)
            return actual

    belief = AsyncBelief()
    reader = BinanceReconReads(
        VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
        reader=gate,
        clock=clock,
        listing=LISTING,
    )
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads={ContractVenue.USD_M: reader},
        clock=clock,
        corrected=Corrected(clock),
        local=belief,
        async_local=belief,
        reports=ForbiddenSyncReports(),
        keys=ReconKeys(),
        boot_id="async-report-data",
    )

    async def scenario() -> None:
        if fault:
            with pytest.raises(RuntimeError) as caught:
                await recon.full("ASYNC_REPORT_DATA", boot=True)
            assert caught.value is failure
            assert belief.adopted == []
            assert recorded == []
        else:
            result = await recon.full("ASYNC_REPORT_DATA", boot=True)
            assert result is not None
            assert len(recorded) == 1
            assert result.report_id == recorded[0].report_id
            assert belief.adopted == [result.verdicts]
        assert recon._fill_receipt_read is None
        assert recon._fill_receipts == ()
        assert recon._pass_task is None

    asyncio.run(scenario())


def test_a_live_full_run_is_reads_only_and_a_foreign_order_freezes_its_symbol() -> None:
    venue, clock = world()
    assert venue.handle(order_request(client_id="web_foreign_one")).status == 200
    gate = ReadOnlyGate(venue)
    readers = {
        segment: BinanceReconReads(
            VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=segment),
            reader=gate,
            clock=clock,
            listing=LISTING,
        )
        for segment in (ContractVenue.USD_M, ContractVenue.COIN_M)
    }
    belief = Belief()
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads=readers,
        clock=clock,
        corrected=Corrected(clock),
        local=belief,
        keys=ReconKeys(),
        boot_id="boot-live-1",
    )
    result = asyncio.run(recon.full("S5_BOOT", boot=True))
    assert result is not None
    assert gate.requests
    assert gate.kinds == {Kind.READ}
    assert gate.methods == {"GET"}
    assert all(request.venue is VenueId.BINANCE for request in gate.requests)
    assert all("web_foreign_one" not in str(request.params) for request in gate.requests)
    foreign = [v for v in result.verdicts.verdicts if v.rule is DriftRule.D3 and v.key == BTC]
    assert foreign
    assert foreign[0].kind is ReconKind.MISMATCH
    assert BTC in result.verdicts.blocked_keys
    assert not result.consistent
    assert result.repairs == ()
    assert belief.adopted == [result.verdicts]


class _UnavailableTradeBindings:
    """Explicit unknown-trade DATA, never an empty restored account."""

    def __init__(self, calls: list[VenueScope]) -> None:
        self.calls = calls

    def binding(self, scope: VenueScope, key: InstrumentKey) -> None:
        assert key.segment is scope.segment
        self.calls.append(scope)

    def fills(self, trade_id: str) -> tuple[()]:
        raise AssertionError(f"unknown trade must not mint fills: {type(trade_id).__name__}")

    def entry_intent(self, scope: VenueScope, key: InstrumentKey, client_id: str) -> None:
        del scope, key, client_id


@asynccontextmanager
async def _actual_scoped_repair_graph(
    current: "RecordsRig",
    settings: "Settings",
) -> (
    "AsyncIterator[tuple[RepairExecutor, tuple[RepairExecutor, ...], "
    "dict[ContractVenue, BinanceReconReads], list[VenueScope]]]"
):
    """Actual native actors/desks/read classes with unknown binding/corrected-time DATA.

    No read, keyed effect, source restoration or native Guard authority is claimed.
    """
    from tests.unit.execution.e12_support import KEYS  # noqa: PLC0415
    from trader.adapters.base.sbox_verbs import SboxGateReader  # noqa: PLC0415
    from trader.execution.protection import ProtectionDesk  # noqa: PLC0415
    from trader.recon.repairs import RepairExecutor  # noqa: PLC0415
    from trader.sys.service.recon_runtime import bind_native_repair_scopes  # noqa: PLC0415
    from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener  # noqa: PLC0415

    calls: list[VenueScope] = []
    profiles, openers, children = [], [], []
    readers: dict[ContractVenue, BinanceReconReads] = {}
    try:
        for scope, engine in current.owner._engine_scopes.items():
            profile = NativeImageChannelProfile(settings, current.risk.runtime.clock)
            opener = NativeReadOpener(
                current.risk.runtime.clock, profile_source=profile, purpose="gate.read"
            )
            profiles.append(profile)
            openers.append(opener)
            reader = BinanceReconReads(
                scope,
                reader=SboxGateReader(opener, current.risk.runtime.clock),
                clock=current.risk.runtime.clock,
                listing={},
            )
            readers[scope.segment] = reader
            desk = ProtectionDesk(
                clock=current.risk.runtime.clock, writer=engine, reads=reader, keys=KEYS
            )
            children.append(
                RepairExecutor(
                    clock=current.risk.runtime.clock,
                    writer=engine,
                    desk=desk,
                    bindings=_UnavailableTradeBindings(calls),
                    handoff_ms=KEYS.handoff_ms,
                )
            )
        root = bind_native_repair_scopes(tuple(children))
        yield root, tuple(children), readers, calls
    finally:
        for opener in openers:
            await opener.close()
        for profile in profiles:
            await profile.close()


@pytest.mark.parametrize(
    "mode", ["order", "replaced-clock", "frozen-scope", "source-map", "service-custody"]
)
def test_actual_native_scoped_repairs_keep_global_order_and_one_venue_lifetime(  # noqa: PLR0915 -- Preserve native actor/read/source and all cleanup in one witness.
    tmp_path: Path,
    mode: str,
) -> None:
    """Native ownership/routing with explicit unavailable trade/read DATA, no effects."""
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415
    from tests.unit.service.test_order_records import compose_records  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415
    from trader.recon.recon import ReconError  # noqa: PLC0415
    from trader.recon.repairs import RepairResult  # noqa: PLC0415
    from trader.sys.service.recon_runtime import (  # noqa: PLC0415
        NativeReconHeldError,
        NativeReconRuntime,
        bind_native_repair_scopes,
    )
    from trader.sys.venues.registry import RetainedAccountReader  # noqa: PLC0415
    from trader_domain.recon_model import RepairAction, RepairKind  # noqa: PLC0415
    from trader_domain.venue_models import OrderStore  # noqa: PLC0415

    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        inverse = VenueScope(
            book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.COIN_M
        )

        async def scenario() -> None:  # noqa: PLR0915 -- One complete native ownership and refusal case.
            async with (
                compose_records(
                    settings, risk, evaluate=False, additional_scopes=(inverse,)
                ) as current,
                _actual_scoped_repair_graph(current, settings) as parts,
            ):
                root, children, readers, calls = parts
                usd = current.engine._writes.scope
                usd_key = InstrumentKey(usd.segment, "BTCUSDT")
                coin_key = InstrumentKey(inverse.segment, "BTCUSD_PERP")
                foreign = VenueScope(
                    book=RiskBook.LIVE, venue_id=VenueId.OKX, segment=ContractVenue.OKX_SWAP
                )
                actions = (
                    RepairAction(RepairKind.REDUCE_EXCESS, inverse, coin_key, None, Decimal(1)),
                    RepairAction(RepairKind.CANCEL_BY_ID, usd, usd_key, "foreign", None),
                    RepairAction(RepairKind.PROTECT, usd, usd_key, None, None),
                    RepairAction(RepairKind.LIQ_REDUCE, usd, usd_key, None, None),
                    RepairAction(RepairKind.EMERGENCY_CLOSE, inverse, coin_key, None, None),
                    RepairAction(RepairKind.PROTECT, foreign, None, None, None),
                )
                verdicts = ReconVerdicts(
                    book=RiskBook.LIVE,
                    venue_id=VenueId.BINANCE,
                    as_of_utc_ns=risk.runtime.clock.now_utc_ns(),
                    verdicts=(),
                    blocked_keys=frozenset(),
                    account_entry_hold=True,
                    ntc=(),
                    halted=False,
                    void_live_authorization=False,
                    actions=actions,
                    read_keys=(),
                )
                read = ReadSet(
                    book=RiskBook.LIVE,
                    venue_id=VenueId.BINANCE,
                    boot_id=current.records._kernel_boot,
                    started_mono_ns=risk.runtime.clock.monotonic_ns(),
                    observed_mono_ns=risk.runtime.clock.monotonic_ns(),
                    as_of_utc_ns=risk.runtime.clock.now_utc_ns(),
                    full=False,
                    segments=(),
                    sbox_sent_cids=frozenset(),
                )
                before = risk.durable.repository.financial_snapshot()
                if mode == "order":
                    outcomes = await root.execute(verdicts, read, trigger="fixture")
                    assert tuple(item.kind for item in outcomes) == (
                        RepairKind.PROTECT,
                        RepairKind.EMERGENCY_CLOSE,
                        RepairKind.PROTECT,
                        RepairKind.LIQ_REDUCE,
                        RepairKind.REDUCE_EXCESS,
                        RepairKind.CANCEL_BY_ID,
                    )
                    assert calls == [usd, inverse, usd, inverse]
                    assert outcomes[2].result is RepairResult.HELD
                    assert all(
                        item.result is RepairResult.REFUSED
                        for i, item in enumerate(outcomes)
                        if i not in (2, 5)
                    )
                    assert outcomes[5].result is RepairResult.HELD
                    assert outcomes[5].detail == "TARGET_NOT_IN_READ"
                    assert (
                        await root.adopt_and_verify(foreign, usd_key)
                    ).result is RepairResult.HELD
                    assert (
                        await children[1].cancel_by_client_id(
                            usd,
                            usd_key,
                            risk.world.inputs.instruments[0].family,
                            "foreign",
                            OrderStore.ORDER,
                            entry=True,
                        )
                    ).result is RepairResult.HELD
                elif mode == "replaced-clock":
                    child = children[1]
                    original = child._clock
                    child._clock = ManualClock(original.now_utc_ns(), original.monotonic_ns())
                    try:
                        with pytest.raises(ReconError, match="REPAIR_SCOPED_CHILD_CHANGED"):
                            await root.execute(verdicts, read, trigger="fixture")
                        assert calls == []
                    finally:
                        child._clock = original
                elif mode == "service-custody":
                    engine = current.engine
                    original_owner = engine._settlement
                    engine._settlement = None
                    try:
                        with pytest.raises(
                            NativeReconHeldError, match="NATIVE_REPAIR_ENGINE_REQUIRED"
                        ):
                            bind_native_repair_scopes(children)
                        assert calls == []
                    finally:
                        engine._settlement = original_owner
                elif mode == "frozen-scope":
                    with pytest.raises(ReconError, match="REPAIR_SCOPE_BINDING_REFUSED"):
                        root.bind_scopes(())
                    with pytest.raises(ReconError, match="EXPLICIT_SCOPED_DESK_REQUIRED"):
                        _ = root.desk
                    assert root.desks == tuple(item._desk for item in children)
                else:
                    keys = ReconKeys.from_settings(
                        settings,
                        settle_window_ms=settings.get(EXEC_SETTLE_WINDOW_MS),
                        indeterminate_recheck_ms=settings.get(EXEC_INDETERMINATE_RECHECK_MS),
                        reduce_only_attempts=settings.get(EXEC_RETRY_REDUCE_ONLY_ATTEMPTS),
                    )
                    account = RetainedAccountReader(
                        venue=VenueId.BINANCE,
                        clock=risk.runtime.clock,
                        max_age_ms=keys.account_max_age_ms,
                    )

                    class NoCorrectedTime:
                        def corrected_utc_ns(self) -> None:
                            return None

                    lane = NativeReconRuntime(
                        settings,
                        risk.runtime,
                        risk.durable,
                        current.records._machine,
                        book=RiskBook.LIVE,
                        venue_id=VenueId.BINANCE,
                        reads=readers,
                        corrected=NoCorrectedTime(),
                        boot_id=current.records._kernel_boot,
                        desk=root.desks,
                        repairs=root,
                        account=account,
                    )
                    try:
                        await lane.start(execution=current.owner)
                        assert len(lane.local._owned_desks) == 2
                        assert lane.local._desks_frozen
                        with pytest.raises(NativeReconHeldError, match="DESK_REGISTRATION_CLOSED"):
                            lane.local.bind_desk(root.desks[0], execution=current.owner)
                        with pytest.raises(
                            NativeReconHeldError, match="EXPLICIT_SCOPED_DESK_REQUIRED"
                        ):
                            _ = lane.desk
                        scope, original_desk = lane.local._owned_desks[0]
                        lane.local._desks[scope] = root.desks[1]
                        try:
                            with pytest.raises(NativeReconHeldError, match="DESK_MAP_CHANGED"):
                                lane.local.local_state()
                        finally:
                            lane.local._desks[scope] = original_desk
                    finally:
                        await lane.close()
                assert risk.durable.repository.financial_snapshot() == before
                assert current.owner._users == {}

        asyncio.run(scenario())


def test_native_unfilled_source_retains_first_fill_worker_and_never_claims_restoration(
    tmp_path: Path,
) -> None:
    """Actual native worker/retirement; unavailable read/Clock DATA is not restoration."""
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415
    from tests.unit.service.test_order_records import compose_records  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415
    from trader.sys.service.recon_runtime import NativeReconRuntime  # noqa: PLC0415
    from trader.sys.venues.registry import RetainedAccountReader  # noqa: PLC0415
    from trader_domain.risk_codes import RiskCode  # noqa: PLC0415

    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:

        async def scenario() -> None:
            async with (
                compose_records(settings, risk, evaluate=False) as current,
                _actual_scoped_repair_graph(current, settings) as parts,
            ):
                repairs, _children, readers, calls = parts
                keys = ReconKeys.from_settings(
                    settings,
                    settle_window_ms=settings.get(EXEC_SETTLE_WINDOW_MS),
                    indeterminate_recheck_ms=settings.get(EXEC_INDETERMINATE_RECHECK_MS),
                    reduce_only_attempts=settings.get(EXEC_RETRY_REDUCE_ONLY_ATTEMPTS),
                )
                account = RetainedAccountReader(
                    venue=VenueId.BINANCE,
                    clock=risk.runtime.clock,
                    max_age_ms=keys.account_max_age_ms,
                )

                class UnavailableCorrectedTime:
                    def corrected_utc_ns(self) -> None:
                        return None

                lane = NativeReconRuntime(
                    settings,
                    risk.runtime,
                    risk.durable,
                    current.records._machine,
                    book=RiskBook.LIVE,
                    venue_id=VenueId.BINANCE,
                    reads=readers,
                    corrected=UnavailableCorrectedTime(),
                    boot_id=current.records._kernel_boot,
                    desk=repairs.desks,
                    repairs=repairs,
                    account=account,
                )
                before = risk.durable.repository.financial_snapshot()
                try:
                    await lane.start(execution=current.owner)
                    observed = await lane.local.read_local_state()
                    assert observed.trades == ()
                    assert observed.orders == ()
                    assert observed.ntc == (RiskCode.RECONCILIATION_PENDING,)
                    assert calls == []
                    assert account.account(RiskBook.LIVE, VenueId.BINANCE) is None
                    jobs = lane.local._owned_jobs
                    assert jobs is not None
                    assert not jobs.uncollected
                    assert not jobs.pending
                    pool_was_reaped = jobs.physical_reaped
                    assert not pool_was_reaped
                    assert risk.durable.repository.financial_snapshot() == before
                finally:
                    await lane.close()
                assert lane.local._closed
                assert jobs.physical_reaped
                assert current.owner._users == {}

        asyncio.run(scenario())


def test_native_source_refuses_missing_registered_scope_before_worker_allocation(
    tmp_path: Path,
) -> None:
    """Actual sealed two-scope owner; one desk cannot prove the whole venue inventory."""
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415
    from tests.unit.service.test_order_records import compose_records  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415
    from trader.sys.service.recon_runtime import NativeReconHeldError, NativeReconRuntime  # noqa: PLC0415
    from trader.sys.venues.registry import RetainedAccountReader  # noqa: PLC0415

    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        coin = VenueScope(
            book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.COIN_M
        )

        async def scenario() -> None:
            async with (
                compose_records(
                    settings, risk, evaluate=False, additional_scopes=(coin,)
                ) as current,
                _actual_scoped_repair_graph(current, settings) as parts,
            ):
                repairs, _children, readers, calls = parts
                keys = ReconKeys.from_settings(
                    settings,
                    settle_window_ms=settings.get(EXEC_SETTLE_WINDOW_MS),
                    indeterminate_recheck_ms=settings.get(EXEC_INDETERMINATE_RECHECK_MS),
                    reduce_only_attempts=settings.get(EXEC_RETRY_REDUCE_ONLY_ATTEMPTS),
                )
                account = RetainedAccountReader(
                    venue=VenueId.BINANCE,
                    clock=risk.runtime.clock,
                    max_age_ms=keys.account_max_age_ms,
                )

                class UnavailableCorrectedTime:
                    def corrected_utc_ns(self) -> None:
                        return None

                lane = NativeReconRuntime(
                    settings,
                    risk.runtime,
                    risk.durable,
                    current.records._machine,
                    book=RiskBook.LIVE,
                    venue_id=VenueId.BINANCE,
                    reads=readers,
                    corrected=UnavailableCorrectedTime(),
                    boot_id=current.records._kernel_boot,
                    desk=repairs.desks,
                    repairs=repairs,
                    account=account,
                )
                before = risk.durable.repository.financial_snapshot()
                try:
                    lane.local.bind_desk(repairs.desks[0], execution=current.owner)
                    assert len(current.owner._engine_scopes) == 2
                    with pytest.raises(
                        NativeReconHeldError, match="COMPLETE_NATIVE_DESKS_REQUIRED"
                    ):
                        await lane.local.start(settings)
                    assert lane.local._jobs is None
                    assert lane.local._owned_jobs is None
                    registration_was_frozen = lane.local._desks_frozen
                    assert not registration_was_frozen
                    # No worker or effect started: finish private construction,
                    # then start the one complete source, not a second source.
                    lane.local.bind_desk(repairs.desks[1], execution=current.owner)
                    await lane.local.start(settings)
                    assert len(lane.local._owned_desks) == 2
                    assert lane.local._desks_frozen
                    observed = await lane.local.read_local_state()
                    assert observed.orders == ()
                    assert observed.trades == ()
                    assert account.account(RiskBook.LIVE, VenueId.BINANCE) is None
                    assert calls == []
                    assert risk.durable.repository.financial_snapshot() == before
                finally:
                    await lane.close()
                assert lane.local._closed
                assert current.owner._users == {}

        asyncio.run(scenario())


@pytest.mark.parametrize("actor_kind", ["primary", "system"])
def test_native_local_census_refuses_actual_live_actor_until_original_leave(
    tmp_path: Path, actor_kind: str
) -> None:
    """Real native task ownership is not an empty-work DTO or a restored account."""
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415
    from tests.unit.service.test_order_records import compose_records  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415

    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:

        async def scenario() -> None:
            async with compose_records(settings, risk, evaluate=False) as current:
                before = risk.durable.repository.financial_snapshot()
                current.owner.check_local_idle()
                if actor_kind == "primary":
                    current.owner.enter_primary(current.engine)
                else:
                    current.owner.enter_system(current.engine)
                try:
                    with pytest.raises(RuntimeError, match="ASYNC_OMS_LOCAL_WORK_HELD"):
                        current.owner.check_local_idle()
                    assert asyncio.current_task() in current.owner._users
                    assert risk.durable.repository.financial_snapshot() == before
                finally:
                    current.owner.leave(current.engine)
                current.owner.check_local_idle()
                assert current.owner._users == {}
                assert risk.durable.repository.financial_snapshot() == before

        asyncio.run(scenario())


@pytest.mark.parametrize("fault", [False, True])
def test_owned_pass_capture_precedes_history_eviction_and_retires_actual_task(
    *, fault: bool
) -> None:
    """Actual generic pass ordering; the DATA observer grants no native authority."""
    venue, clock = world()
    gate = ReadOnlyGate(venue)
    captured: list[ReadSet] = []
    original_positions: list[tuple[object, object]] = []
    retired: list[object] = []
    failure = RuntimeError("DECLARED_CAPTURE_FAILURE")

    class PositionObserver:
        def capture_positions(self, reader: object, result: object) -> None:
            original_positions.append((reader, result))

        def facts(self, read: ReadSet) -> None:
            del read  # Observations grant no account facts or native authority.

    class CapturingBelief(Belief):
        observed: ReconLocalState | None = None

        async def read_local_state(self) -> ReconLocalState:
            self.observed = self.local_state()
            return self.observed

        async def read_surviving_intents(self) -> tuple[()]:
            return ()

        def capture_pass(
            self,
            observed_local: ReconLocalState,
            judged_local: ReconLocalState,
            read: ReadSet,
            verdicts: ReconVerdicts,
            targets: frozenset[InstrumentKey],
        ) -> None:
            assert observed_local is self.observed
            assert targets == frozenset({BTC})
            assert judged_local.previous_reads == tuple(captured)
            assert (verdicts.book, verdicts.venue_id) == (read.book, read.venue_id)
            positions = recon.position_receipts(read)
            assert len(positions) == 1
            actual_reader, actual_result, supplement = positions[0]
            assert actual_reader is reader
            packet = read.segment(reader.scope)
            assert packet is not None
            assert packet.positions is not None
            assert original_positions[-1][0] is actual_reader
            assert original_positions[-1][1] is actual_result
            assert packet.positions.result == actual_result
            assert packet.positions.result is not actual_result
            assert supplement is None
            assert recon.fill_receipts(read) == ()
            # Original history has not yet been changed by this current read.
            assert recon._ordered_history(("FULL",), read.started_mono_ns) == tuple(captured)
            captured.append(read)
            if fault:
                raise failure

        def retire_pass(self) -> None:
            assert recon._pass_task is asyncio.current_task()
            retired.append(recon._pass_task)

    belief = CapturingBelief()
    reader = BinanceReconReads(
        VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
        reader=gate,
        clock=clock,
        listing=LISTING,
    )
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads={ContractVenue.USD_M: reader},
        clock=clock,
        corrected=Corrected(clock),
        local=belief,
        async_local=belief,
        keys=ReconKeys(),
        boot_id="capture-pass-data",
        projection=PositionObserver(),
    )

    async def scenario() -> None:
        if fault:
            with pytest.raises(RuntimeError) as caught:
                await recon.full("CAPTURE_DATA", boot=True)
            assert caught.value is failure
            assert belief.adopted == []
            assert len(captured) == 1
            assert len(retired) == 1
        else:
            first = await recon.full("CAPTURE_DATA", boot=True)
            assert first is not None
            clock.advance_ns(1_000_000)
            second = await recon.full("CAPTURE_DATA")
            assert second is not None
            assert captured == [first.read, second.read]
            assert len(retired) == 2
            assert belief.adopted == [first.verdicts, second.verdicts]
        assert recon._pass_task is None
        assert recon._position_receipt_read is None
        assert recon._fill_receipt_read is None

    asyncio.run(scenario())
