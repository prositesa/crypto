"""SI9 lost-PRIMARY witness: temporary SafeBox stop, Core FULL account recovery, restart.

Requirements: P5S06-ORPHAN-POSITION-AUTO-20261127 with its 2026-12-01 clarification,
P6-ORPHAN-TEMP-PROTECT-BRAIN-REVIEW-20261201 and the si-design ADDENDUM
P5S06-LOST-PRIMARY-SI9-AUTO-RECOVERY-20261127. This replaces the deleted ``[filled-no-stop]``
node of tests/hardening/h2/test_lost_primary_commit.py; its measured RED
DIAG-P5-LOST-PRIMARY-3328115-XB stays the history.

One E6 Binance account model (FakeBinance) is the only venue. A PRIMARY of 0.01 is sent once
and fills 0.01 or 0.005. Every record of it is lost before any stop exists: the Core Store never
holds it and the gate journal that held its SENT row is gone (the ``own-entry`` form), or no
surviving record ever named its client id, which has no own prefix (the ``no-prefix`` form).
The production SafeBox Guard (``compose_guard`` with the production config, an empty economic
ledger and no B1 star) runs the gate protect phase. Core FULL recon then runs over the native
gate-read channel inside the real OMS records composition. Finally the SafeBox and the Core
restart on the same durable files and the Core reads the venue orders and fills again.
"""

import asyncio
import json
import shutil
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, cast
from urllib.parse import parse_qsl

import pytest

from tests.contract.venue.fixtures import order_request, world
from tests.contract.venue.wire_facts import WireReply, WireRequest
from tests.safebox import guard_support as gs
from tests.safebox.gate.fakes import BOOT_A, BOOT_B, Events, FakeClock, known_clocks, own_id
from tests.unit.adapters.binance.test_recon_reads import LISTING
from tests.unit.execution.test_reservations_handoff import (
    FixtureTime,
    HandoffRig,
    HandoffSource,
    clock_config,
)
from tests.unit.recon.test_primary_recovery import OneWayGate
from tests.unit.recon.test_recon_fakebinance import Corrected
from tests.unit.risk.test_engine_evaluate import RELEASE
from tests.unit.service.lost_primary_guard_support import GuardExchange
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_lost_primary_native import AccountFrame
from tests.unit.service.test_order_records import compose_records
from tests.unit.store.test_order_machine import SETTLE_NS, native_machine_risk
from trader.adapters.base.sbox_verbs import SboxGateReader
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.config import keys
from trader.recon.recon import Recon, ReconKeys, ReconPass
from trader.risk.engine import RiskEngine
from trader.store import core_database_settings
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.recon_runtime import NativeReconRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader.sys.venues.registry import RetainedAccountReader
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.recon_model import ProtectionJoin, ReconLocalState, protection_join
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox import sbx
from trader_safebox.codes import GuardCode
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.gate.server import (
    Delivered,
    ProtectError,
    Undelivered,
    VenueRestore,
    protect,
)
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.economic_state import EconomicStore
from trader_safebox.guard.position_risk import PositionRiskFacts, TemporaryStop
from trader_safebox.guard.shell import (
    GUARD_READS,
    GuardProtectSteps,
    GuardShell,
    ReadRow,
    ShellParts,
    compose_guard,
)
from trader_safebox.guard.staleness import freshness_refusal
from trader_safebox.guard.view import ReadKind
from trader_safebox.ledger import Ledger
from trader_safebox.venues.common import CanonicalRequest
from trader_safebox.wire import FaultPhase, Venue

if TYPE_CHECKING:
    from trader.config.settings import Settings
    from trader_safebox.guard.backstops import SqliteStars

NS_PER_S = 1_000_000_000
SYMBOL = "BTCUSDT"
BOOK = RiskBook("LIVE")
ACCOUNT = VenueId("BINANCE")
BTC = InstrumentKey(ContractVenue.USD_M, SYMBOL)


class GuardSignedReads:
    """The production Guard's signed-read seam, answered by the same E6 account."""

    def __init__(self, exchange: GuardExchange) -> None:
        self.exchange = exchange
        self.paths: list[str] = []

    def ready(self, venue: Venue) -> bool:
        return self.exchange.ready(venue)

    def read(
        self, venue: Venue, request: CanonicalRequest, *, sign_basis_ms: int
    ) -> Delivered | Undelivered:
        del sign_basis_ms
        if not self.exchange.ready(venue) or request.method != "GET":
            return Undelivered(FaultPhase.CONNECT)
        self.paths.append(request.path)
        params = MappingProxyType(dict(parse_qsl(request.query, keep_blank_values=True)))
        row = ReadRow(segment=request.segment, path=request.path, params=params)
        answer = self.exchange.read(venue, row)
        return Delivered(answer.status, dict(answer.headers), answer.body)


class ObservedProtectSteps(GuardProtectSteps):
    """The production protect steps. Restore's temporary risk is read when restore returns,
    because an acknowledged stop retires that entry (shell.py, after ``writer.place``)."""

    def __init__(self, shell: GuardShell) -> None:
        super().__init__(shell)
        self.temporary: tuple[PositionRiskFacts, TemporaryStop] | None = None

    def restore(self, venue: Venue) -> VenueRestore:
        state = super().restore(venue)
        if venue is Venue.BINANCE:
            self.temporary = self._shell._temporary_risk.get((venue, SYMBOL))
        return state


@dataclass(frozen=True)
class GuardRun:
    """What one production protect phase left behind, read before its files close."""

    stars_before: tuple[tuple[Venue, str], ...]
    temporary: tuple[PositionRiskFacts, TemporaryStop] | None
    events: tuple[tuple[str, dict[str, str | int]], ...]
    entry_refusal: GuardCode | None
    declarations: tuple[Decimal, ...]
    read_paths: tuple[str, ...]


@dataclass(frozen=True)
class CoreRun:
    """One Core FULL pass on the native channel, with the Store's views around it."""

    held_before: RiskCode | None
    before: ReconLocalState
    report: ReconPass
    restored: ReconLocalState
    joins: tuple[ProtectionJoin, ...]
    incidents: tuple[str, ...]


def _guard_protect_phase(
    path: Path, exchange: GuardExchange, journal: Journal, at_ns: int
) -> GuardRun:
    """Compose the production Guard over durable SafeBox files and run the gate protect phase."""
    clock = FakeClock(utc_ns=at_ns)
    events = Events()
    reads = GuardSignedReads(exchange)
    ledger = Ledger(path / "sbox.sqlite", clock=clock)
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=path / "stars.sqlite")
    shell = compose_guard(
        config,
        ShellParts(
            journal=journal,
            dispatcher=exchange,
            reader=reads,
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=events,
            clock=clock,
            streams={},
            economic_ledger=ledger,
        ),
    )
    try:
        assert config.meta == {}
        stars_before = shell.b1.stars().known()
        steps = ObservedProtectSteps(shell)
        try:
            protect(journal, steps)
        except ProtectError as error:
            error.add_note(f"SafeBox events {events.rows!r}; Guard reads {reads.paths!r}")
            raise
        # G3's freshness part of a RISK_INCREASING request on this symbol (rules.py).
        item = shell.runtime.venues[Venue.BINANCE]
        with shell.runtime.locked():
            freshness = shell.runtime._freshness(item, SYMBOL, shell.now_ns())
        return GuardRun(
            stars_before=stars_before,
            temporary=steps.temporary,
            events=tuple(events.rows),
            entry_refusal=freshness_refusal(Venue.BINANCE, freshness),
            declarations=EconomicStore(ledger).entry_stops(Venue.BINANCE, "USD_M", SYMBOL),
            read_paths=tuple(reads.paths),
        )
    finally:
        cast("SqliteStars", shell.b1.stars()).close()
        ledger.close()


async def _core_full_pass(
    settings: "Settings",
    rig: HandoffRig,
    exchange: OneWayGate,
    journal: Journal,
    monkeypatch: pytest.MonkeyPatch,
) -> CoreRun:
    """One Core lifetime: native gate reads, the OMS records owner and one boot FULL."""
    clock = rig.runtime.clock
    assert type(clock) is ManualClock

    async def open_model(opener: NativeReadOpener, *, deadline_ns: int) -> AccountFrame:
        return AccountFrame(exchange, journal, opener._purpose, deadline_ns)

    monkeypatch.setattr(NativeReadOpener, "open", open_model)
    profile = NativeImageChannelProfile(settings, clock)
    read = NativeReadOpener(clock, profile_source=profile, purpose="gate.read")
    status = NativeReadOpener(clock, profile_source=profile, purpose="write.status")
    gate = SboxGateReader(read, clock, status_opener=status)
    policy = ReconKeys.from_settings(
        settings,
        settle_window_ms=settings.get(keys.EXEC_SETTLE_WINDOW_MS),
        indeterminate_recheck_ms=settings.get(keys.EXEC_INDETERMINATE_RECHECK_MS),
        reduce_only_attempts=settings.get(keys.EXEC_RETRY_REDUCE_ONLY_ATTEMPTS),
    )
    account_reads = RetainedAccountReader(
        venue=ACCOUNT, clock=clock, max_age_ms=policy.account_max_age_ms
    )
    reader = BinanceReconReads(
        VenueScope(book=BOOK, venue_id=ACCOUNT, segment=ContractVenue.USD_M),
        reader=gate,
        clock=clock,
        listing=LISTING,
    )
    try:
        async with compose_records(settings, rig, evaluate=False) as current:
            machine = current.records._machine
            source = NativeLocalStateSource(
                rig.runtime, rig.durable, machine, book=BOOK, venue_id=ACCOUNT
            )
            recon = Recon(
                book=BOOK,
                venue_id=ACCOUNT,
                reads={ContractVenue.USD_M: reader},
                clock=clock,
                corrected=Corrected(clock),
                local=source,
                keys=policy,
                boot_id=machine.boot_id,
                account=account_reads,
                async_local=source,
            )
            source.bind_recon(recon, account_reads, settings=settings)
            await source.start(settings)
            try:
                before = await source.read_local_state()
                held = recon.entry_code(BTC)
                report = await recon.full("S5_BOOT", boot=True, execute=False)
                assert report is not None, recon.incidents
                restored = await source.read_local_state()
                joins = tuple(
                    protection_join(restored, report.read, item.order.key)
                    for item in restored.recovered
                )
                return CoreRun(held, before, report, restored, joins, tuple(recon.incidents))
            finally:
                await source.quiesce()
    finally:
        await read.close()
        await status.close()
        await profile.close()


def _posts(sent: list[WireRequest], path: str) -> list[dict[str, str]]:
    return [dict(item.params) for item in sent if item.method == "POST" and item.path == path]


def _not_matched(run: CoreRun) -> list[tuple[str, str, str | None]]:
    return [
        (row.rule.value, row.kind.value, row.table_row)
        for row in run.report.verdicts.verdicts
        if row.kind.value != "MATCH"
    ]


@pytest.mark.parametrize(
    ("client_form", "quantity"),
    [
        pytest.param("own-entry", "0.01", id="own-entry-full-fill"),
        pytest.param("own-entry", "0.005", id="own-entry-partial-fill"),
        pytest.param("no-prefix", "0.01", id="no-prefix-full-fill"),
        pytest.param("no-prefix", "0.005", id="no-prefix-partial-fill"),
    ],
)
def test_lost_primary_temporary_stop_account_recovery_and_restart(  # noqa: PLR0915 -- One venue, SafeBox and Core lifetime pair with its restart.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client_form: str, quantity: str
) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "core"
    directory.mkdir(mode=0o700)
    safebox = tmp_path / "safebox"
    safebox.mkdir(mode=0o700)
    gate_path = safebox / "journal"
    gate_path.mkdir(mode=0o700)
    lost_path = tmp_path / "lost-journal"
    lost_path.mkdir(mode=0o700)
    venue, venue_clock = world()
    sent: list[WireRequest] = []
    handle = venue.handle

    def recorded(request: WireRequest) -> WireReply:
        sent.append(request)
        return handle(request)

    monkeypatch.setattr(venue, "handle", recorded)
    exchange = OneWayGate(venue)
    guarded = GuardExchange(venue)
    filled = Decimal(quantity)
    client = own_id("ent") if client_form == "own-entry" else "account-entry-without-own-prefix"

    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = risk.runtime.clock
        assert type(clock) is ManualClock
        venue_clock.step_utc_ns(clock.now_utc_ns() - venue_clock.now_utc_ns())
        # The one PRIMARY send. Only the own-entry form had a gate journal row, now lost.
        lost = Journal(lost_path, boot_id=BOOT_A, clock=FakeClock())
        try:
            key = WriteKey("BINANCE", "USD_M", SYMBOL, client)
            if client_form == "own-entry":
                lost.record(key, client, WriteState("INTENT"), action=WriteAction("PLACE"))
            placed = venue.handle(order_request(client_id=client))
            assert placed.status == 200
            original = placed.body.decode("utf8")
            order_id = json.loads(original)["orderId"]
            if client_form == "own-entry":
                lost.record(
                    key,
                    client,
                    WriteState("SENT"),
                    action=WriteAction("PLACE"),
                    status=placed.status,
                    body=original,
                )
        finally:
            lost.close()
        venue.fill(order_id, quantity, "60000", commission="0.01", commission_asset="USDT")
        (native_fill,) = venue.fills
        guarded.post_commission(
            str(native_fill["id"]), Decimal("0.01"), clock.now_utc_ns() // 1_000_000
        )
        assert venue.positions["fapi", SYMBOL] == Fraction(quantity)
        assert not venue.algos
        shutil.rmtree(lost_path)
        assert not lost_path.exists()

        clock.advance_ns(2 * NS_PER_S)
        venue_clock.advance_ns(2 * NS_PER_S)
        journal = Journal(gate_path, boot_id=BOOT_B, clock=FakeClock())
        try:
            assert journal.status(client, BOOT_A).kind.value == "UNKNOWN"
            # (1) The SafeBox protect phase, before any Core read.
            first = _guard_protect_phase(safebox, guarded, journal, clock.now_utc_ns())
            assert first.stars_before == ()
            assert first.declarations == ()
            assert "/fapi/v1/userTrades" not in first.read_paths
            assert "/fapi/v1/income" not in first.read_paths
            assert len(_posts(sent, "/fapi/v1/algoOrder")) == 1
            (stop,) = venue.algos.values()
            assert stop.status == "NEW"
            answer = guarded.read(Venue.BINANCE, GUARD_READS[Venue.BINANCE][ReadKind.PROTECT])
            assert answer.status == 200
            (observed,) = json.loads(answer.body)
            guard_cid = str(observed["clientAlgoId"])
            guard_stop_id = str(observed["algoId"])
            trigger = Decimal(str(observed["triggerPrice"]))
            assert guard_cid.startswith("gps")
            assert guard_stop_id == str(stop.identity)
            assert observed["symbol"] == SYMBOL
            assert observed["side"] == "SELL"
            assert observed["positionSide"] == "BOTH"
            assert observed["orderType"] == "STOP_MARKET"
            assert observed["workingType"] == "MARK_PRICE"
            assert observed["algoStatus"] == "NEW"
            # Reduce-only cover of exactly the actual filled position.
            assert venue.positions["fapi", SYMBOL] == Fraction(quantity)
            assert observed["closePosition"] is True or (
                observed["reduceOnly"] is True and Decimal(str(observed["quantity"])) == filled
            )
            assert Fraction(trigger) < venue.mark["fapi", SYMBOL]
            # The temporary risk-governed path: actual venue facts, no declaration.
            assert first.temporary is not None, first.events
            facts, _chosen = first.temporary
            assert facts.quantity == filled
            assert facts.entry == Decimal(60000)
            assert facts.mark == Decimal(60000)
            actual_w = (
                Fraction(filled)
                * Fraction(facts.quantity_multiplier)
                * (
                    abs(Fraction(facts.entry) - Fraction(trigger))
                    + Fraction(facts.fee) * (Fraction(facts.entry) + Fraction(trigger))
                    + Fraction(facts.slippage) * Fraction(trigger)
                )
            )
            assert actual_w <= Fraction(facts.equity) * Fraction(facts.risk_fraction)
            assert [kind for kind, _ in first.events].count("GUARD_TEMP_STOP_RISK") == 1
            risk_rows = [
                fields
                for kind, fields in first.events
                if kind in {"GUARD_TEMP_STOP_RISK", "GUARD_TEMP_STOP_RISK_RECHECK"}
            ]
            assert all(row["symbol"] == SYMBOL for row in risk_rows)
            assert all(row["history"] == "UNKNOWN" for row in risk_rows)
            # The placed trigger is the latest risk-governed temporary price.
            assert Decimal(str(risk_rows[-1]["price"])) == trigger, first.events
            assert ("GUARD_TEMP_STOP_BRAIN_REVIEW", {"venue": "BINANCE"}) in first.events
            # Entries are held while the position's records are not coherent.
            assert first.entry_refusal is GuardCode.UNRESTORED

            # (2) Core FULL rebuilds the bot-account exposure from venue orders and fills.
            core = asyncio.run(_core_full_pass(settings, risk, exchange, journal, monkeypatch))
            assert core.held_before is not None
            assert not core.before.orders
            assert not core.before.journal_clients
            assert not core.before.recovered
            assert len(core.restored.recovered) == 1, (core.incidents, _not_matched(core))
            (exposure,) = core.restored.recovered
            assert exposure.origin == "RECOVERED_ACCOUNT"
            assert exposure.original_response is None
            assert exposure.order.order_id == str(order_id)
            assert exposure.order.client_id == client
            assert exposure.position.signed_quantity == filled
            assert [(fill.order_id, fill.quantity) for fill in exposure.fills] == [
                (str(order_id), filled)
            ]
            assert exposure.working_stop is not None, _not_matched(core)
            assert exposure.working_stop.row.client_id == guard_cid
            assert exposure.working_stop.row.algo_id == guard_stop_id
            (joined,) = core.joins
            assert joined.kind.value == "VERIFIED", _not_matched(core)
            assert joined.stop_price == trigger
            assert any(
                row.rule.value == "D9"
                and row.kind.value == "MATCH"
                and row.key == exposure.position.key
                and row.table_row == "RC-P01"
                for row in core.report.verdicts.verdicts
            ), _not_matched(core)
            assert not any(
                action.kind.value == "CANCEL_BY_ID" and action.target_id == guard_stop_id
                for action in core.report.verdicts.actions
            )
            assert (exposure.position.key, exposure.fills[0].trade_id) in core.restored.fill_ids
        finally:
            journal.close()
        financial_digest = risk.durable.repository._digest
        stamp = clock.now_utc_ns()
        wait_ms = risk.runtime.journal_timeout_ms
        risk_world = risk.world

    # (3) Restart: the SafeBox first, then the Core on the same durable files.
    restart_ns = stamp + 2 * NS_PER_S
    venue_clock.advance_ns(2 * NS_PER_S)
    journal = Journal(gate_path, boot_id=BOOT_A, clock=FakeClock())
    try:
        second = _guard_protect_phase(safebox, guarded, journal, restart_ns)
        assert len(_posts(sent, "/fapi/v1/algoOrder")) == 1
        (same_stop,) = venue.algos.values()
        assert str(same_stop.identity) == guard_stop_id
        assert same_stop.status == "NEW"
        assert Decimal(str(same_stop.body()["triggerPrice"])) == trigger
        assert second.declarations == ()
        assert second.entry_refusal is GuardCode.UNRESTORED

        later = ExecutionStoreRuntime(ManualClock(restart_ns), journal_timeout_ms=wait_ms)
        try:
            later.open_writer(core_database_settings(directory), wait_for_dead_holder=True)
            machine = OrderMachineRepository(
                later.core_writer, boot_id=BOOT_B, timeout_ms=wait_ms, settle_window_ns=SETTLE_NS
            )
            inventory = NativeReconRepository(later.intents, machine, timeout_ms=wait_ms).inventory(
                BOOK, ACCOUNT, financial_digest
            )
            (saved,) = inventory.recovered
            assert saved.origin == "RECOVERED_ACCOUNT"
            assert saved.order.order_id == str(order_id)
            assert saved.position.signed_quantity == filled
            assert saved.working_stop is not None
            assert saved.working_stop.row.client_id == guard_cid
            assert not inventory.ownership.dispatches
            durable = DurableRiskPublication(
                later.journal.owner,
                states=(risk_world.state,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=replace(
                    clock_config(risk_world),
                    clock=later.clock,
                    time_source=FixtureTime(restart_ns // 1_000_000),
                ),
            )
            asyncio.run(durable.repository.clock_source().probe_once())
            engine = RiskEngine(
                durable.repository,
                HandoffSource(risk_world, durable.repository),
                release_sha256=RELEASE,
            )
            reopened = HandoffRig(later, durable, engine, risk_world)
            again = asyncio.run(_core_full_pass(settings, reopened, exchange, journal, monkeypatch))
            (prior,) = again.before.recovered
            assert prior.origin == "RECOVERED_ACCOUNT"
            assert prior.order.order_id == str(order_id)
            assert len(again.restored.recovered) == 1, (again.incidents, _not_matched(again))
            (rebuilt,) = again.restored.recovered
            assert rebuilt.origin == "RECOVERED_ACCOUNT"
            assert rebuilt.order.order_id == str(order_id)
            assert rebuilt.order.client_id == client
            assert rebuilt.position.signed_quantity == filled
            assert rebuilt.working_stop is not None, _not_matched(again)
            assert rebuilt.working_stop.row.client_id == guard_cid
            (rejoined,) = again.joins
            assert rejoined.kind.value == "VERIFIED", _not_matched(again)
            assert rejoined.stop_price == trigger
        finally:
            later.close()
    finally:
        journal.close()

    # Exactly one PRIMARY send and one stop; no automatic close; Core only read.
    orders = _posts(sent, "/fapi/v1/order")
    assert [item["newClientOrderId"] for item in orders if item.get("reduceOnly") != "true"] == [
        client
    ]
    assert [item for item in orders if item.get("reduceOnly") == "true"] == []
    assert len(_posts(sent, "/fapi/v1/algoOrder")) == 1
    assert len(venue.algos) == 1
    assert venue.positions["fapi", SYMBOL] == Fraction(quantity)
    assert exchange.methods == {"GET"}
