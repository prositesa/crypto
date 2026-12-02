"""Native FULL Store restart with a model venue and a reopened SafeBox SENT journal."""

import asyncio
import json
import threading
from collections.abc import Mapping
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import TypeAdapter

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.fixtures import algo_request, order_request, request, world
from tests.safebox.gate.fakes import BOOT_A, BOOT_B, FakeClock, own_id
from tests.safebox.guard import support
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_recon_reads import LISTING, sent
from tests.unit.execution.test_reservations_handoff import HandoffRig, HandoffSource, clock_config
from tests.unit.recon.test_primary_recovery import OneWayGate
from tests.unit.recon.test_recon_fakebinance import Corrected
from tests.unit.risk.test_engine_evaluate import RELEASE
from tests.unit.service.lost_primary_guard_support import GuardExchange, prelisten, signed_baseline
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_order_records import commit_created, compose_records
from tests.unit.store.test_order_machine import SETTLE_NS, native_machine_risk
from trader.adapters.base.sbox_verbs import GateReadRequest, SboxGateReader
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.admin.ctl.clock_service import _OwnedExchangeTime
from trader.config import keys
from trader.recon.recon import Recon, ReconKeys
from trader.risk.engine import RiskEngine
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.connection import ReaderConnection
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.primary_recovery import (
    account_position_clock_receipts,
    account_position_clock_snapshot,
    account_position_evidence_ref,
    account_position_freshness_snapshot,
    recovered_account_positions,
)
from trader.store.repos.recon_runtime import NativeReconRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.brain_account_context import ContextIdentity
from trader.sys.service.recon_runtime import NativeLocalStateSource, NativeReconHeldError
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader.sys.venues.registry import RetainedAccountReader
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import GateOutcome, encode
from trader_domain.recon_model import ReadSet, ReconLocalState, protection_join
from trader_domain.recovered_primary import PrimaryRecoveryError, RecoveredPrimary
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.venue_models import VenueFill, VenueReadClockReceipt, VenueScope
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.gate.verbs import WriteStatus

if TYPE_CHECKING:
    from trader_safebox.gate.admission import AcceptedConnection


def _clock_receipt_evidence(receipt: VenueReadClockReceipt) -> dict[str, object]:
    """Expected closed read-only Store payload from one actual completed gate read."""
    point = receipt.observation
    return {
        "request_id": receipt.request_id,
        "venue": receipt.venue.value,
        "segment": receipt.segment,
        "read_id": receipt.read_id,
        "params": dict(receipt.params),
        "outcome": json.loads(encode(receipt.outcome)),
        "observation": (
            None
            if point is None
            else json.loads(TypeAdapter(OwnedExchangeObservation).dump_json(point))
        ),
        "deadline_mono_ns": receipt.deadline_mono_ns,
    }


def _stored_clock_evidence(audit: AuditLog) -> tuple[Mapping[str, object], ...]:
    """Read the original Store journal, selecting only the closed receipt action."""
    return tuple(
        payload
        for action, payload in audit.rows_with_prefix("execution.account-recovery.")
        if action == "execution.account-recovery.clock-receipt.v1"
    )


class AccountFrame:
    """Only the connection boundary carries fixture data. Both verb codecs run normally."""

    def __init__(self, exchange: OneWayGate, journal: Journal, purpose: str, deadline: int) -> None:
        self.exchange, self.journal = exchange, journal
        self.purpose, self.deadline = purpose, deadline
        self.answer: bytes | None = None

    async def send(self, frame: bytes) -> None:
        envelope = json.loads(frame)
        assert envelope["verb"] == self.purpose
        payload = envelope["payload"]
        if self.purpose == "gate.read":
            read = GateReadRequest(
                request_id=payload["request_id"],
                venue=VenueId(payload["venue"]),
                segment=payload["segment"],
                read_id=payload["read_id"],
                params=payload["params"],
            )
            result = await self.exchange.read(read, deadline_ns=self.deadline)
            payload = json.loads(encode(result))
        else:
            assert self.purpose == "write.status"
            answer = WriteStatus(self.journal)(cast("AcceptedConnection", None), payload)
            assert answer is not None
            payload = answer
        self.answer = canonical_bytes({**envelope, "payload": payload})

    async def receive(self) -> bytes:
        assert self.answer is not None
        return self.answer

    async def close(self) -> None:
        self.answer = None


class HistoryUnavailableGate(OneWayGate):
    """Fault at the history connection boundary after genuine earlier venue reads."""

    def __init__(self, venue: FakeBinance) -> None:
        super().__init__(venue)
        self.history_failed = False

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        if request.read_id.endswith("USER-TRADES"):
            self.history_failed = True
            raise RuntimeError("DECLARED_HISTORY_UNAVAILABLE")
        return await super().read(request, deadline_ns=deadline_ns)


class ModeUnavailableGate(OneWayGate):
    """An actual earlier healthy account mode can later become UNKNOWN."""

    def __init__(self, venue: FakeBinance) -> None:
        super().__init__(venue)
        self.unavailable = False

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        if self.unavailable and request.read_id.endswith("POSITION-SIDE-DUAL"):
            return sent(request.request_id, {}, status=503)
        return await super().read(request, deadline_ns=deadline_ns)


@pytest.mark.parametrize("mode", ["account", "scoped-original", "scoped-transition"])
def test_account_recovery_keeps_distinct_venue_order_when_client_id_is_reused(  # noqa: C901, PLR0915 -- One native TX1, recovery and reopened owner lifecycle.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """A durable BTC dispatch cannot hide a different ETH order of the same account."""
    settings = settings_at(tmp_path / "settings")
    directory, gate_path = tmp_path / "core", tmp_path / "journal"
    directory.mkdir(mode=0o700)
    gate_path.mkdir(mode=0o700)
    venue, venue_clock = world()
    exchange = OneWayGate(venue)
    account, book = VenueId("BINANCE"), RiskBook("LIVE")
    journal = Journal(gate_path, boot_id=BOOT_B, clock=FakeClock())
    expected: list[tuple[str, str]] = []
    reopen_info: tuple[str, int, int] | None = None
    try:
        with native_machine_risk(directory, requested_leverage=1) as risk:
            clock = risk.runtime.clock
            assert type(clock) is ManualClock
            venue_clock.step_utc_ns(clock.now_utc_ns() - venue_clock.now_utc_ns())

            async def open_model(opener: NativeReadOpener, *, deadline_ns: int) -> AccountFrame:
                return AccountFrame(exchange, journal, opener._purpose, deadline_ns)

            monkeypatch.setattr(NativeReadOpener, "open", open_model)

            async def run() -> None:  # noqa: PLR0915 -- One native collision and FULL pass.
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
                    venue=account, clock=clock, max_age_ms=policy.account_max_age_ms
                )
                readers = {
                    segment: BinanceReconReads(
                        VenueScope(book=book, venue_id=account, segment=segment),
                        reader=gate,
                        clock=clock,
                        listing=LISTING,
                    )
                    for segment in (ContractVenue.USD_M, ContractVenue.COIN_M)
                }
                try:
                    async with compose_records(settings, risk) as current:
                        current.owner.enter_primary(current.engine)
                        try:
                            original = await commit_created(current)
                        finally:
                            current.owner.leave(current.engine)
                        client = original.client_id
                        assert client is not None
                        assert original.instrument.segment is ContractVenue.USD_M
                        first = venue.handle(order_request(client_id=client))
                        second = venue.handle(
                            order_request(
                                client_id=client, symbol="ETHUSDT", price="3000", quantity="0.1"
                            )
                        )
                        assert first.status == second.status == 200
                        if mode in {"scoped-original", "scoped-transition"}:
                            for symbol, answer in (("ETHUSDT", second), ("BTCUSDT", first)):
                                journal_key = WriteKey("BINANCE", "USD_M", symbol, client)
                                journal.record(
                                    journal_key,
                                    client,
                                    WriteState("INTENT"),
                                    action=WriteAction("PLACE"),
                                )
                                journal.record(
                                    journal_key,
                                    client,
                                    WriteState("SENT"),
                                    action=WriteAction("PLACE"),
                                    status=answer.status,
                                    body=answer.body.decode("utf-8"),
                                )
                            assert journal.status(client, BOOT_B).body == first.body.decode("utf-8")
                        first_id = json.loads(first.body)["orderId"]
                        second_id = json.loads(second.body)["orderId"]
                        assert first_id != second_id
                        expected.append((str(second_id), second.body.decode("utf-8")))
                        if mode != "scoped-transition":
                            venue.fill(
                                second_id, "0.1", "3000", commission="0.01", commission_asset="USDT"
                            )
                        original_order_ids = frozenset(venue.orders)
                        source = NativeLocalStateSource(
                            risk.runtime,
                            risk.durable,
                            current.records._machine,
                            book=book,
                            venue_id=account,
                        )
                        recon = Recon(
                            book=book,
                            venue_id=account,
                            reads=readers,
                            clock=clock,
                            corrected=Corrected(clock),
                            local=source,
                            keys=policy,
                            boot_id=current.records._machine.boot_id,
                            account=account_reads,
                            async_local=source,
                        )
                        source.bind_recon(recon, account_reads, settings=settings)
                        await source.start(settings)
                        try:
                            before = await source.read_local_state()
                            assert any(
                                row.client_id == client and row.key.segment is ContractVenue.USD_M
                                for row in before.orders
                            )
                            eth_key = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
                            if mode == "scoped-transition":
                                first_report = await recon.full("ORPHAN", boot=True, execute=False)
                                assert first_report is not None, recon.incidents
                                assert any(
                                    row.rule.value == "D14"
                                    and row.kind.value != "MATCH"
                                    and row.key == eth_key
                                    and row.client_id == client
                                    for row in first_report.verdicts.verdicts
                                )
                                assert eth_key in recon.n13_pending
                                venue.fill(
                                    second_id,
                                    "0.1",
                                    "3000",
                                    commission="0.01",
                                    commission_asset="USDT",
                                )
                                scoped_key = WriteKey("BINANCE", "USD_M", "ETHUSDT", client)
                                assert journal.status_scoped(scoped_key, BOOT_B).body == (
                                    second.body.decode("utf-8")
                                )
                            recover = NativeLocalStateSource._recover_primary
                            observed: list[tuple[RecoveredPrimary, ...]] = []

                            async def observe(
                                owner: NativeLocalStateSource,
                                local: ReconLocalState,
                                read_set: ReadSet,
                                fills: list[VenueFill],
                                deadline: int,
                            ) -> tuple[RecoveredPrimary, ...]:
                                result = await recover(owner, local, read_set, fills, deadline)
                                observed.append(result)
                                return result

                            with monkeypatch.context() as patch:
                                patch.setattr(NativeLocalStateSource, "_recover_primary", observe)
                                report = await recon.full("COLLISION", boot=True, execute=False)
                            assert any(
                                item.order.order_id == str(second_id)
                                and item.order.key.symbol == "ETHUSDT"
                                for batch in observed
                                for item in batch
                            )
                            if mode in {"scoped-original", "scoped-transition"}:
                                assert any(
                                    item.order.order_id == str(second_id)
                                    and item.origin == "ORIGINAL_PRIMARY"
                                    and item.original_response == second.body.decode("utf-8")
                                    for batch in observed
                                    for item in batch
                                )
                            assert report is not None, recon.incidents
                            if mode == "scoped-transition":
                                assert eth_key not in recon.n13_pending
                                restored = await source.read_local_state()
                                assert any(
                                    item.order.key == eth_key
                                    and item.order.order_id == str(second_id)
                                    and item.origin == "ORIGINAL_PRIMARY"
                                    and item.original_response == second.body.decode("utf-8")
                                    for item in restored.recovered
                                )
                                assert not any(
                                    action.kind.value == "EMERGENCY_CLOSE" and action.key == eth_key
                                    for action in report.verdicts.actions
                                )
                                assert frozenset(venue.orders) == original_order_ids
                        finally:
                            await source.quiesce()
                finally:
                    await read.close()
                    await status.close()
                    await profile.close()

            asyncio.run(run())
            if mode == "scoped-transition":
                reopen_info = (
                    risk.durable.repository._digest,
                    clock.now_utc_ns(),
                    risk.runtime.journal_timeout_ms,
                )
    finally:
        journal.close()
    if mode == "scoped-transition":
        assert reopen_info is not None
        digest, stamp, wait_ms = reopen_info
        reopened = ExecutionStoreRuntime(ManualClock(stamp), journal_timeout_ms=wait_ms)
        try:
            reopened.open_writer(core_database_settings(directory), wait_for_dead_holder=True)
            world_data = risk.world
            financial = DurableRiskPublication(
                reopened.core_writer,
                states=(world_data.state,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=replace(clock_config(world_data), clock=reopened.clock),
            )
            assert financial.repository.financial_digest() == digest
            engine = RiskEngine(
                financial.repository,
                HandoffSource(world_data, financial.repository),
                release_sha256=RELEASE,
            )
            resumed = HandoffRig(reopened, financial, engine, world_data)

            async def read_reopened() -> None:
                async with compose_records(settings, resumed, evaluate=False) as current:
                    repository = NativeReconRepository(
                        reopened.intents, current.records._machine, timeout_ms=wait_ms
                    )
                    inventory = await asyncio.to_thread(repository.inventory, book, account, digest)
                    ((order_id, response),) = expected
                    assert any(
                        item.order.key == InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
                        and item.order.order_id == order_id
                        and item.origin == "ORIGINAL_PRIMARY"
                        and item.original_response == response
                        for item in inventory.recovered
                    )

            asyncio.run(read_reopened())
            assert financial.is_durable()
            assert financial.repository.financial_digest() == digest
        finally:
            reopened.close()


@pytest.mark.parametrize("quantity", ["0.005", "0.01"])
def test_full_recovers_bot_account_position_without_client_prefix_or_gate_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, quantity: str
) -> None:
    """Loss of both Core and SENT must not turn account exposure into a foreign position."""
    _account_recovery_lifecycle(tmp_path, monkeypatch, quantity, retire=False)


@pytest.mark.parametrize("quantity", ["0.005", "0.01"])
def test_signed_flat_after_account_recovery_does_not_reappear_after_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, quantity: str
) -> None:
    """A venue-side close must retire the prior recovery, without erasing its history."""
    _account_recovery_lifecycle(tmp_path, monkeypatch, quantity, retire=True)


def test_position_observation_is_durable_when_history_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stopped account position remains known while history and review are pending."""
    _account_recovery_lifecycle(tmp_path, monkeypatch, "0.01", retire=False, history_fault=True)


def test_signed_working_stop_is_retained_before_history_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real open venue stop remains observable even when history cannot be read."""
    _account_recovery_lifecycle(
        tmp_path, monkeypatch, "0.01", retire=False, history_fault=True, expect_stop=True
    )


def test_unknown_mode_revokes_prior_position_evidence_without_retiring_position(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _account_recovery_lifecycle(tmp_path, monkeypatch, "0.01", retire=False, mode_fault=True)


@pytest.mark.parametrize(
    ("expired", "missing_mode"),
    [(False, False), (True, False), (False, True)],
    ids=["before-deadline", "after-deadline", "missing-mode"],
)
def test_cancel_after_position_receipt_retains_only_within_original_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, expired: bool, missing_mode: bool
) -> None:
    """Keep the completed original position on cancellation, never renew its deadline."""
    _account_recovery_lifecycle(
        tmp_path,
        monkeypatch,
        "0.01",
        retire=False,
        expect_stop=True,
        cancel_expired=expired,
        cancel_mode_missing=missing_mode,
    )


@pytest.mark.parametrize("refresh", ["first", "time", "mark", "unknown-offset"])
def test_owned_position_clock_receipts_survive_store_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refresh: str
) -> None:
    """The actual position and stop receipt points survive the Store transaction."""
    _account_recovery_lifecycle(
        tmp_path,
        monkeypatch,
        "0.01",
        retire=False,
        expect_stop=True,
        clock_durable_refresh=refresh,
    )


def test_account_clock_receipt_rejects_a_different_owned_venue_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real Bybit clock point cannot describe a Binance gate read."""
    _account_recovery_lifecycle(
        tmp_path,
        monkeypatch,
        "0.01",
        retire=False,
        expect_stop=True,
        clock_durable_refresh="foreign-source",
    )


def test_account_clock_receipts_become_unknown_until_mode_recovers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed original mode read invalidates clock evidence until a new receipt."""
    _account_recovery_lifecycle(
        tmp_path,
        monkeypatch,
        "0.01",
        retire=False,
        expect_stop=True,
        clock_durable_refresh="mode-unknown",
    )


@pytest.mark.parametrize(
    "domain_probe", ["matching", "changed", "absent", "unavailable", "late-unbound"]
)
def test_original_account_domain_is_bound_off_loop_around_real_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, domain_probe: str
) -> None:
    _account_recovery_lifecycle(
        tmp_path,
        monkeypatch,
        "0.01",
        retire=False,
        expect_stop=True,
        domain_probe=domain_probe,
    )


@pytest.mark.parametrize(
    "failed_action",
    ["execution.account-recovery.position", "execution.account-recovery.clock-receipt.v1"],
    ids=["position", "clock-receipt"],
)
def test_account_clock_and_position_roll_back_as_one_store_transaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failed_action: str
) -> None:
    """An error after either real append must leave neither effect committed."""
    _account_recovery_lifecycle(
        tmp_path,
        monkeypatch,
        "0.01",
        retire=False,
        expect_stop=True,
        clock_durable_refresh="rollback",
        rollback_action=failed_action,
    )


def _account_recovery_lifecycle(  # noqa: C901, PLR0913, PLR0915 -- Keep one actual Store and venue lifetime.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    quantity: str,
    *,
    retire: bool,
    history_fault: bool = False,
    mode_fault: bool = False,
    expect_stop: bool = False,
    cancel_expired: bool | None = None,
    cancel_mode_missing: bool = False,
    clock_durable_refresh: str | None = None,
    rollback_action: str | None = None,
    domain_probe: str | None = None,
) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "core"
    directory.mkdir(mode=0o700)
    gate_path = tmp_path / "journal"
    gate_path.mkdir(mode=0o700)
    venue, venue_clock = world()
    exchange = (
        HistoryUnavailableGate(venue)
        if history_fault
        else ModeUnavailableGate(venue)
        if mode_fault or cancel_mode_missing or clock_durable_refresh == "mode-unknown"
        else OneWayGate(venue)
    )
    if cancel_mode_missing:
        assert isinstance(exchange, ModeUnavailableGate)
        exchange.unavailable = True
    account, book = VenueId("BINANCE"), RiskBook("LIVE")
    client = "account-entry-without-own-prefix"
    journal = Journal(gate_path, boot_id=BOOT_B, clock=FakeClock())
    try:
        with native_machine_risk(directory, requested_leverage=1) as risk:
            clock = risk.runtime.clock
            assert type(clock) is ManualClock
            manual_clock: ManualClock = clock
            venue_clock.step_utc_ns(clock.now_utc_ns() - venue_clock.now_utc_ns())
            placed = venue.handle(order_request(client_id=client))
            assert placed.status == 200
            order_id = json.loads(placed.body)["orderId"]
            venue.fill(order_id, quantity, "60000", commission="0.01", commission_asset="USDT")
            if (
                history_fault
                or mode_fault
                or cancel_expired is not None
                or clock_durable_refresh is not None
                or domain_probe is not None
            ):
                stop_settings = {"workingType": "MARK_PRICE"} if expect_stop or mode_fault else {}
                stopped = venue.handle(
                    algo_request(client_id="external-stop", quantity=quantity, **stop_settings)
                )
                assert stopped.status == 200
            assert journal.status(client, BOOT_A).kind.value == "UNKNOWN"

            close_entered = asyncio.Event()
            release = asyncio.Event()
            reads: list[str] = []
            position_deadlines: list[int] = []
            expected_clock_receipts: list[str] = []
            expected_native_clock_receipts: list[tuple[VenueReadClockReceipt, ...]] = []
            expected_clock_trade_refs: list[str] = []

            class CancelPositionFrame(AccountFrame):
                async def send(self, frame: bytes) -> None:
                    envelope = json.loads(frame)
                    if envelope["verb"] == "gate.read":
                        read_id = envelope["payload"]["read_id"]
                        reads.append(read_id)
                        if read_id == "BN-UM-R-POSITION-RISK":
                            position_deadlines.append(self.deadline)
                    await super().send(frame)

                async def close(self) -> None:
                    if self.deadline in position_deadlines and self.answer is not None:
                        close_entered.set()
                        await release.wait()
                    await super().close()

            class DomainDelayedFrame(AccountFrame):
                async def send(self, frame: bytes) -> None:
                    envelope = json.loads(frame)
                    self._read_id = envelope["payload"].get("read_id")
                    await super().send(frame)

                async def close(self) -> None:
                    if self._read_id in {
                        "BN-UM-R-POSITION-SIDE-DUAL",
                        "BN-UM-R-POSITION-RISK",
                        "BN-UM-R-OPEN-ALGO-ORDERS",
                    }:
                        manual_clock.advance_ns(5_000_000)
                    await super().close()

            async def open_model(opener: NativeReadOpener, *, deadline_ns: int) -> AccountFrame:
                frame = (
                    CancelPositionFrame
                    if cancel_expired is not None
                    else DomainDelayedFrame
                    if domain_probe is not None
                    else AccountFrame
                )
                return frame(exchange, journal, opener._purpose, deadline_ns)

            monkeypatch.setattr(NativeReadOpener, "open", open_model)

            async def run() -> None:  # noqa: C901, PLR0912, PLR0915 -- One Store and venue lifetime.
                profile = NativeImageChannelProfile(settings, clock)
                read = NativeReadOpener(clock, profile_source=profile, purpose="gate.read")
                status = NativeReadOpener(clock, profile_source=profile, purpose="write.status")
                gate = SboxGateReader(read, clock, status_opener=status)
                if clock_durable_refresh is not None or domain_probe is not None:
                    if clock_durable_refresh == "unknown-offset":
                        risk.durable.repository.clock_source().invalidate()
                    gate.bind_exchange_clock(
                        _OwnedExchangeTime(risk.durable.repository.clock_source(), clock)
                    )
                policy = ReconKeys.from_settings(
                    settings,
                    settle_window_ms=settings.get(keys.EXEC_SETTLE_WINDOW_MS),
                    indeterminate_recheck_ms=settings.get(keys.EXEC_INDETERMINATE_RECHECK_MS),
                    reduce_only_attempts=settings.get(keys.EXEC_RETRY_REDUCE_ONLY_ATTEMPTS),
                )
                account_reads = RetainedAccountReader(
                    venue=account, clock=clock, max_age_ms=policy.account_max_age_ms
                )
                readers = {
                    segment: BinanceReconReads(
                        VenueScope(book=book, venue_id=account, segment=segment),
                        reader=gate,
                        clock=clock,
                        listing=LISTING,
                    )
                    for segment in (ContractVenue("USD_M"), ContractVenue("COIN_M"))
                }
                try:
                    async with compose_records(settings, risk, evaluate=False) as current:
                        source = NativeLocalStateSource(
                            risk.runtime,
                            risk.durable,
                            current.records._machine,
                            book=book,
                            venue_id=account,
                        )
                        domain_threads: list[int] = []
                        loop_thread = threading.get_ident()

                        class Identity:
                            def measure(self) -> ContextIdentity:
                                domain_threads.append(threading.get_ident())
                                if domain_probe == "unavailable":
                                    raise OSError("declared unavailable identity")
                                namespace = (
                                    "time:[456]"
                                    if domain_probe == "changed" and len(domain_threads) > 1
                                    else "time:[123]"
                                )
                                return ContextIdentity(current.records._machine.boot_id, namespace)

                        if domain_probe is not None:
                            binder = getattr(source, "bind_context_identity_reader", None)
                            assert callable(binder), "the original domain reader is not bound"
                            if domain_probe != "late-unbound":
                                binder(None if domain_probe == "absent" else Identity())
                                with pytest.raises(NativeReconHeldError):
                                    binder(None)
                        recon = Recon(
                            book=book,
                            venue_id=account,
                            reads=readers,
                            clock=clock,
                            corrected=Corrected(clock),
                            local=source,
                            keys=policy,
                            boot_id=current.records._machine.boot_id,
                            account=account_reads,
                            async_local=source,
                        )
                        source.bind_recon(recon, account_reads, settings=settings)
                        await source.start(settings)
                        try:
                            before = await source.read_local_state()
                            assert not before.orders
                            assert not before.journal_clients
                            if cancel_expired is not None:
                                operation = asyncio.create_task(
                                    recon.full("S5_BOOT", boot=True, execute=False)
                                )
                                await asyncio.wait_for(
                                    close_entered.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                                )
                                assert reads.count("BN-UM-R-POSITION-RISK") == 1
                                assert "BN-UM-R-POSITION-SIDE-DUAL" in reads
                                assert "BN-UM-R-OPEN-ALGO-ORDERS" in reads
                                operation.cancel()
                                await asyncio.sleep(0)
                                if cancel_expired:
                                    clock.advance_ns(position_deadlines[0] - clock.monotonic_ns())
                                release.set()
                                with pytest.raises(asyncio.CancelledError):
                                    await operation
                                assert "RECON_PASS_RAISED:FULL" in recon.incidents
                                assert reads.count("BN-UM-R-POSITION-RISK") == 1
                                assert not any(name.endswith("USER-TRADES") for name in reads)
                                active = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: recovered_account_positions(
                                            AuditLog(writer, risk.runtime.clock)
                                        )
                                    )
                                )
                                if cancel_expired or cancel_mode_missing:
                                    assert active == ()
                                else:
                                    (position,) = active
                                    assert position.position.signed_quantity == Decimal(quantity)
                                    assert position.stop_price == Decimal(59000)
                                return
                            if history_fault:
                                with pytest.raises(
                                    RuntimeError, match="DECLARED_HISTORY_UNAVAILABLE"
                                ):
                                    await recon.full("S5_BOOT", boot=True, execute=False)
                                assert isinstance(exchange, HistoryUnavailableGate)
                                assert exchange.history_failed
                                active = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: recovered_account_positions(
                                            AuditLog(writer, risk.runtime.clock)
                                        )
                                    )
                                )
                                (position,) = active
                                assert position.position.signed_quantity == Decimal(quantity)
                                if expect_stop:
                                    assert position.stop_price == Decimal(59000)
                                else:
                                    assert position.stop_price is None
                                assert len(venue.algos) == 1
                                return
                            if rollback_action is not None:
                                original_append = AuditLog.append_pending

                                def append_then_fail(
                                    audit: AuditLog,
                                    action: str,
                                    payload: object,
                                    context: AuditContext,
                                    **kwargs: str | None,
                                ) -> AuditHead:
                                    result = original_append(
                                        audit, action, payload, context, **kwargs
                                    )
                                    if action == rollback_action:
                                        raise RuntimeError("DECLARED_ACCOUNT_ROLLBACK")
                                    return result

                                with monkeypatch.context() as patch:
                                    patch.setattr(AuditLog, "append_pending", append_then_fail)
                                    with pytest.raises(
                                        RuntimeError, match="DECLARED_ACCOUNT_ROLLBACK"
                                    ):
                                        await recon.full("ROLLBACK", boot=True, execute=False)
                                active, clock_rows = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: (
                                            recovered_account_positions(
                                                AuditLog(writer, risk.runtime.clock)
                                            ),
                                            _stored_clock_evidence(
                                                AuditLog(writer, risk.runtime.clock)
                                            ),
                                        )
                                    )
                                )
                                assert active == ()
                                assert clock_rows == ()
                                assert "RECON_PASS_RAISED:FULL" in recon.incidents
                                return
                            report = await recon.full("S5_BOOT", boot=True, execute=False)
                            assert report is not None, recon.incidents
                            if domain_probe is not None:
                                active = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: recovered_account_positions(
                                            AuditLog(writer, risk.runtime.clock)
                                        )
                                    )
                                )
                                (position,) = active
                                freshness = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: account_position_freshness_snapshot(
                                            AuditLog(writer, risk.runtime.clock), position.trade_ref
                                        )
                                    )
                                )
                                if domain_probe == "matching":
                                    assert freshness is not None
                                    (packet,) = (
                                        row
                                        for row in report.read.segments
                                        if row.scope.segment is ContractVenue.USD_M
                                    )
                                    assert packet.positions is not None
                                    assert packet.position_mode is not None
                                    assert packet.algos is not None
                                    (position_receipt,) = packet.positions.result.clock_receipts
                                    (mode_receipt,) = packet.position_mode.result.clock_receipts
                                    (algo_receipt,) = packet.algos.result.clock_receipts
                                    assert position_receipt.observation is not None
                                    assert mode_receipt.observation is not None
                                    assert algo_receipt.observation is not None
                                    assert freshness.time_namespace == "time:[123]"
                                    assert freshness.position_received_ns == (
                                        position_receipt.observation.point.monotonic_ns
                                    )
                                    assert freshness.mode_received_ns == (
                                        mode_receipt.observation.point.monotonic_ns
                                    )
                                    assert freshness.algo_received_ns == (
                                        algo_receipt.observation.point.monotonic_ns
                                    )
                                    assert freshness.position_received_ns < (
                                        packet.positions.received_mono_ns
                                    )
                                    assert freshness.mode_received_ns < (
                                        packet.position_mode.received_mono_ns
                                    )
                                else:
                                    assert freshness is None
                                if domain_probe not in {"absent", "late-unbound"}:
                                    assert len(domain_threads) >= (
                                        1 if domain_probe == "unavailable" else 2
                                    )
                                    assert all(thread != loop_thread for thread in domain_threads)
                                with pytest.raises(NativeReconHeldError):
                                    source.bind_context_identity_reader(None)
                                return
                            if clock_durable_refresh is not None:
                                initial = report
                                active = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: recovered_account_positions(
                                            AuditLog(writer, risk.runtime.clock)
                                        )
                                    )
                                )
                                (initial_position,) = active
                                initial_ref = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: account_position_evidence_ref(
                                            AuditLog(writer, risk.runtime.clock),
                                            (initial_position.trade_ref,),
                                        )
                                    )
                                )
                                if clock_durable_refresh in {"time", "mark"}:
                                    clock.advance_ns(1_000_000)
                                    if clock_durable_refresh == "mark":
                                        venue.set_prices(
                                            "fapi", "BTCUSDT", mark="60100", contract="60100"
                                        )
                                    report = await recon.full("CLOCK_RECEIPT_AGAIN", execute=False)
                                    assert report is not None, recon.incidents
                                    active = await asyncio.to_thread(
                                        lambda: risk.runtime.core_writer.call(
                                            lambda writer: recovered_account_positions(
                                                AuditLog(writer, risk.runtime.clock)
                                            )
                                        )
                                    )
                                    (same_position,) = active
                                    assert same_position.trade_ref == initial_position.trade_ref
                                    assert same_position.state_ver == initial_position.state_ver
                                    if clock_durable_refresh == "mark":
                                        assert (
                                            same_position.position.mark_price
                                            != initial_position.position.mark_price
                                        )
                                    current_ref = await asyncio.to_thread(
                                        lambda: risk.runtime.core_writer.call(
                                            lambda writer: account_position_evidence_ref(
                                                AuditLog(writer, risk.runtime.clock),
                                                (same_position.trade_ref,),
                                            )
                                        )
                                    )
                                    assert current_ref == initial_ref
                                (packet,) = (
                                    row
                                    for row in report.read.segments
                                    if row.scope.segment is ContractVenue.USD_M
                                )
                                assert packet.positions is not None
                                assert packet.algos is not None
                                position_receipts = packet.positions.result.clock_receipts
                                algo_receipts = packet.algos.result.clock_receipts
                                assert len(position_receipts) == len(algo_receipts) == 1
                                actual = (position_receipts[0], algo_receipts[0])
                                assert all(receipt.observation is not None for receipt in actual)
                                if clock_durable_refresh == "foreign-source":
                                    from tests.unit.execution.test_reservations_handoff import (  # noqa: PLC0415 -- Native alternate source owner.
                                        clock_config,
                                    )
                                    from trader.risk.memory_store import (  # noqa: PLC0415
                                        MemoryRiskRepository,
                                    )
                                    from trader.store.repos.primary_recovery import (  # noqa: PLC0415
                                        _decode_account_clock_receipts,
                                    )

                                    foreign = MemoryRiskRepository(
                                        states=(),
                                        ledgers=(),
                                        clock_config=replace(
                                            clock_config(risk.world),
                                            source=VenueId.BYBIT,
                                            clock=clock,
                                        ),
                                    )
                                    foreign_point = _OwnedExchangeTime(
                                        foreign.clock_source(), clock
                                    ).observe()
                                    assert foreign_point.source is VenueId.BYBIT
                                    crossed = _clock_receipt_evidence(actual[0])
                                    crossed["observation"] = json.loads(
                                        TypeAdapter(OwnedExchangeObservation).dump_json(
                                            foreign_point
                                        )
                                    )
                                    with pytest.raises(
                                        PrimaryRecoveryError,
                                        match="RECOVERY_ACCOUNT_CLOCK_SOURCE_CHANGED",
                                    ):
                                        _decode_account_clock_receipts(
                                            canonical_bytes([crossed]).decode("ascii"),
                                            packet.scope,
                                            "BTCUSDT",
                                        )
                                if clock_durable_refresh == "unknown-offset":
                                    assert all(
                                        receipt.observation is not None
                                        and receipt.observation.point.estimate.offset_ns is None
                                        for receipt in actual
                                    )
                                if clock_durable_refresh in {"time", "mark"}:
                                    (first_packet,) = (
                                        row
                                        for row in initial.read.segments
                                        if row.scope.segment is ContractVenue.USD_M
                                    )
                                    assert first_packet.positions is not None
                                    assert (
                                        first_packet.positions.result.clock_receipts[0].request_id
                                        != actual[0].request_id
                                    )
                                encoded = canonical_bytes(
                                    [_clock_receipt_evidence(receipt) for receipt in actual]
                                ).decode("ascii")
                                expected_clock_receipts.append(encoded)
                                expected_native_clock_receipts.append(actual)
                                expected_clock_trade_refs.append(initial_position.trade_ref)
                                payloads = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: _stored_clock_evidence(
                                            AuditLog(writer, risk.runtime.clock)
                                        )
                                    )
                                )
                                assert payloads, "completed clock receipts absent from Store"
                                assert set(payloads[-1]) == {
                                    "scope_json",
                                    "trade_ref",
                                    "state_ver",
                                    "uncertainty_epoch",
                                    "receive_boot_id",
                                    "clock_receipts_json",
                                }
                                assert payloads[-1]["clock_receipts_json"] == encoded
                                assert payloads[-1]["trade_ref"] == initial_position.trade_ref
                                assert payloads[-1]["state_ver"] == initial_position.state_ver
                                assert payloads[-1]["scope_json"] == TypeAdapter(
                                    VenueScope
                                ).dump_json(packet.scope).decode("ascii")
                                assert type(payloads[-1]["uncertainty_epoch"]) is int
                                assert payloads[-1]["uncertainty_epoch"] == 0
                                assert (
                                    payloads[-1]["receive_boot_id"]
                                    == current.records._machine.boot_id
                                )
                                stored = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: account_position_clock_receipts(
                                            AuditLog(writer, risk.runtime.clock),
                                            initial_position.trade_ref,
                                        )
                                    )
                                )
                                assert stored == actual
                                captured = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: account_position_clock_snapshot(
                                            AuditLog(writer, risk.runtime.clock),
                                            initial_position.trade_ref,
                                        )
                                    )
                                )
                                assert captured is not None
                                assert captured.scope == initial_position.position.scope
                                assert captured.trade_ref == initial_position.trade_ref
                                assert captured.state_ver == initial_position.state_ver
                                assert captured.uncertainty_epoch == 0
                                assert captured.receive_boot_id == current.records._machine.boot_id
                                assert captured.receipts == actual
                                if clock_durable_refresh == "mode-unknown":
                                    assert isinstance(exchange, ModeUnavailableGate)
                                    exchange.unavailable = True
                                    with pytest.raises(PrimaryRecoveryError):
                                        await recon.full("MODE_UNKNOWN", execute=False)
                                    unknown = await asyncio.to_thread(
                                        lambda: risk.runtime.core_writer.call(
                                            lambda writer: account_position_clock_receipts(
                                                AuditLog(writer, risk.runtime.clock),
                                                initial_position.trade_ref,
                                            )
                                        )
                                    )
                                    assert unknown is None
                                    assert (
                                        await asyncio.to_thread(
                                            lambda: risk.runtime.core_writer.call(
                                                lambda writer: account_position_clock_snapshot(
                                                    AuditLog(writer, risk.runtime.clock),
                                                    initial_position.trade_ref,
                                                )
                                            )
                                        )
                                        is None
                                    )
                                    (venue_stop,) = venue.algos.values()
                                    assert venue_stop.status == "NEW"
                                    exchange.unavailable = False
                                    assert await recon.full("MODE_RESTORED", execute=False)
                                    restored_receipts = await asyncio.to_thread(
                                        lambda: risk.runtime.core_writer.call(
                                            lambda writer: account_position_clock_receipts(
                                                AuditLog(writer, risk.runtime.clock),
                                                initial_position.trade_ref,
                                            )
                                        )
                                    )
                                    assert restored_receipts is not None
                                    assert restored_receipts[0].request_id != actual[0].request_id
                                    assert len(venue.algos) == 1
                                    assert (
                                        next(iter(venue.algos.values())).identity
                                        == venue_stop.identity
                                    )
                                    expected_native_clock_receipts[-1] = restored_receipts
                                    expected_clock_receipts[-1] = canonical_bytes(
                                        [
                                            _clock_receipt_evidence(receipt)
                                            for receipt in restored_receipts
                                        ]
                                    ).decode("ascii")
                                    recovered_payloads = await asyncio.to_thread(
                                        lambda: risk.runtime.core_writer.call(
                                            lambda writer: _stored_clock_evidence(
                                                AuditLog(writer, risk.runtime.clock)
                                            )
                                        )
                                    )
                                    assert recovered_payloads[-1]["uncertainty_epoch"] == 1
                                    recaptured = await asyncio.to_thread(
                                        lambda: risk.runtime.core_writer.call(
                                            lambda writer: account_position_clock_snapshot(
                                                AuditLog(writer, risk.runtime.clock),
                                                initial_position.trade_ref,
                                            )
                                        )
                                    )
                                    assert recaptured is not None
                                    assert recaptured.uncertainty_epoch == 1
                                    assert recaptured.receipts == restored_receipts
                                return
                            (usd_m,) = (
                                row
                                for row in report.read.segments
                                if row.scope.segment is ContractVenue("USD_M")
                            )
                            assert usd_m.positions is not None
                            assert usd_m.positions.complete
                            assert usd_m.positions.result.snapshot is not None
                            assert any(
                                row.key.symbol == "BTCUSDT"
                                and row.signed_quantity == Decimal(quantity)
                                for row in usd_m.positions.result.snapshot
                            )
                            assert usd_m.fills is not None
                            assert usd_m.fills.complete
                            assert usd_m.fills.result.snapshot is not None
                            assert any(
                                row.order_id == str(order_id) for row in usd_m.fills.result.snapshot
                            )
                            assert not report.read.sbox_sent_cids
                            restored = await source.read_local_state()
                            (exposure,) = restored.recovered
                            assert exposure.position.signed_quantity == Decimal(quantity)
                            assert exposure.order.order_id == str(order_id)
                            assert exposure.order.client_id == client
                            assert not restored.journal_clients
                            if mode_fault:
                                assert isinstance(exchange, ModeUnavailableGate)
                                active = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: recovered_account_positions(
                                            AuditLog(writer, risk.runtime.clock)
                                        )
                                    )
                                )
                                (position,) = active

                                async def evidence() -> str:
                                    return await asyncio.to_thread(
                                        lambda: risk.runtime.core_writer.call(
                                            lambda writer: account_position_evidence_ref(
                                                AuditLog(writer, risk.runtime.clock),
                                                (position.trade_ref,),
                                            )
                                        )
                                    )

                                first_evidence = await evidence()
                                exchange.unavailable = True
                                with pytest.raises(PrimaryRecoveryError):
                                    await recon.full("MODE_UNKNOWN", execute=False)
                                still_active = await asyncio.to_thread(
                                    lambda: risk.runtime.core_writer.call(
                                        lambda writer: recovered_account_positions(
                                            AuditLog(writer, risk.runtime.clock)
                                        )
                                    )
                                )
                                (uncertain,) = still_active
                                assert uncertain.trade_ref == position.trade_ref
                                assert uncertain.position == position.position
                                assert uncertain.state_ver == position.state_ver + 1
                                assert uncertain.stop_price is None
                                assert uncertain.protection is None
                                (venue_stop,) = venue.algos.values()
                                assert venue_stop.status == "NEW"
                                with pytest.raises(
                                    PrimaryRecoveryError,
                                    match="RECOVERY_ACCOUNT_MODE_EVIDENCE_UNAVAILABLE",
                                ):
                                    await evidence()
                                exchange.unavailable = False
                                assert await recon.full("MODE_RESTORED", execute=False) is not None
                                assert await evidence() != first_evidence
                                assert len(venue.algos) == 1
                                assert (
                                    next(iter(venue.algos.values())).identity == venue_stop.identity
                                )
                                return
                            if retire:
                                stop = venue.handle(
                                    algo_request(client_id="account-stop", quantity=quantity)
                                )
                                assert stop.status == 200
                                stop_id = json.loads(stop.body)["algoId"]
                                if quantity == "0.005":
                                    cancelled = venue.handle(
                                        request(
                                            "DELETE",
                                            "order",
                                            {"symbol": "BTCUSDT", "orderId": str(order_id)},
                                        )
                                    )
                                    assert cancelled.status == 200
                                closing = venue.handle(
                                    order_request(
                                        client_id="external-account-reduce",
                                        side="SELL",
                                        quantity=quantity,
                                        reduceOnly="true",
                                    )
                                )
                                assert closing.status == 200
                                close_id = json.loads(closing.body)["orderId"]
                                venue.fill(
                                    close_id,
                                    quantity,
                                    "60000",
                                    commission="0.01",
                                    commission_asset="USDT",
                                )
                                flat = await recon.full("FLAT_RECON", execute=False)
                                assert flat is not None, recon.incidents
                                (packet,) = (
                                    row
                                    for row in flat.read.segments
                                    if row.scope.segment is ContractVenue.USD_M
                                )
                                assert packet.positions is not None
                                assert packet.positions.complete
                                assert packet.positions.result.snapshot is not None
                                assert any(
                                    row.key.symbol == "BTCUSDT" and row.signed_quantity == 0
                                    for row in packet.positions.result.snapshot
                                )
                                after = await source.read_local_state()
                                assert not after.recovered
                                assert all(row.signed_quantity == 0 for row in after.positions)
                                assert venue.algos[stop_id].status == "NEW"
                        finally:
                            await source.quiesce()
                finally:
                    await read.close()
                    await status.close()
                    await profile.close()

            asyncio.run(run())
            digest = risk.durable.repository._digest
            stamp = clock.now_utc_ns()
            wait_ms = risk.runtime.journal_timeout_ms
    finally:
        journal.close()

    if retire or (clock_durable_refresh is not None and rollback_action is None):
        reopened = ExecutionStoreRuntime(ManualClock(stamp), journal_timeout_ms=wait_ms)
        try:
            reopened.open_writer(core_database_settings(directory), wait_for_dead_holder=True)
            if retire:
                machine = OrderMachineRepository(
                    reopened.core_writer,
                    boot_id=BOOT_B,
                    timeout_ms=wait_ms,
                    settle_window_ns=SETTLE_NS,
                )
                inventory = NativeReconRepository(
                    reopened.intents, machine, timeout_ms=wait_ms
                ).inventory(book, account, digest)
                assert not inventory.recovered
            if clock_durable_refresh is not None:
                payloads = reopened.core_writer.call(
                    lambda writer: _stored_clock_evidence(AuditLog(writer, reopened.clock))
                )
                assert payloads[-1]["clock_receipts_json"] == expected_clock_receipts[-1]
                stored = reopened.core_writer.call(
                    lambda writer: account_position_clock_receipts(
                        AuditLog(writer, reopened.clock), expected_clock_trade_refs[-1]
                    )
                )
                assert stored == expected_native_clock_receipts[-1]
                with ReaderConnection.open(core_database_settings(directory)) as reader:
                    with pytest.raises(
                        PrimaryRecoveryError, match="RECOVERY_ACCOUNT_CLOCK_SNAPSHOT_REQUIRED"
                    ):
                        account_position_clock_receipts(
                            AuditLog(reader, reopened.clock), expected_clock_trade_refs[-1]
                        )
                    with reader.snapshot(lambda: None):
                        assert (
                            account_position_clock_receipts(
                                AuditLog(reader, reopened.clock), expected_clock_trade_refs[-1]
                            )
                            == expected_native_clock_receipts[-1]
                        )
        finally:
            reopened.close()


@pytest.mark.parametrize("quantity", ["0.005", "0.01"])
@pytest.mark.parametrize("guard_enabled", [False, True])
@pytest.mark.parametrize(
    ("entry_side", "stop_side", "stop_price"), [("BUY", "SELL", "59000"), ("SELL", "BUY", "61000")]
)
def test_full_recovers_real_executions_and_reopened_store_keeps_the_same_original(  # noqa: PLR0915 -- One ordered two-owner restart and its independent original venue observations.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    quantity: str,
    entry_side: str,
    stop_side: str,
    stop_price: str,
    *,
    guard_enabled: bool,
) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "core"
    directory.mkdir(mode=0o700)
    gate_path = tmp_path / "journal"
    gate_path.mkdir(mode=0o700)
    venue, venue_clock = world()
    exchange = OneWayGate(venue)
    guarded = GuardExchange(venue)
    trigger = Decimal(stop_price)
    signed_qty = Decimal(quantity) if entry_side == "BUY" else -Decimal(quantity)
    account = VenueId("BINANCE")
    book = RiskBook("LIVE")
    client = own_id("ent")
    key = WriteKey("BINANCE", "USD_M", "BTCUSDT", client)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = risk.runtime.clock
        assert type(clock) is ManualClock
        if guard_enabled:
            clock.step_utc_ns(support.NOW_NS - clock.now_utc_ns())
            signed_baseline(tmp_path, client, clock.now_utc_ns() - 1_000_000_000, trigger, guarded)
        venue_clock.step_utc_ns(clock.now_utc_ns() - venue_clock.now_utc_ns())
        first_journal = Journal(gate_path, boot_id=BOOT_A, clock=FakeClock())
        try:
            first_journal.record(key, client, WriteState("INTENT"), action=WriteAction("PLACE"))
            placed = venue.handle(order_request(client_id=client, side=entry_side))
            assert placed.status == 200
            original = placed.body.decode("utf8")
            exchange_id = json.loads(original)["orderId"]
            first_journal.record(
                key,
                client,
                WriteState("SENT"),
                action=WriteAction("PLACE"),
                status=placed.status,
                body=original,
            )
            venue.fill(exchange_id, quantity, "60000", commission="0.01", commission_asset="USDT")
            if guard_enabled:
                (native_fill,) = venue.fills
                guarded.post_commission(
                    str(native_fill["id"]), Decimal("0.01"), clock.now_utc_ns() // 1_000_000
                )
        finally:
            first_journal.close()
        journal = Journal(gate_path, boot_id=BOOT_B, clock=FakeClock())
        guard_cid = None
        guard_stop_price = None
        guard_stop_id = None
        if guard_enabled:
            clock.advance_ns(2_000_000_000)
            venue_clock.advance_ns(2_000_000_000)
            guard_cid = prelisten(tmp_path, guarded, journal, clock.now_utc_ns(), trigger)
            assert len(guarded.writes) == 1
            (native_stop,) = venue.algos.values()
            native_stop_body = native_stop.body()
            guard_stop_price = Decimal(str(native_stop_body["triggerPrice"]))
            guard_stop_id = str(native_stop_body["algoId"])

        async def open_model(opener: NativeReadOpener, *, deadline_ns: int) -> AccountFrame:
            return AccountFrame(exchange, journal, opener._purpose, deadline_ns)

        monkeypatch.setattr(NativeReadOpener, "open", open_model)

        async def run() -> None:  # noqa: PLR0915 -- Keep the actual pass and restart witness together.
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
                venue=account, clock=clock, max_age_ms=policy.account_max_age_ms
            )
            readers = {
                segment: BinanceReconReads(
                    VenueScope(book=book, venue_id=account, segment=segment),
                    reader=gate,
                    clock=clock,
                    listing=LISTING,
                )
                for segment in (ContractVenue("USD_M"), ContractVenue("COIN_M"))
            }
            try:
                async with compose_records(settings, risk, evaluate=False) as current:
                    source = NativeLocalStateSource(
                        risk.runtime,
                        risk.durable,
                        current.records._machine,
                        book=book,
                        venue_id=account,
                    )
                    recon = Recon(
                        book=book,
                        venue_id=account,
                        reads=readers,
                        clock=clock,
                        corrected=Corrected(clock),
                        local=source,
                        keys=policy,
                        boot_id=current.records._machine.boot_id,
                        account=account_reads,
                        async_local=source,
                    )
                    source.bind_recon(recon, account_reads, settings=settings)
                    await source.start(settings)
                    try:
                        initial = await source.read_local_state()
                        assert not initial.orders
                        assert not initial.journal_clients
                        assert not initial.recovered
                        deadlines: list[int] = []
                        observations: list[int] = []
                        recover = NativeLocalStateSource._recover_primary

                        async def observe_recovery(
                            owner: NativeLocalStateSource,
                            local: ReconLocalState,
                            read_set: ReadSet,
                            fills: list[VenueFill],
                            deadline: int,
                        ) -> tuple[RecoveredPrimary, ...]:
                            deadlines.append(deadline)
                            observations.append(clock.monotonic_ns())
                            result = await recover(owner, local, read_set, fills, deadline)
                            if len(deadlines) == 1:
                                # A changed monotonic reading exposes an illicit renewed deadline.
                                clock.advance_ns(1)
                            return result

                        with monkeypatch.context() as patch:
                            patch.setattr(
                                NativeLocalStateSource, "_recover_primary", observe_recovery
                            )
                            report = await recon.full("S5_BOOT", boot=True, execute=False)
                        assert len(deadlines) == 2
                        assert observations[1] > observations[0]
                        assert observations[1] < deadlines[0]
                        assert deadlines[0] == deadlines[1]
                        assert report is not None, recon.incidents
                        restored = await source.read_local_state()
                        (exposure,) = restored.recovered
                        assert exposure.position.signed_quantity == signed_qty
                        assert exposure.order.client_id == client
                        assert exposure.order.order_id == str(exchange_id)
                        assert exposure.original_response == original
                        if guard_enabled:
                            stop = exposure.working_stop
                            assert stop is not None
                            assert stop.row.client_id == guard_cid
                            joined = protection_join(restored, report.read, exposure.order.key)
                            assert joined.kind.value == "VERIFIED"
                            assert joined.stop_price == guard_stop_price
                            assert stop.row.side.value == stop_side
                            assert joined.keep_id == stop.row.algo_id
                            assert joined.keep_id == guard_stop_id
                            assert any(
                                row.rule.value == "D9"
                                and row.kind.value == "MATCH"
                                and row.key == exposure.position.key
                                and row.table_row == "RC-P01"
                                for row in report.verdicts.verdicts
                            )
                            assert not any(
                                action.kind.value == "CANCEL_BY_ID"
                                and action.target_id in {str(exchange_id), stop.row.algo_id}
                                for action in report.verdicts.actions
                            )
                        else:
                            assert exposure.working_stop is None
                        assert not restored.journal_clients
                        assert not restored.orders
                        assert (
                            exposure.position.key,
                            exposure.fills[0].trade_id,
                        ) in restored.fill_ids
                    finally:
                        await source.quiesce()
            finally:
                await read.close()
                await status.close()
                await profile.close()

        try:
            asyncio.run(run())
        finally:
            journal.close()
        financial_digest = risk.durable.repository._digest
        stamp = clock.now_utc_ns()
        wait_ms = risk.runtime.journal_timeout_ms

    reopened = ExecutionStoreRuntime(ManualClock(stamp), journal_timeout_ms=wait_ms)
    try:
        reopened.open_writer(core_database_settings(directory), wait_for_dead_holder=True)
        other_boot = OrderMachineRepository(
            reopened.core_writer, boot_id=BOOT_B, timeout_ms=wait_ms, settle_window_ns=SETTLE_NS
        )
        inventory = NativeReconRepository(
            reopened.intents, other_boot, timeout_ms=wait_ms
        ).inventory(book, account, financial_digest)
        (saved,) = inventory.recovered
        assert saved.order.order_id == str(exchange_id)
        assert saved.order.client_id == client
        assert saved.position.signed_quantity == signed_qty
        assert saved.original_response == original
        if guard_enabled:
            assert saved.working_stop is not None
            assert saved.working_stop.row.client_id == guard_cid
            second = Journal(gate_path, boot_id=BOOT_A, clock=FakeClock())
            try:
                assert prelisten(tmp_path, guarded, second, stamp, trigger) == guard_cid
                assert len(guarded.writes) == 1
                assert len(venue.orders) == 1
                (reopened_stop,) = venue.algos.values()
                assert str(reopened_stop.identity) == guard_stop_id
                assert Decimal(str(reopened_stop.body()["triggerPrice"])) == guard_stop_price
            finally:
                second.close()
        assert not inventory.machines
        assert not inventory.orders
        assert not inventory.ownership.dispatches
        (fill,) = saved.fills
        assert (
            fill.order_id,
            fill.quantity,
            fill.price,
            fill.commission,
            fill.commission_asset,
            fill.realized_pnl,
        ) == (
            str(exchange_id),
            Decimal(quantity),
            Decimal(60000),
            Decimal("0.01"),
            "USDT",
            Decimal(0),
        )
        assert exchange.methods == {"GET"}
    finally:
        reopened.close()


@pytest.mark.parametrize("refresh", ["control", "mark-append", "clock-event", "domain-event"])
def test_account_mark_audit_append_does_not_change_retained_entry_authority(  # noqa: PLR0915 -- One real risk/Store/venue lifetime.
    tmp_path: Path, refresh: str
) -> None:
    """A real same-version account observation cannot change retained entry inputs."""
    from tests.unit.execution.test_engine import (  # noqa: PLC0415 -- Existing real-entry harness.
        DEADLINE,
        START_MONO,
        AnsweringWrites,
        NativePlans,
        Orders,
        native_engine,
        snapshot_of,
    )
    from tests.unit.execution.test_native_tx1 import publication  # noqa: PLC0415
    from tests.unit.execution.test_reservations_handoff import handoff_rig  # noqa: PLC0415
    from tests.unit.recon.test_recon_fakebinance import BTC, Belief  # noqa: PLC0415
    from trader.execution.engine import ExecStatus  # noqa: PLC0415
    from trader.store.audit_db import AuditHead  # noqa: PLC0415
    from trader.store.connection import WriterConnection  # noqa: PLC0415
    from trader.store.repos.primary_recovery import (  # noqa: PLC0415
        record_account_position,
        record_account_position_captured,
    )
    from trader.sys.service.entry_admission import NativeEntryAdmission  # noqa: PLC0415
    from trader_domain.exec_ids import DispatchKey  # noqa: PLC0415
    from trader_domain.exec_machine import OrderState  # noqa: PLC0415
    from trader_domain.exec_plan import PlanFacts  # noqa: PLC0415
    from trader_domain.outcomes import OutcomeClass  # noqa: PLC0415
    from trader_domain.recovered_primary import RecoveredAccountPosition  # noqa: PLC0415
    from trader_domain.risk_inputs import InstrumentRiskSpec  # noqa: PLC0415
    from trader_domain.risk_verdict import ApprovedOrderIntent  # noqa: PLC0415
    from trader_domain.venue_models import OrderStatus  # noqa: PLC0415
    from trader_domain.venues import venue_of  # noqa: PLC0415

    directory = tmp_path / "core"
    directory.mkdir(mode=0o700)
    gate_directory = tmp_path / "gate"
    gate_directory.mkdir(mode=0o700)
    venue, venue_clock = world()
    placed = venue.handle(order_request(client_id="account-mark-existing"))
    assert placed.status == 200
    venue.fill(
        json.loads(placed.body)["orderId"],
        "0.01",
        "60000",
        commission="0.01",
        commission_asset="USDT",
    )
    with (
        handoff_rig(directory, requested_leverage=1) as risk,
        closing(Journal(gate_directory, boot_id=BOOT_B, clock=FakeClock())) as gate_journal,
    ):
        clock = risk.runtime.clock
        assert type(clock) is ManualClock
        manual_clock: ManualClock = clock
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        venue_clock.step_utc_ns(clock.now_utc_ns() - venue_clock.now_utc_ns())
        scope = VenueScope(
            book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        account_gate = OneWayGate(venue)

        class ReadOpener:
            async def open(self, *, deadline_ns: int) -> AccountFrame:
                return AccountFrame(account_gate, gate_journal, "gate.read", deadline_ns)

        native_gate = SboxGateReader(ReadOpener(), clock)
        if refresh in {"clock-event", "domain-event"}:
            native_gate.bind_exchange_clock(
                _OwnedExchangeTime(risk.durable.repository.clock_source(), clock)
            )
        reader = BinanceReconReads(
            scope,
            reader=native_gate if refresh in {"clock-event", "domain-event"} else account_gate,
            clock=clock,
            listing=LISTING,
        )
        recon = Recon(
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
            reads={ContractVenue.USD_M: reader},
            clock=clock,
            corrected=Corrected(clock),
            local=Belief(),
            keys=ReconKeys(),
            boot_id=BOOT_B if refresh == "domain-event" else "account-mark-audit-impact",
            history_start_ms=clock.now_utc_ns() // 1_000_000 - 1000,
        )

        async def account_read() -> ReadSet:
            report = await recon.full("ACCOUNT_MARK_AUDIT_IMPACT", boot=True, execute=False)
            assert report is not None
            return report.read

        def save(read: ReadSet) -> tuple[RecoveredAccountPosition, str, AuditHead]:
            def write(writer: WriterConnection) -> tuple[RecoveredAccountPosition, str, AuditHead]:
                with writer.transaction():
                    if refresh == "domain-event":
                        (segment,) = read.segments
                        position = record_account_position_captured(
                            writer,
                            clock,
                            segment.positions,
                            segment.position_mode,
                            BOOT_B,
                            BTC,
                            segment.algos,
                            observation_domain=(BOOT_B, "kernel-global"),
                        )
                    else:
                        position = record_account_position(writer, clock, read, BTC)
                    assert position is not None
                    audit = AuditLog(writer, clock)
                    evidence = account_position_evidence_ref(audit, (position.trade_ref,))
                    return position, evidence, audit.head()

            return risk.runtime.core_writer.call(write)

        initial_position, initial_evidence, _initial_head = save(asyncio.run(account_read()))
        initial_clock = (
            risk.runtime.core_writer.call(
                lambda writer: account_position_clock_receipts(
                    AuditLog(writer, clock), initial_position.trade_ref
                )
            )
            if refresh in {"clock-event", "domain-event"}
            else None
        )
        intent = risk.world.intents[0]
        orders = Orders(risk.runtime.journal, OrderState.SENT)
        writes = AnsweringWrites(
            VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue),
            OutcomeClass.ACCEPTED,
            snapshot_of(orders, OrderStatus.NEW),
        )
        engine, _admission = native_engine(risk, writes, orders, intent)
        engine._admission = NativeEntryAdmission(risk.runtime, risk.engine, publication(risk))

        class MarkPlans(NativePlans):
            async def inputs(
                self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
            ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
                original = await super().inputs(approved, key, deadline_ns=deadline_ns)
                if refresh != "control":
                    before_head = await asyncio.to_thread(
                        lambda: risk.runtime.core_writer.call(
                            lambda writer: AuditLog(writer, clock).head()
                        )
                    )
                    if refresh == "mark-append":
                        venue.set_prices("fapi", "BTCUSDT", mark="60100", contract="60100")
                    else:
                        manual_clock.advance_ns(1_000_000)
                    updated_read = await account_read()
                    position, evidence, head = await asyncio.to_thread(save, updated_read)
                    assert head != before_head
                    assert position.trade_ref == initial_position.trade_ref
                    assert position.state_ver == initial_position.state_ver
                    if refresh == "mark-append":
                        assert position.position.mark_price != initial_position.position.mark_price
                    else:
                        assert position.position.mark_price == initial_position.position.mark_price
                        stored = await asyncio.to_thread(
                            lambda: risk.runtime.core_writer.call(
                                lambda writer: account_position_clock_receipts(
                                    AuditLog(writer, clock), position.trade_ref
                                )
                            )
                        )
                        assert stored is not None
                        assert len(stored) == 2
                        assert initial_clock is not None
                        assert stored[0].request_id != initial_clock[0].request_id
                        assert stored[0].observation is not None
                        assert initial_clock[0].observation is not None
                        assert (
                            stored[0].observation.point.monotonic_ns
                            > initial_clock[0].observation.point.monotonic_ns
                        )
                    assert evidence == initial_evidence
                return original

        engine._plans = MarkPlans(risk)
        report = asyncio.run(engine.submit(intent, deadline_ns=DEADLINE))
        assert report.status is ExecStatus.RECORDED
        assert report.order_state is OrderState.ACKED
        assert len(writes.calls) == 1
