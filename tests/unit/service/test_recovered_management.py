"""Recovered review packs from the real Store, clock owner and signed-read codecs."""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import importlib.util
import json
import os
import threading
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.contract.venue.fixtures import algo_request, order_request, request, world
from tests.safebox.gate.fakes import BOOT_A, BOOT_B, FakeClock
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_recon_reads import LISTING
from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.brain import record_builders as brain_records
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_management_runtime import CALL_WINDOW_NS, WAIT_S, management_owner
from tests.unit.brain.test_runtime import Channel
from tests.unit.ctl.test_risk_instrument_source import _body
from tests.unit.execution.e12_support import filled_rig
from tests.unit.execution.test_recovered_account_management import (
    FreshSource,
    Guard,
    Writer,
)
from tests.unit.execution.test_recovered_account_management import (
    current as management_current,
)
from tests.unit.recon.test_primary_recovery import OneWayGate
from tests.unit.recon.test_recon_fakebinance import BTC, Belief, Corrected
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.fakes import FakeOperatingReader
from tests.unit.risk.test_collector import _terms
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Real STATUS fixture.
from tests.unit.service.test_lost_primary_native import AccountFrame
from tests.unit.service.test_native_operating_composition import _actual_case
from tests.unit.store.test_order_machine import SETTLE_NS
from trader.adapters.base.sbox_verbs import SboxGateReader
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.agent.brain import journal as brain_journal
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CallReceipt, CoreInvocationProducer
from trader.config.keys import RECON_ACCOUNT_MAX_AGE_MS
from trader.execution.recovered_account_management import (
    RecoveredAccountManagement,
    RecoveredManagementStatus,
)
from trader.recon.recon import Recon, ReconKeys
from trader.risk.engine import RiskEngine
from trader.risk.inputs import RepositoryClock, RiskCollector
from trader.risk.memory_store import EvaluationRequest
from trader.risk.recovered_management import (
    RecoveredRiskPacket,
    RecoveredRiskUnstampedError,
    recovered_audit_stamp,
)
from trader.store.audit_db import AuditLog
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.primary_recovery import (
    account_position_freshness_snapshot,
    invalidate_account_position_evidence,
    record_account_position,
    record_account_position_captured,
    recovered_account_positions,
)
from trader.sys.service import recon_runtime as recon_native
from trader.sys.service.brain_account_context import ContextIdentity, ContextIdentityReader
from trader.sys.service.recon_runtime import (
    ManagementCaptureReceipt,
    NativeLocalStateSource,
    NativeReconHeldError,
)
from trader.sys.service.recovered_management import (
    RecoveredManagementPackSource,
    RecoveredManagementUnavailableError,
    recovered_management_job,
    submit_recovered_management,
)
from trader.sys.service.recovered_risk_source import read_fresh_recovered_risk_snapshot
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_management import (
    UNKNOWN,
    ManagementInstrumentTermsV1,
    ManagementPack,
    ManagementProtectionV1,
)
from trader_domain.brain_records import (
    JournalEntry,
    ManagementReviewRecord,
    ManagementReviewRecordV2,
)
from trader_domain.brain_wire import BrainInvocationV2, ManagementCallRequest, request_sha256
from trader_domain.canonical_json import canonical_bytes, content_id
from trader_domain.clock import ManualClock
from trader_domain.clock_service import ObservedExchangeTime, OwnedExchangeObservation
from trader_domain.contract_family import ContractVenue
from trader_domain.manage_review import ReviewV2Action, ReviewV2Position
from trader_domain.manage_vocab import ExitCategory
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.recon_model import CapturedRead
from trader_domain.recovered_management import (
    RecoveredManagementRequest,
    normalize_recovered_review,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venue_models import VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox.gate.journal import Journal

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future
    from pathlib import Path

    from trader.admin.ctl.clock_service import _OwnedExchangeTime
    from trader.store.connection import WriterConnection
    from trader_domain.account_position_freshness import AccountPositionFreshnessSnapshot
    from trader_domain.clock import Clock
    from trader_domain.recovered_primary import RecoveredAccountPosition
    from trader_domain.risk_inputs import InstrumentRiskSpec


type FreshRiskSnapshot = tuple[
    RecoveredAccountPosition | None,
    str | None,
    tuple[int, ...],
    AccountPositionFreshnessSnapshot | None,
]


@pytest.mark.parametrize(
    "kind",
    [
        "quantity",
        "whole",
        "terms",
        "clock-offset",
        "receipt-no-offset",
        "stale",
        "other-boot",
        "no-current-time",
        "retained-cancel",
        "retained-collect",
        "retained-timeout",
        "retained-success",
        "retained-error",
        "retained-bound-identity",
        "retained-other-identity",
        "retained-horizon",
        "retained-submit",
        "retained-legacy",
        "retained-uncertain",
        "retained-read-retry",
        "retained-read-cancel",
        "retained-unavailable",
        "retained-binding-mismatch",
        "retained-identity-after-stale",
        "retained-wrong-boot",
        "retained-wrong-namespace",
        "retained-utc-expired",
        "retained-utc-before-capture",
        "retained-utc-after-capture",
        "recovered-risk-reader",
        "recovered-risk-packet",
        "recovered-risk-scope-router",
        "recovered-risk-cancel",
        "recovered-risk-cancel-collect",
        "recovered-risk-cancel-error",
        "recovered-risk-forward-utc",
        "late-risk-within-cap",
        "late-risk-after-cap",
        "late-risk-other-scope-stale",
        "late-risk-domain-changed",
        "recovered-risk-no-identity",
        "recovered-risk-no-horizon",
        "recovered-risk-wrong-namespace",
        "recovered-risk-writer-expired",
        "recovered-risk-read-late",
        "recovered-risk-stale",
        "recovered-risk-legacy",
        "recovered-risk-missing-mode-receipt",
        "recovered-risk-missing-algo-receipt",
        "recovered-risk-identity-after-stale",
        "producer-legacy-clock-domain",
        "producer-other-clock-domain",
        "recovered-risk-other-domain",
        "recovered-risk-bound-identity",
        "recovered-risk-other-identity",
        "mode-receipt-before-close",
    ],
)
def test_actual_account_clock_and_stop_build_the_native_management_pack(  # noqa: C901, PLR0911, PLR0912, PLR0915 -- One real Store and venue lifecycle.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owned_status_files: Path, kind: str
) -> None:
    venue, venue_clock = world()
    placed = venue.handle(order_request(client_id="account-no-original-intent"))
    assert placed.status == 200
    venue.fill(
        json.loads(placed.body)["orderId"],
        "0.01",
        "60000",
        commission="0.01",
        commission_asset="USDT",
    )
    if kind == "late-risk-other-scope-stale":
        eth_entry = venue.handle(
            order_request(client_id="scope-other-original", symbol="ETHUSDT", price="3000")
        )
        assert eth_entry.status == 200
        venue.fill(
            json.loads(eth_entry.body)["orderId"],
            "0.01",
            "3000",
            commission="0.01",
            commission_asset="USDT",
        )
    if kind == "whole":
        stop = venue.handle(
            request(
                "POST",
                "algoOrder",
                {
                    "algoType": "CONDITIONAL",
                    "symbol": "BTCUSDT",
                    "side": "SELL",
                    "type": "STOP_MARKET",
                    "triggerPrice": "59000",
                    "workingType": "MARK_PRICE",
                    "closePosition": "true",
                    "clientAlgoId": "external-whole-stop",
                },
            )
        )
    else:
        stop = venue.handle(algo_request(client_id="external-stop", workingType="MARK_PRICE"))
    assert stop.status == 200
    stop_id = str(json.loads(stop.body)["algoId"])
    gate_path = tmp_path / "gate"
    gate_path.mkdir(mode=0o700)
    with (
        _actual_case(tmp_path) as case,
        closing(Journal(gate_path, boot_id=BOOT_A, clock=FakeClock())) as journal,
    ):
        financial = case.bundle.financial
        assert type(financial) is DurableRiskPublication
        transport = case.bundle._transport
        assert type(transport) is ScriptedTransport
        if kind == "clock-offset":
            transport.server_offset_ns = 200_000_000
        assert asyncio.run(case.bundle.service.refresh_once()).value == "INSTALLED"
        clock = case.clock
        assert type(clock) is ManualClock
        listing_spec: InstrumentRiskSpec | None = None
        if kind == "terms":
            transport.on("/fapi/v1/exchangeInfo", response(_body(ContractVenue.USD_M)))
            listing = asyncio.run(case.bundle.market.fetch_instrument_risk(ContractVenue.USD_M))
            listing_spec = listing.spec("BTCUSDT")
            assert listing_spec is not None
        venue_clock.step_utc_ns(clock.now_utc_ns() - venue_clock.now_utc_ns())
        account_gate = OneWayGate(venue)

        class Opener:
            async def open(self, *, deadline_ns: int) -> AccountFrame:
                return AccountFrame(account_gate, journal, "gate.read", deadline_ns)

        gate = SboxGateReader(Opener(), clock)
        if kind == "receipt-no-offset":
            case.bundle.repository.clock_source().invalidate()
        exchange_time = case.bundle.exchange_time
        assert isinstance(exchange_time, ObservedExchangeTime)
        gate.bind_exchange_clock(exchange_time)
        scope = VenueScope(
            book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        reader = BinanceReconReads(scope, reader=gate, clock=clock, listing=LISTING)
        if kind == "mode-receipt-before-close":
            original_close = AccountFrame.close

            async def delayed_close(frame: AccountFrame) -> None:
                clock.advance_ns(5_000_000)
                await original_close(frame)

            with monkeypatch.context() as patch:
                patch.setattr(AccountFrame, "close", delayed_close)
                mode = asyncio.run(
                    reader.position_mode(
                        deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                    )
                )
            assert mode.snapshot is not None
            assert len(mode.clock_receipts) == 1
            (receipt,) = mode.clock_receipts
            assert receipt.read_id == "BN-UM-R-POSITION-SIDE-DUAL"
            assert receipt.observation is not None
            assert clock.monotonic_ns() - receipt.observation.point.monotonic_ns == 5_000_000
            return
        recon = Recon(
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
            reads={ContractVenue.USD_M: reader},
            clock=clock,
            corrected=Corrected(clock),
            local=Belief(),
            keys=ReconKeys(),
            boot_id=BOOT_B,
            history_start_ms=clock.now_utc_ns() // 1_000_000 - 1000,
        )
        report = asyncio.run(recon.full("MANAGEMENT_OBSERVATION", boot=True, execute=False))
        assert report is not None
        original_report = report
        eth = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")

        def retain(writer: WriterConnection) -> None:
            with writer.transaction():
                assert record_account_position(writer, clock, original_report.read, BTC) is not None
                if kind == "late-risk-other-scope-stale":
                    assert (
                        record_account_position(writer, clock, original_report.read, eth)
                        is not None
                    )
                if kind not in {"producer-legacy-clock-domain", "recovered-risk-legacy"}:
                    from trader.store.repos.primary_recovery import (  # noqa: PLC0415 -- Actual original read transaction.
                        record_account_position_captured,
                    )

                    (segment,) = (
                        row
                        for row in original_report.read.segments
                        if row.scope.segment is ContractVenue.USD_M
                    )
                    assert segment.positions is not None
                    assert segment.position_mode is not None
                    record_account_position_captured(
                        writer,
                        clock,
                        segment.positions,
                        segment.position_mode,
                        BOOT_B,
                        BTC,
                        segment.algos,
                        observation_domain=(BOOT_B, "kernel-global"),
                    )
                    if kind == "late-risk-other-scope-stale":
                        record_account_position_captured(
                            writer,
                            clock,
                            segment.positions,
                            segment.position_mode,
                            BOOT_B,
                            eth,
                            segment.algos,
                            observation_domain=(BOOT_B, "kernel-global"),
                        )

        case.store.core_writer.call(retain)
        if kind == "late-risk-other-scope-stale":
            max_age_ns = case.settings.get(RECON_ACCOUNT_MAX_AGE_MS) * 1_000_000
            gap_ns = max_age_ns // 4
            clock.advance_ns(max_age_ns - gap_ns)
            assert asyncio.run(case.bundle.service.refresh_once()).value == "INSTALLED"
            report = asyncio.run(recon.full("SCOPE_CURRENT_BTC", boot=True, execute=False))
            assert report is not None

            def retain_current_btc(writer: WriterConnection) -> None:
                with writer.transaction():
                    assert record_account_position(writer, clock, report.read, BTC) is not None
                    (segment,) = (
                        row
                        for row in report.read.segments
                        if row.scope.segment is ContractVenue.USD_M
                    )
                    assert segment.positions is not None
                    assert segment.position_mode is not None
                    record_account_position_captured(
                        writer,
                        clock,
                        segment.positions,
                        segment.position_mode,
                        BOOT_B,
                        BTC,
                        segment.algos,
                        observation_domain=(BOOT_B, "kernel-global"),
                    )

            case.store.core_writer.call(retain_current_btc)
        if kind == "receipt-no-offset":
            assert asyncio.run(case.bundle.service.refresh_once()).value == "INSTALLED"
        machine = OrderMachineRepository(
            case.store.core_writer,
            boot_id=BOOT_A if kind == "other-boot" else BOOT_B,
            timeout_ms=case.store.journal_timeout_ms,
            settle_window_ns=SETTLE_NS,
        )
        producer = RecoveredManagementPackSource(
            store=case.store,
            clock_bundle=case.bundle,
            machine=machine,
            settings=case.settings,
            scope=scope,
        )

        if kind == "recovered-risk-reader":
            module_name = "trader.sys.service.recovered_risk_source"
            assert importlib.util.find_spec(module_name) is not None, (
                "the native recovered Risk source is not bound"
            )
            source_module = importlib.import_module(module_name)
            pack = producer.capture(
                producer_ref="test:actual-account-owner",
                observation_domain=(BOOT_B, "kernel-global"),
            )
            document = pack.native_document()
            (position,) = document.positions
            current, evidence = case.store.core_writer.call(
                lambda writer: source_module.read_recovered_risk_snapshot(
                    writer, clock, position.trade_ref, (position.trade_ref,)
                )
            )
            assert current is not None
            assert current.trade_ref == position.trade_ref
            assert current.position.key == BTC
            assert current.position.signed_quantity == Decimal("0.01")
            assert evidence == document.evidence_ref
            missing_ref = content_id("trd_", {"test": "another-original-scope-position"})
            scope_refs = tuple(sorted((position.trade_ref, missing_ref)))
            still_current, missing_evidence = case.store.core_writer.call(
                lambda writer: source_module.read_recovered_risk_snapshot(
                    writer, clock, position.trade_ref, scope_refs
                )
            )
            assert still_current == current
            assert missing_evidence is None

            def lose_mode(writer: WriterConnection) -> None:
                with writer.transaction():
                    invalidate_account_position_evidence(
                        writer,
                        clock,
                        scope=scope,
                        receive_boot_id=BOOT_B,
                        received_ns=clock.monotonic_ns(),
                        reason="MODE_UNKNOWN",
                    )

            case.store.core_writer.call(lose_mode)
            uncertain, no_evidence = case.store.core_writer.call(
                lambda writer: source_module.read_recovered_risk_snapshot(
                    writer, clock, position.trade_ref, (position.trade_ref,)
                )
            )
            assert uncertain is not None
            assert uncertain.position.signed_quantity == Decimal("0.01")
            assert not uncertain.retired
            assert no_evidence is None
            return

        class Identity:
            def measure(self) -> ContextIdentity:
                return ContextIdentity(
                    boot_id=BOOT_A if kind == "retained-wrong-boot" else BOOT_B,
                    time_namespace="time:[123]"
                    if kind in {"retained-wrong-namespace", "recovered-risk-wrong-namespace"}
                    else "kernel-global",
                )

        def original_horizon(request_ref: str, span_ns: int) -> ManagementOperationHorizonV1:
            now_utc, now_mono = clock.now_utc_ns(), clock.monotonic_ns()
            return ManagementOperationHorizonV1(
                original_request_ref=request_ref,
                issued_utc_ns=now_utc if span_ns else now_utc - 1,
                deadline_utc_ns=now_utc + span_ns,
                issued_mono_ns=now_mono if span_ns else now_mono - 1,
                deadline_mono_ns=now_mono + span_ns,
                boot_id=BOOT_B,
                time_namespace="kernel-global",
            )

        if kind in {
            "recovered-risk-packet",
            "recovered-risk-scope-router",
            "recovered-risk-cancel",
            "recovered-risk-cancel-collect",
            "recovered-risk-cancel-error",
            "recovered-risk-forward-utc",
            "late-risk-within-cap",
            "late-risk-after-cap",
            "late-risk-other-scope-stale",
            "late-risk-domain-changed",
            "recovered-risk-no-identity",
            "recovered-risk-no-horizon",
            "recovered-risk-wrong-namespace",
            "recovered-risk-writer-expired",
            "recovered-risk-read-late",
            "recovered-risk-stale",
            "recovered-risk-legacy",
            "recovered-risk-missing-mode-receipt",
            "recovered-risk-missing-algo-receipt",
            "recovered-risk-identity-after-stale",
            "recovered-risk-other-domain",
            "recovered-risk-bound-identity",
            "recovered-risk-other-identity",
        }:
            desk_rig = (
                filled_rig(serial=991)
                if kind
                in {
                    "late-risk-within-cap",
                    "late-risk-after-cap",
                    "late-risk-other-scope-stale",
                    "late-risk-domain-changed",
                }
                else None
            )

            async def exercise_recovered_risk_packet() -> None:  # noqa: C901, PLR0912, PLR0915 -- One request and retained worker lifecycle.
                source_module = importlib.import_module("trader.sys.service.recovered_risk_source")
                source_type = getattr(source_module, "NativeRecoveredRiskSource", None)
                assert callable(source_type), "the native Risk packet source is not bound"
                risk_witness_cap = (
                    min(
                        FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                        case.settings.get(RECON_ACCOUNT_MAX_AGE_MS) * 1_000_000,
                        case.bundle._settings.clock_policy.max_sample_age_s * 1_000_000_000,
                    )
                    // 2
                )
                horizon = original_horizon(
                    "test:original-management-request",
                    risk_witness_cap
                    if kind
                    in {
                        "late-risk-within-cap",
                        "late-risk-after-cap",
                        "late-risk-other-scope-stale",
                        "late-risk-domain-changed",
                    }
                    else FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
                (account_segment,) = (
                    row for row in report.read.segments if row.scope.segment is ContractVenue.USD_M
                )
                assert account_segment.positions is not None
                assert account_segment.position_mode is not None
                mode_read = account_segment.position_mode
                if kind == "recovered-risk-missing-mode-receipt":
                    legacy_reader = BinanceReconReads(
                        scope, reader=account_gate, clock=clock, listing=LISTING
                    )
                    legacy_mode = await legacy_reader.position_mode(
                        deadline_ns=horizon.deadline_mono_ns
                    )
                    assert legacy_mode.snapshot is not None
                    assert not legacy_mode.clock_receipts
                    mode_read = CapturedRead(
                        scope,
                        clock.monotonic_ns(),
                        VenueResult(legacy_mode.outcome, (legacy_mode.snapshot,)),
                        complete=True,
                    )

                def retain_original_domain(writer: WriterConnection) -> None:
                    with writer.transaction():
                        from trader.store.repos.primary_recovery import (  # noqa: PLC0415 -- Actual Store fixture.
                            record_account_position_captured,
                        )

                        record_account_position_captured(
                            writer,
                            clock,
                            account_segment.positions,
                            mode_read,
                            BOOT_B,
                            BTC,
                            account_segment.algos,
                            observation_domain=(
                                BOOT_B,
                                "time:[456]"
                                if kind == "recovered-risk-other-domain"
                                else "kernel-global",
                            ),
                        )

                if kind != "recovered-risk-legacy":
                    case.store.core_writer.call(retain_original_domain)
                pack = producer.capture(
                    producer_ref="test:actual-account-owner",
                    observation_domain=(BOOT_B, "kernel-global"),
                )
                if kind == "recovered-risk-missing-algo-receipt":
                    legacy_reader = BinanceReconReads(
                        scope, reader=account_gate, clock=clock, listing=LISTING
                    )
                    legacy_algos = await legacy_reader.working_algos(
                        BTC, deadline_ns=horizon.deadline_mono_ns
                    )
                    assert legacy_algos.snapshot is not None
                    assert not legacy_algos.clock_receipts
                    algo_read = CapturedRead(
                        scope, clock.monotonic_ns(), legacy_algos, complete=True
                    )

                    def retain_without_algo_receipt(writer: WriterConnection) -> None:
                        from trader.store.repos.primary_recovery import (  # noqa: PLC0415 -- Original Store transaction.
                            record_account_position_captured,
                        )

                        with writer.transaction():
                            record_account_position_captured(
                                writer,
                                clock,
                                account_segment.positions,
                                mode_read,
                                BOOT_B,
                                BTC,
                                algo_read,
                                observation_domain=(BOOT_B, "kernel-global"),
                            )

                    case.store.core_writer.call(retain_without_algo_receipt)
                job = recovered_management_job(
                    pack,
                    provider_id=ProviderId.CODEX_CLI,
                    account_id="acc_" + "0" * 26,
                    model_id="gpt-5.2",
                    original_request_ref=horizon.original_request_ref,
                    deadline_utc_ns=horizon.deadline_utc_ns,
                )
                call = job.request
                assert isinstance(call, ManagementCallRequest)
                positions = case.store.core_writer.call(
                    lambda writer: recovered_account_positions(AuditLog(writer, clock))
                )
                if kind == "late-risk-other-scope-stale":
                    assert len(positions) == 2
                    (position,) = tuple(row for row in positions if row.position.key == BTC)
                else:
                    (position,) = positions
                action = ReviewV2Position(
                    position.trade_ref,
                    position.state_ver,
                    ReviewV2Action.TIGHTEN_STOP
                    if kind == "recovered-risk-missing-algo-receipt"
                    else ReviewV2Action.CLOSE,
                    None,
                    Decimal(59001) if kind == "recovered-risk-missing-algo-receipt" else None,
                    None,
                    ExitCategory.THESIS_INVALIDATED,
                    (),
                )
                request_hash, result_hash = "1" * 64, "4" * 64
                request = RecoveredManagementRequest(
                    position=position,
                    action=action,
                    scope=call.scope,
                    delivery_ref=content_id(
                        "rvd_",
                        {"request_record_hash": request_hash, "result_record_hash": result_hash},
                    ),
                    request_id=call.request_id,
                    request_record_hash=request_hash,
                    dispatch_record_hash="2" * 64,
                    invocation_record_hash="3" * 64,
                    result_record_hash=result_hash,
                    horizon=None if kind == "recovered-risk-no-horizon" else horizon,
                )
                if kind in {
                    "late-risk-within-cap",
                    "late-risk-after-cap",
                    "late-risk-other-scope-stale",
                    "late-risk-domain-changed",
                }:
                    command = normalize_recovered_review(
                        position, action, None, mark=position.position.mark_price
                    )
                    assert command is not None
                    request = request.model_copy(update={"final_command": command})
                expected = case.bundle.repository.read(RiskBook.LIVE)
                assert expected is not None
                owner = NativeLocalStateSource(
                    case.store,
                    financial,
                    machine,
                    book=RiskBook.LIVE,
                    venue_id=VenueId.BINANCE,
                )
                await owner.start(case.settings)
                original_worker = owner._owned_jobs
                entered, release = threading.Event(), threading.Event()
                holder: asyncio.Task[None] | None = None
                release_writer: threading.Event | None = None
                captured_freshness: list[object] = []
                original_snapshot_read = read_fresh_recovered_risk_snapshot

                def observe_original_snapshot(
                    writer: WriterConnection,
                    source_clock: Clock,
                    trade_ref: str,
                    scope_refs: tuple[str, ...],
                    domain: tuple[str, str],
                    max_age_ms: int,
                ) -> FreshRiskSnapshot:
                    result = original_snapshot_read(
                        writer, source_clock, trade_ref, scope_refs, domain, max_age_ms
                    )
                    captured_freshness.append(result[3])
                    return result

                monkeypatch.setattr(
                    recon_native, "read_recovered_risk_snapshot", observe_original_snapshot
                )
                bound_identity = Identity()
                if kind in {"recovered-risk-bound-identity", "recovered-risk-other-identity"}:
                    owner.bind_context_identity_reader(bound_identity)

                original_error = RuntimeError("original risk worker failed")

                class WaitingIdentity(Identity):
                    calls = 0

                    def measure(self) -> ContextIdentity:
                        self.calls += 1
                        entered.set()
                        if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            raise TimeoutError("test risk read release")
                        if kind == "recovered-risk-cancel-error":
                            raise original_error
                        if kind == "late-risk-domain-changed" and self.calls >= 3:
                            return ContextIdentity(boot_id=BOOT_A, time_namespace="kernel-global")
                        return super().measure()

                class DelayedSecondIdentity(Identity):
                    calls = 0

                    def measure(self) -> ContextIdentity:
                        self.calls += 1
                        if self.calls == 2:
                            age_ms = case.settings.get(RECON_ACCOUNT_MAX_AGE_MS) + 1
                            assert age_ms < FUNCTIONAL_JOURNAL_WAIT_MS
                            clock.advance_ns(age_ms * 1_000_000)
                        return super().measure()

                try:
                    identity = None if kind == "recovered-risk-no-identity" else Identity()
                    if kind == "recovered-risk-bound-identity":
                        identity = bound_identity
                    if kind in {
                        "recovered-risk-cancel",
                        "recovered-risk-cancel-collect",
                        "recovered-risk-cancel-error",
                        "late-risk-within-cap",
                        "late-risk-after-cap",
                        "late-risk-other-scope-stale",
                        "late-risk-domain-changed",
                    }:
                        identity = WaitingIdentity()
                    if kind == "recovered-risk-identity-after-stale":
                        identity = DelayedSecondIdentity()
                    source = source_type(owner=owner, identity=identity)
                    if kind == "recovered-risk-scope-router":
                        router_type = getattr(source_module, "NativeRecoveredScopeRouter", None)
                        assert callable(router_type), "the native scoped Risk route is not bound"
                        router = router_type()
                        with pytest.raises(source_module.CollectorUnavailable):
                            await router.collect_recovered(request, expected.stamp)
                        other = router_type()
                        other.bind(
                            VenueScope(
                                book=RiskBook.LIVE,
                                venue_id=VenueId.BINANCE,
                                segment=ContractVenue.COIN_M,
                            ),
                            source,
                        )
                        with pytest.raises(source_module.CollectorUnavailable):
                            await other.collect_recovered(request, expected.stamp)
                        other.close()
                        router.bind(scope, source)
                        with pytest.raises(source_module.CollectorUnavailable):
                            router.bind(scope, source)
                        source = router
                    if kind in {
                        "late-risk-within-cap",
                        "late-risk-after-cap",
                        "late-risk-other-scope-stale",
                        "late-risk-domain-changed",
                    }:
                        pending = asyncio.create_task(
                            source.collect_recovered(request, expected.stamp)
                        )
                        assert await asyncio.to_thread(
                            entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        pending.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await pending
                        capture = owner._recovered_risk_capture
                        assert capture is not None
                        release.set()
                        await asyncio.shield(capture.bridge)
                        original_packet = capture.bridge.result()
                        assert isinstance(original_packet, RecoveredRiskPacket)
                        retained_scope_times: tuple[int, int] | None = None
                        if kind == "late-risk-other-scope-stale":

                            def scope_receipts(writer: WriterConnection) -> tuple[int, int]:
                                audit = AuditLog(writer, clock)
                                snapshots = {
                                    row.position.key: account_position_freshness_snapshot(
                                        audit, row.trade_ref
                                    )
                                    for row in positions
                                }
                                btc_receipt, eth_receipt = snapshots[BTC], snapshots[eth]
                                assert btc_receipt is not None
                                assert eth_receipt is not None
                                assert btc_receipt.position_received_ns is not None
                                assert eth_receipt.position_received_ns is not None
                                return (
                                    btc_receipt.position_received_ns,
                                    eth_receipt.position_received_ns,
                                )

                            retained_scope_times = case.store.core_writer.call(scope_receipts)
                            btc_received, eth_received = retained_scope_times
                            assert eth_received < btc_received <= original_packet.monotonic_ns
                            assert original_packet.monotonic_ns - eth_received <= max_age_ns
                        if kind == "late-risk-after-cap":
                            clock.advance_ns(horizon.deadline_mono_ns - clock.monotonic_ns())
                        elif kind == "late-risk-other-scope-stale":
                            clock.advance_ns(gap_ns + 1)
                            assert clock.monotonic_ns() < horizon.deadline_mono_ns
                            assert retained_scope_times is not None
                            btc_received, eth_received = retained_scope_times
                            assert clock.monotonic_ns() - eth_received > max_age_ns
                            assert clock.monotonic_ns() - btc_received <= max_age_ns
                        case_inputs = entry_case()
                        collector = RiskCollector(
                            financial.repository,
                            venues={},
                            operating=FakeOperatingReader(),
                            clock=RepositoryClock(financial.repository),
                            terms=_terms(case_inputs[5]),
                            offline_limits=case_inputs[2],
                            recovered_source=source,
                        )
                        answer = await RiskEngine(
                            financial.repository, collector
                        ).evaluate_recovered(request)
                        receipt = financial.repository.lookup(EvaluationRequest(request))
                        assert receipt is not None
                        assert receipt.answer == answer
                        assert owner._recovered_risk_capture is None
                        assert capture.bridge.result() is original_packet
                        assert original_packet.decision_mono_ns is None
                        assert original_packet.decision_domain is None
                        assert len(captured_freshness) == 1
                        assert desk_rig is not None
                        rig = desk_rig
                        management_writer, guard = Writer(), Guard()
                        adapter = RecoveredAccountManagement(
                            clock=clock,
                            source=FreshSource(management_current(request)),
                            guard=guard,
                            writer=management_writer,
                            desk=rig.desk,
                        )
                        before_submit = tuple(rig.executed("submit_algo"))
                        before_cancel = tuple(rig.executed("cancel_algo"))
                        if kind == "late-risk-after-cap":
                            outcome = await adapter.execute(request, answer)
                            assert outcome.status is RecoveredManagementStatus.HELD
                            assert outcome.code is RiskCode.STALE_INTENT
                            assert management_writer.orders == []
                            assert tuple(rig.executed("submit_algo")) == before_submit
                            assert tuple(rig.executed("cancel_algo")) == before_cancel
                            print(  # noqa: T201 -- The measured facts are retained in diagnostic logs.
                                "P6_LATE_RISK",
                                answer.verdict.decision.value,
                                [code.value for code in answer.verdict.reason_codes],
                                "durable",
                                receipt.answer.verdict.decision.value,
                                "OMS",
                                outcome.status.value,
                                "writes",
                                len(management_writer.orders),
                            )
                            assert answer.verdict.reason_codes == (RiskCode.STALE_INTENT,)
                        elif kind == "late-risk-domain-changed":
                            assert answer.verdict.reason_codes == (RiskCode.STATE_NOT_RESTORED,)
                        elif kind == "late-risk-other-scope-stale":
                            print(  # noqa: T201 -- The measured facts are retained in diagnostic logs.
                                "P6_SCOPE_RISK",
                                answer.verdict.decision.value,
                                [code.value for code in answer.verdict.reason_codes],
                                "durable",
                                receipt.answer.verdict.decision.value,
                            )
                            assert answer.verdict.reason_codes == (RiskCode.UNKNOWN_POSITION_STATE,)
                        else:
                            print(  # noqa: T201 -- The measured facts are retained in diagnostic logs.
                                "P6_WITHIN_RISK",
                                answer.verdict.decision.value,
                                "durable",
                                receipt.answer.verdict.decision.value,
                            )
                            assert answer.verdict.decision is VerdictDecision.APPROVED
                        return
                    if kind == "recovered-risk-forward-utc":
                        clock.step_utc_ns(horizon.deadline_utc_ns + 1 - clock.now_utc_ns())
                    if kind == "recovered-risk-stale":
                        age_ms = case.settings.get(RECON_ACCOUNT_MAX_AGE_MS) + 1
                        assert age_ms < FUNCTIONAL_JOURNAL_WAIT_MS
                        clock.advance_ns(age_ms * 1_000_000)
                    if kind in {
                        "recovered-risk-no-identity",
                        "recovered-risk-no-horizon",
                        "recovered-risk-other-identity",
                    }:
                        with pytest.raises(NativeReconHeldError, match="ORIGINAL_UNAVAILABLE"):
                            await source.collect_recovered(request, expected.stamp)
                        assert original_worker is not None
                        assert not original_worker.uncollected
                        return
                    if kind in {
                        "recovered-risk-cancel",
                        "recovered-risk-cancel-collect",
                        "recovered-risk-cancel-error",
                    }:
                        pending = asyncio.create_task(
                            source.collect_recovered(request, expected.stamp)
                        )
                        assert await asyncio.to_thread(
                            entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        assert original_worker is not None
                        assert not original_worker._collect_lock.locked()
                        pending.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await pending
                        busy_stamp = (
                            replace(expected.stamp, revision=expected.stamp.revision + 1)
                            if kind
                            in {"recovered-risk-cancel-collect", "recovered-risk-cancel-error"}
                            else expected.stamp
                        )
                        with pytest.raises(NativeReconHeldError, match="ORIGINAL_BUSY"):
                            await source.collect_recovered(request, busy_stamp)
                        release.set()
                        if kind in {"recovered-risk-cancel-collect", "recovered-risk-cancel-error"}:
                            capture = owner._recovered_risk_capture
                            assert capture is not None
                            await asyncio.wait((capture.bridge,))
                            other_stamp = replace(
                                expected.stamp, revision=expected.stamp.revision + 1
                            )
                            other_request = request.model_copy(
                                update={"request_id": content_id("req_", {"test": "other-risk"})}
                            )
                            with pytest.raises(NativeReconHeldError, match="ORIGINAL_BUSY"):
                                await source.collect_recovered(request, other_stamp)
                            with pytest.raises(NativeReconHeldError, match="ORIGINAL_BUSY"):
                                await source.collect_recovered(other_request, expected.stamp)
                            if kind == "recovered-risk-cancel-error":
                                for _ in range(2):
                                    with pytest.raises(RuntimeError) as caught:
                                        await source.collect_recovered(request, expected.stamp)
                                    assert caught.value is original_error
                                assert owner._recovered_risk_capture is capture
                                return
                            packet = await source.collect_recovered(request, expected.stamp)
                            physical = capture.bridge.result()
                            assert isinstance(physical, RecoveredRiskPacket)
                            assert packet.monotonic_ns == physical.monotonic_ns
                            assert packet.core_utc_ns == physical.core_utc_ns
                            assert packet.account_freshness == physical.account_freshness
                            assert (
                                packet.oldest_scope_receipt_ns == physical.oldest_scope_receipt_ns
                            )
                            assert packet.decision_mono_ns == clock.monotonic_ns()
                            next_packet = await source.collect_recovered(request, other_stamp)
                            assert next_packet.expected == other_stamp
                        else:
                            await owner.quiesce()
                            packet = owner.completed_recovered_risk_capture(request, expected.stamp)
                    elif kind == "recovered-risk-writer-expired":
                        writer = case.store.core_writer
                        holding, queued, release_writer = (
                            threading.Event(),
                            threading.Event(),
                            threading.Event(),
                        )
                        snapshot_calls: list[bool] = []

                        def hold_writer(_writer: WriterConnection) -> None:
                            holding.set()
                            if not release_writer.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                                raise TimeoutError("test writer release")

                        holder = asyncio.create_task(asyncio.to_thread(writer.call, hold_writer))
                        assert await asyncio.to_thread(
                            holding.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        original_submit = writer._submit_work
                        original_read = observe_original_snapshot

                        def submit(
                            operation: Callable[[WriterConnection], object],
                        ) -> Future[object]:
                            result = original_submit(operation)
                            queued.set()
                            return result

                        def read(
                            writer: WriterConnection,
                            source_clock: Clock,
                            trade_ref: str,
                            scope_refs: tuple[str, ...],
                            domain: tuple[str, str],
                            max_age_ms: int,
                        ) -> FreshRiskSnapshot:
                            snapshot_calls.append(True)
                            return original_read(
                                writer, source_clock, trade_ref, scope_refs, domain, max_age_ms
                            )

                        monkeypatch.setattr(writer, "_submit_work", submit)
                        monkeypatch.setattr(recon_native, "read_recovered_risk_snapshot", read)
                        try:
                            pending = asyncio.create_task(
                                source.collect_recovered(request, expected.stamp)
                            )
                            assert await asyncio.to_thread(
                                queued.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                            )
                            clock.advance_ns(horizon.deadline_mono_ns - clock.monotonic_ns())
                        finally:
                            release_writer.set()
                        await holder
                        packet = await pending
                        assert not snapshot_calls, "the original expired before Writer snapshot I/O"
                        assert packet.monotonic_ns >= horizon.deadline_mono_ns
                    elif kind == "recovered-risk-read-late":
                        snapshot_done = threading.Event()
                        original_read = observe_original_snapshot

                        def read_then_hold(
                            writer: WriterConnection,
                            source_clock: Clock,
                            trade_ref: str,
                            scope_refs: tuple[str, ...],
                            domain: tuple[str, str],
                            max_age_ms: int,
                        ) -> FreshRiskSnapshot:
                            result = original_read(
                                writer, source_clock, trade_ref, scope_refs, domain, max_age_ms
                            )
                            snapshot_done.set()
                            if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                                raise TimeoutError("test completed read release")
                            return result

                        monkeypatch.setattr(
                            recon_native, "read_recovered_risk_snapshot", read_then_hold
                        )
                        pending = asyncio.create_task(
                            source.collect_recovered(request, expected.stamp)
                        )
                        assert await asyncio.to_thread(
                            snapshot_done.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        clock.advance_ns(horizon.deadline_mono_ns - clock.monotonic_ns())
                        release.set()
                        packet = await pending
                        assert (
                            horizon.remaining_ns(
                                monotonic_ns=packet.monotonic_ns,
                                boot_id=packet.boot_id,
                                time_namespace=packet.time_namespace,
                            )
                            is None
                        )
                    else:
                        packet = await source.collect_recovered(request, expected.stamp)
                    if kind == "recovered-risk-scope-router":
                        source.close()
                        with pytest.raises(source_module.CollectorUnavailable):
                            await source.collect_recovered(request, expected.stamp)
                    assert isinstance(packet, RecoveredRiskPacket)
                    assert packet.request is request
                    assert packet.expected == expected.stamp
                    assert packet.account_max_age_ns == (
                        case.settings.get(RECON_ACCOUNT_MAX_AGE_MS) * 1_000_000
                    )
                    assert packet.account_freshness == (
                        captured_freshness[0] if captured_freshness else None
                    )
                    if kind == "recovered-risk-legacy":
                        assert packet.account_freshness is None
                    elif kind not in {
                        "recovered-risk-wrong-namespace",
                        "recovered-risk-writer-expired",
                    }:
                        assert packet.account_freshness is not None
                        assert packet.account_freshness.trade_ref == position.trade_ref
                        assert packet.account_freshness.state_ver == position.state_ver
                        assert packet.account_freshness.receive_boot_id == BOOT_B
                        assert packet.account_freshness.time_namespace == (
                            "time:[456]"
                            if kind == "recovered-risk-other-domain"
                            else "kernel-global"
                        )
                        (position_receipt,) = account_segment.positions.result.clock_receipts
                        assert position_receipt.observation is not None
                        assert packet.account_freshness.position_received_ns == (
                            position_receipt.observation.point.monotonic_ns
                        )
                        if kind == "recovered-risk-missing-mode-receipt":
                            assert packet.account_freshness.mode_received_ns is None
                        else:
                            (mode_receipt,) = account_segment.position_mode.result.clock_receipts
                            assert mode_receipt.observation is not None
                            assert packet.account_freshness.mode_received_ns == (
                                mode_receipt.observation.point.monotonic_ns
                            )
                    if kind == "recovered-risk-missing-algo-receipt":
                        assert position.stop_price == Decimal(59000)
                        assert packet.account_freshness is not None
                        assert packet.account_freshness.position_received_ns is not None
                        assert packet.account_freshness.mode_received_ns is not None
                        assert packet.account_freshness.algo_received_ns is None
                    if kind in {
                        "recovered-risk-wrong-namespace",
                        "recovered-risk-writer-expired",
                    }:
                        assert packet.current is None
                        assert packet.current_evidence_ref is None
                    elif kind in {
                        "recovered-risk-stale",
                        "recovered-risk-read-late",
                        "recovered-risk-legacy",
                        "recovered-risk-missing-mode-receipt",
                        "recovered-risk-identity-after-stale",
                        "recovered-risk-other-domain",
                    }:
                        assert packet.current == position
                        assert packet.current_evidence_ref is None
                    else:
                        assert packet.current == position
                        assert packet.current_evidence_ref == call.scope.evidence_ref
                    assert packet.core_utc_ns == clock.now_utc_ns()
                    assert packet.monotonic_ns == clock.monotonic_ns()
                    assert (packet.boot_id, packet.time_namespace) == (
                        BOOT_B,
                        "time:[123]"
                        if kind == "recovered-risk-wrong-namespace"
                        else "kernel-global",
                    )
                    assert packet.audit_utc_ns is None
                    with pytest.raises(RecoveredRiskUnstampedError):
                        recovered_audit_stamp(packet)
                    assert owner._owned_jobs is original_worker
                finally:
                    release.set()
                    if holder is not None and not holder.done():
                        assert release_writer is not None
                        release_writer.set()
                        await holder
                    await owner.quiesce()

            asyncio.run(exercise_recovered_risk_packet())
            return

        if kind in {
            "retained-horizon",
            "retained-submit",
            "retained-legacy",
            "retained-uncertain",
            "retained-read-retry",
            "retained-read-cancel",
            "retained-unavailable",
            "retained-binding-mismatch",
            "retained-identity-after-stale",
            "retained-wrong-boot",
            "retained-wrong-namespace",
            "retained-utc-expired",
            "retained-utc-before-capture",
            "retained-utc-after-capture",
        }:

            async def exercise_original_horizon() -> None:  # noqa: PLR0915 -- One retained original horizon lifecycle.
                owner = NativeLocalStateSource(
                    case.store,
                    financial,
                    machine,
                    book=RiskBook.LIVE,
                    venue_id=VenueId.BINANCE,
                )
                await owner.start(case.settings)
                horizon = original_horizon(
                    "test:original-management-request", FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                try:
                    if kind in {"retained-utc-expired", "retained-utc-before-capture"}:
                        original_capture = producer.capture
                        entered: list[str] = []

                        def observe_capture(
                            *,
                            producer_ref: str,
                            observation_domain: tuple[str, str] | None = None,
                            identity: ContextIdentityReader | None = None,
                        ) -> ManagementPack:
                            entered.append(producer_ref)
                            return original_capture(
                                producer_ref=producer_ref,
                                observation_domain=observation_domain,
                                identity=identity,
                            )

                        monkeypatch.setattr(producer, "capture", observe_capture)
                        original_mono = clock.monotonic_ns()
                        clock.step_utc_ns(horizon.deadline_utc_ns - clock.now_utc_ns())
                        # The actual corrected venue clock may independently be unavailable
                        # after a wall step; that is not a manufactured pack or time.
                        refusal: list[str] = []
                        try:
                            await owner.capture_management_pack(
                                producer=producer,
                                producer_ref="test:actual-account-owner",
                                horizon=horizon,
                                identity=Identity(),
                            )
                        except RecoveredManagementUnavailableError as error:
                            refusal.append(str(error))
                        assert clock.monotonic_ns() == original_mono
                        assert entered == ["test:actual-account-owner"]
                        print("P6_CAPTURE_CORRECTED_CLOCK", refusal)  # noqa: T201 -- Retain the actual independent clock outcome.
                        return
                    if kind not in {
                        "retained-horizon",
                        "retained-utc-after-capture",
                        "retained-submit",
                        "retained-legacy",
                        "retained-uncertain",
                        "retained-read-retry",
                        "retained-read-cancel",
                        "retained-unavailable",
                        "retained-binding-mismatch",
                        "retained-identity-after-stale",
                    }:
                        calls: list[str] = []
                        original = producer.capture

                        def capture(
                            *,
                            producer_ref: str,
                            observation_domain: tuple[str, str] | None = None,
                            identity: ContextIdentityReader | None = None,
                        ) -> ManagementPack:
                            calls.append(producer_ref)
                            return original(
                                producer_ref=producer_ref,
                                observation_domain=observation_domain,
                                identity=identity,
                            )

                        monkeypatch.setattr(producer, "capture", capture)
                        with pytest.raises(NativeReconHeldError, match="ORIGINAL_HORIZON_UNKNOWN"):
                            await owner.capture_management_pack(
                                producer=producer,
                                producer_ref="test:actual-account-owner",
                                horizon=horizon,
                                identity=Identity(),
                            )
                        assert not calls
                        return

                    class DelayedIdentity(Identity):
                        calls = 0

                        def measure(self) -> ContextIdentity:
                            self.calls += 1
                            if self.calls == 2:
                                age_ms = case.settings.get(RECON_ACCOUNT_MAX_AGE_MS) + 1
                                assert age_ms < FUNCTIONAL_JOURNAL_WAIT_MS
                                clock.advance_ns(age_ms * 1_000_000)
                            return super().measure()

                    if kind == "retained-identity-after-stale":
                        with pytest.raises(
                            RecoveredManagementUnavailableError,
                            match="RECOVERED_MANAGEMENT_POSITION_STALE",
                        ):
                            await owner.capture_management_pack(
                                producer=producer,
                                producer_ref="test:actual-account-owner",
                                horizon=horizon,
                                identity=DelayedIdentity(),
                            )
                        return
                    identity_reader = Identity()
                    if kind in {
                        "retained-submit",
                        "retained-legacy",
                        "retained-uncertain",
                        "retained-read-retry",
                        "retained-read-cancel",
                        "retained-unavailable",
                        "retained-binding-mismatch",
                    }:
                        owner.bind_context_identity_reader(identity_reader)
                    receipt = await owner.capture_management_pack(
                        producer=producer,
                        producer_ref="test:actual-account-owner",
                        horizon=horizon,
                        identity=identity_reader,
                    )
                    assert receipt.horizon is horizon
                    assert receipt.pack.native_document().positions[0].instrument == BTC
                    if kind == "retained-utc-after-capture":
                        actual_as_of = receipt.pack.native_document().as_of_ns
                        original_mono = clock.monotonic_ns()
                        clock.step_utc_ns(horizon.deadline_utc_ns - clock.now_utc_ns())
                        same = owner.completed_management_capture(
                            request_ref=horizon.original_request_ref
                        )
                        assert same.horizon is horizon
                        assert same.pack == receipt.pack
                        assert same.pack.native_document().as_of_ns == actual_as_of
                        assert clock.monotonic_ns() == original_mono
                        assert not same.expired
                        return
                    if kind in {
                        "retained-submit",
                        "retained-legacy",
                        "retained-uncertain",
                        "retained-read-retry",
                        "retained-read-cancel",
                        "retained-unavailable",
                        "retained-binding-mismatch",
                    }:
                        monkeypatch.setattr(status_data, "_IdentityData", lambda: identity_reader)
                        await _submit_actual_pack(
                            tmp_path,
                            owned_status_files,
                            clock,
                            receipt.pack,
                            capture=receipt,
                            capture_owner=owner,
                            monkeypatch=monkeypatch,
                            legacy=kind == "retained-legacy",
                            scenario=kind,
                        )
                finally:
                    await owner.quiesce()

            asyncio.run(exercise_original_horizon())
            return
        if kind in {
            "retained-cancel",
            "retained-collect",
            "retained-timeout",
            "retained-success",
            "retained-error",
            "retained-bound-identity",
            "retained-other-identity",
        }:

            async def exercise_retained_capture() -> None:  # noqa: PLR0915 -- One original request and its complete worker lifecycle.
                owner = NativeLocalStateSource(
                    case.store,
                    financial,
                    machine,
                    book=RiskBook.LIVE,
                    venue_id=VenueId.BINANCE,
                )
                await owner.start(case.settings)
                identity_reader = Identity()
                if kind in {"retained-bound-identity", "retained-other-identity"}:
                    owner.bind_context_identity_reader(identity_reader)
                entered, release = threading.Event(), threading.Event()
                original = producer.capture
                captured: list[ManagementPack] = []
                worker_threads: list[int] = []

                def delayed(
                    *,
                    producer_ref: str,
                    observation_domain: tuple[str, str] | None = None,
                    identity: ContextIdentityReader | None = None,
                ) -> ManagementPack:
                    worker_threads.append(threading.get_ident())
                    entered.set()
                    if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        raise TimeoutError("test capture release")
                    pack = original(
                        producer_ref=producer_ref,
                        observation_domain=observation_domain,
                        identity=identity,
                    )
                    captured.append(pack)
                    return pack

                monkeypatch.setattr(producer, "capture", delayed)
                try:
                    capture = getattr(owner, "capture_management_pack", None)
                    assert callable(capture), "the native retained owner has no capture port"
                    if kind == "retained-other-identity":
                        with pytest.raises(NativeReconHeldError, match="PRODUCER_OWNER_REQUIRED"):
                            await capture(
                                producer=producer,
                                producer_ref="test:actual-account-owner",
                                horizon=original_horizon(
                                    "test:original-management-request",
                                    FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                                ),
                                identity=Identity(),
                            )
                        assert owner._owned_jobs is not None
                        assert not owner._owned_jobs.uncollected
                        return
                    # An already-expired positive horizon must start at or after monotonic zero.
                    clock.advance_ns(1)
                    with pytest.raises(TimeoutError, match="DEADLINE_EXPIRED"):
                        await capture(
                            producer=producer,
                            producer_ref="test:actual-account-owner",
                            horizon=original_horizon("test:expired-original-request", 0),
                            identity=identity_reader,
                        )
                    assert owner._owned_jobs is not None
                    assert not owner._owned_jobs.uncollected
                    # The timeout subject uses the same 25 ms budget as the retained-job test.
                    wait_ms = 25 if kind == "retained-timeout" else FUNCTIONAL_JOURNAL_WAIT_MS
                    horizon = original_horizon(
                        "test:original-management-request", wait_ms * 1_000_000
                    )
                    deadline = horizon.deadline_mono_ns
                    task = asyncio.create_task(
                        capture(
                            producer=producer,
                            producer_ref="test:actual-account-owner",
                            horizon=horizon,
                            identity=identity_reader,
                        )
                    )
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    assert owner._owned_jobs is not None
                    assert not owner._owned_jobs._collect_lock.locked()
                    with pytest.raises(NativeReconHeldError, match="ORIGINAL_REQUEST_BUSY"):
                        await capture(
                            producer=producer,
                            producer_ref="test:actual-account-owner",
                            horizon=original_horizon(
                                "test:other-original-request", wait_ms * 1_000_000
                            ),
                            identity=identity_reader,
                        )
                    with pytest.raises(NativeReconHeldError, match="ORIGINAL_REQUEST_PENDING"):
                        owner.completed_management_capture(
                            request_ref="test:original-management-request"
                        )
                    if kind == "retained-timeout":
                        clock.advance_ns(deadline - clock.monotonic_ns())
                        release.set()
                        with pytest.raises(TimeoutError):
                            await task
                    elif kind in {"retained-success", "retained-bound-identity"}:
                        release.set()
                        receipt = await task
                        assert receipt.horizon is horizon
                        assert receipt.producer_ref == "test:actual-account-owner"
                        assert not receipt.expired
                    elif kind == "retained-error":
                        case.bundle.repository.clock_source().invalidate()
                        release.set()
                        with pytest.raises(
                            RecoveredManagementUnavailableError, match="TIME_UNKNOWN"
                        ):
                            await task
                    else:
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                    assert owner._owned_jobs is not None
                    if kind in {"retained-cancel", "retained-collect"}:
                        assert owner._owned_jobs.uncollected
                    release.set()
                    if kind == "retained-collect":
                        receipt = await owner.collect_management_capture(
                            request_ref="test:original-management-request"
                        )
                        assert not receipt.expired
                        assert not owner._owned_jobs.uncollected
                    await owner.quiesce()
                    if kind == "retained-error":
                        with pytest.raises(
                            RecoveredManagementUnavailableError, match="TIME_UNKNOWN"
                        ):
                            owner.completed_management_capture(
                                request_ref="test:original-management-request"
                            )
                        assert len(worker_threads) == 1
                        assert not captured
                        assert owner._owned_jobs.physical_reaped
                        return
                    result = owner.completed_management_capture(
                        request_ref="test:original-management-request"
                    )
                    assert result.horizon is horizon
                    assert result.expired is (kind == "retained-timeout")
                    assert result.pack == captured[0]
                    assert len(captured) == len(worker_threads) == 1
                    assert worker_threads[0] != threading.get_ident()
                    assert owner._owned_jobs.physical_reaped
                    if kind == "retained-success":
                        before_mono = clock.monotonic_ns()
                        before_utc = clock.now_utc_ns()
                        clock.step_utc_ns(horizon.deadline_utc_ns - clock.now_utc_ns())
                        assert not owner.completed_management_capture(
                            request_ref="test:original-management-request"
                        ).expired
                        assert clock.monotonic_ns() == before_mono
                        clock.step_utc_ns(before_utc - clock.now_utc_ns())
                        assert not owner.completed_management_capture(
                            request_ref="test:original-management-request"
                        ).expired
                    clock.advance_ns(deadline - clock.monotonic_ns())
                    assert owner.completed_management_capture(
                        request_ref="test:original-management-request"
                    ).expired
                finally:
                    release.set()
                    await owner.quiesce()

            asyncio.run(exercise_retained_capture())
            return
        if kind == "stale":
            clock.advance_ns((case.settings.get(RECON_ACCOUNT_MAX_AGE_MS) + 1) * 1_000_000)
        if kind in {"producer-legacy-clock-domain", "producer-other-clock-domain"}:
            legacy_pack = producer.capture(
                producer_ref="test:actual-account-owner",
                observation_domain=(
                    BOOT_B,
                    "time:[456]" if kind == "producer-other-clock-domain" else "kernel-global",
                ),
            )
            (legacy_position,) = legacy_pack.native_document().positions
            assert legacy_position.present.mark_price == UNKNOWN
            assert legacy_position.present.protection == UNKNOWN
            return
        if kind == "no-current-time":
            case.bundle.repository.clock_source().invalidate()
            with pytest.raises(
                RecoveredManagementUnavailableError, match="RECOVERED_MANAGEMENT_TIME_UNKNOWN"
            ):
                producer.capture(
                    producer_ref="test:actual-account-owner",
                    observation_domain=(BOOT_B, "kernel-global"),
                )
            return
        if kind in {"stale", "other-boot"}:
            with pytest.raises(
                RecoveredManagementUnavailableError, match="RECOVERED_MANAGEMENT_POSITION_STALE"
            ):
                producer.capture(
                    producer_ref="test:actual-account-owner",
                    observation_domain=(BOOT_B, "kernel-global"),
                )
            return

        points: list[OwnedExchangeObservation] = []
        clock_type = type(exchange_time)
        original = exchange_time.observe

        def observed(owner: _OwnedExchangeTime) -> OwnedExchangeObservation:
            assert owner is exchange_time
            value = original()
            points.append(value)
            return value

        with monkeypatch.context() as patch:
            patch.setattr(clock_type, "observe", observed)
            pack = producer.capture(
                producer_ref="test:actual-account-owner",
                observation_domain=(BOOT_B, "kernel-global"),
            )
        assert len(points) == 1
        point = points[0].point
        assert point.estimate.offset_ns is not None
        if kind == "clock-offset":
            assert point.estimate.offset_ns != 0
        document = pack.native_document()
        assert document.as_of_ns == point.host_utc_ns + point.estimate.offset_ns
        (position,) = document.positions
        assert position.instrument == BTC
        assert position.quantity == Decimal("0.01")
        if kind == "receipt-no-offset":
            assert position.present.mark_price == UNKNOWN
            assert position.present.mark_observed_ns == UNKNOWN
            assert position.present.protection == UNKNOWN
            assert position.current_stop == UNKNOWN
        else:
            assert position.present.mark_price == Decimal(60000)
        assert position.present.risk == UNKNOWN
        if kind == "terms":
            assert type(position.present.instrument_terms) is ManagementInstrumentTermsV1
            assert listing_spec is not None
            assert position.present.instrument_terms.tick_size == listing_spec.tick
        else:
            assert position.present.instrument_terms == UNKNOWN
        assert not position.present.actionable
        assert position.history.initial_stop == UNKNOWN
        assert position.history.initial_r == UNKNOWN
        if kind != "receipt-no-offset":
            assert type(position.present.protection) is ManagementProtectionV1
            assert position.present.protection.order_ref == stop_id
            assert position.present.protection.stop_price == Decimal(59000)
            if kind == "whole":
                assert position.present.protection.whole is True
                assert position.present.protection.quantity == UNKNOWN
            else:
                assert position.present.protection.quantity == Decimal("0.01")
        job = recovered_management_job(
            pack,
            provider_id=ProviderId.CODEX_CLI,
            account_id="acc_" + "0" * 26,
            model_id="gpt-5.2",
            original_request_ref="test:actual-original-review-request",
            deadline_utc_ns=clock.now_utc_ns() + 10_000_000_000,
        )
        assert job.management is not None
        assert job.management.pack == pack
        actual_request = job.request
        assert isinstance(actual_request, ManagementCallRequest)
        assert actual_request.scope.evidence_ref == document.evidence_ref
        assert job.episode_id == actual_request.scope.episode_id
        assert job.invocation is not None
        assert job.invocation.kind is InvocationKind.FINAL
        if kind in {"quantity", "clock-offset"}:
            asyncio.run(_submit_actual_pack(tmp_path, owned_status_files, clock, pack))


async def _submit_actual_pack(  # noqa: C901, PLR0913, PLR0915 -- One real captured review and delivery lifecycle.
    tmp_path: Path,
    status_files: Path,
    clock: ManualClock,
    pack: ManagementPack,
    *,
    capture: ManagementCaptureReceipt | None = None,
    capture_owner: NativeLocalStateSource | None = None,
    monkeypatch: pytest.MonkeyPatch | None = None,
    legacy: bool = False,
    scenario: str = "",
) -> None:
    """Use the existing journal, authenticated runner and P9 queue with the captured pack."""
    brain_dir = tmp_path / "brain"
    brain_dir.mkdir(mode=0o700)
    journal_dir = brain_dir / "journal"
    journal_dir.mkdir(mode=0o700)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = management_owner(journal, clock)
        async with status_data.owned_runtime(runtime, status_files, brain_dir) as owner:
            runtime.bind_invocations(
                CoreInvocationProducer(journal, clock, publisher=owner.publisher)
            )
            runtime.bind_management_result_event(asyncio.Event())
            channel = Channel(journal)
            connected = await owner.connect(channel)
            await runtime.start()
            canary = replace(connected.probe(clock), invocation=InvocationIntent.probe())
            probe_future = runtime.submit(canary)
            await asyncio.wait_for(channel.sent.get(), WAIT_S)
            runtime.receive(connected.session, connected.answer(clock, canary))
            assert await asyncio.wait_for(probe_future, WAIT_S) is not None
            deadline = (
                clock.now_utc_ns() + CALL_WINDOW_NS
                if capture is None
                else capture.horizon.deadline_utc_ns
            )
            request_ref = (
                "test:actual-original-review-request"
                if capture is None
                else capture.horizon.original_request_ref
            )
            if capture is None or legacy:
                job = recovered_management_job(
                    pack,
                    provider_id=P,
                    account_id=connected.account,
                    model_id=brain_records.MODEL,
                    original_request_ref=request_ref,
                    deadline_utc_ns=deadline,
                )
                assert job.management is not None
                if legacy:
                    assert capture is not None
                    assert job.management.operation_horizon is None
                future = submit_recovered_management(
                    runtime,
                    pack,
                    provider_id=P,
                    account_id=connected.account,
                    model_id=brain_records.MODEL,
                    original_request_ref=request_ref,
                    deadline_utc_ns=deadline,
                )
                if legacy:
                    assert capture is not None
                    submission = runtime.management_review_submission(job.request.request_id)
                    assert submission is not None
                    assert type(submission.record) is ManagementReviewRecord
                    assert not isinstance(submission.record, ManagementReviewRecordV2)
                    assert (
                        submission.record.scope.original_request_ref
                        == capture.horizon.original_request_ref
                    )
                    assert (
                        submission.record.scope.deadline_utc_ns == capture.horizon.deadline_utc_ns
                    )
                    assert submission.record.pack_document.encode("ascii") == capture.pack.document
            else:
                assert capture_owner is not None
                assert monkeypatch is not None
                job = recovered_management_job(
                    pack,
                    provider_id=P,
                    account_id=connected.account,
                    model_id=brain_records.MODEL,
                    original_request_ref=request_ref,
                    deadline_utc_ns=deadline,
                    operation_horizon=capture.horizon,
                )
                assert job.management is not None
                assert job.management.operation_horizon == capture.horizon
                original_read = runtime.management_review_submission
                original_submit = runtime.submit_management_review_job
                submissions: list[BrainJob] = []
                observed: list[JournalEntry | None] = []
                read_failed = False

                def submit_once(candidate: BrainJob) -> asyncio.Future[CallReceipt]:
                    submissions.append(candidate)
                    return original_submit(candidate)

                def read_submission(request_id: str) -> JournalEntry | None:
                    nonlocal read_failed
                    assert capture_owner._management_capture is not None
                    if (
                        scenario in {"retained-read-retry", "retained-read-cancel"}
                        and not read_failed
                    ):
                        read_failed = True
                        raise OSError("synthetic temporary journal read failure")
                    entry = original_read(request_id)
                    observed.append(entry)
                    return entry

                monkeypatch.setattr(runtime, "management_review_submission", read_submission)
                monkeypatch.setattr(runtime, "submit_management_review_job", submit_once)
                original_capture = capture_owner._management_capture
                assert original_capture is not None
                if scenario == "retained-binding-mismatch":
                    alternate = ManagementOperationHorizonV1.model_validate(
                        capture.horizon.model_dump(mode="python")
                        | {"original_request_ref": "test:another-original-request"},
                        strict=True,
                    )
                    other_job = recovered_management_job(
                        pack,
                        provider_id=P,
                        account_id=connected.account,
                        model_id=brain_records.MODEL,
                        original_request_ref=alternate.original_request_ref,
                        deadline_utc_ns=alternate.deadline_utc_ns,
                        operation_horizon=alternate,
                    )
                    with pytest.raises(NativeReconHeldError, match="CAPTURE_BINDING_REQUIRED"):
                        capture_owner.submit_captured_management(runtime=runtime, job=other_job)
                    assert capture_owner._management_capture is original_capture
                    assert not original_capture.submission_attempted
                    assert not submissions
                if scenario == "retained-unavailable":
                    await runtime.close()
                    assert not runtime.available
                    before_entries = journal.replay()
                    with pytest.raises(NativeReconHeldError, match="SUBMISSION_UNAVAILABLE"):
                        capture_owner.submit_captured_management(runtime=runtime, job=job)
                    assert capture_owner._management_capture is original_capture
                    assert not original_capture.submission_attempted
                    assert journal.replay() == before_entries
                    assert not submissions
                    return
                if scenario == "retained-uncertain":
                    assert journal._file_fd is not None
                    before = os.fstat(journal._file_fd).st_size
                    queued = set(runtime._queued)
                    sync = brain_journal._sync

                    def sync_then_fail(fd: int) -> None:
                        sync(fd)
                        raise OSError("synthetic uncertain append")

                    with monkeypatch.context() as patch:
                        patch.setattr(brain_journal, "_sync", sync_then_fail)
                        with pytest.raises(NativeReconHeldError, match="SUBMISSION_UNCERTAIN"):
                            capture_owner.submit_captured_management(runtime=runtime, job=job)
                    assert journal.broken
                    assert os.fstat(journal._file_fd).st_size > before
                    assert capture_owner._management_capture is original_capture
                    assert original_capture.submission_future is None
                    with pytest.raises(NativeReconHeldError, match="SUBMISSION_UNCERTAIN"):
                        capture_owner.submit_captured_management(runtime=runtime, job=job)
                    assert submissions == [job]
                    assert runtime._queued == queued
                    await runtime.close()
                    journal.close()
                    with BrainJournal.open(
                        journal_dir, clock, state_digest=provider_state_digest
                    ) as reopened:
                        durable = [
                            entry.record
                            for entry in reopened.replay()
                            if isinstance(entry.record, ManagementReviewRecordV2)
                            and entry.record.request_id == job.request.request_id
                        ]
                        assert len(durable) == 1
                        assert durable[0].operation_horizon == capture.horizon
                        assert durable[0].request_sha256 == request_sha256(job.request)
                        assert durable[0].pack_document.encode("ascii") == capture.pack.document
                        with pytest.raises(NativeReconHeldError, match="SUBMISSION_UNCERTAIN"):
                            capture_owner.submit_captured_management(runtime=runtime, job=job)
                        assert submissions == [job]
                    return
                if scenario in {"retained-read-retry", "retained-read-cancel"}:
                    with pytest.raises(NativeReconHeldError, match="SUBMISSION_UNCONFIRMED"):
                        capture_owner.submit_captured_management(runtime=runtime, job=job)
                    assert capture_owner._management_capture is original_capture
                    saved_future = original_capture.submission_future
                    assert saved_future is not None
                    if scenario == "retained-read-cancel":
                        saved_future.cancel()
                        with pytest.raises(NativeReconHeldError, match="SUBMISSION_CANCELLED"):
                            capture_owner.submit_captured_management(runtime=runtime, job=job)
                        assert capture_owner._management_capture is original_capture
                        assert submissions == [job]
                        return
                    future = capture_owner.submit_captured_management(runtime=runtime, job=job)
                    assert future is saved_future
                else:
                    future = capture_owner.submit_captured_management(runtime=runtime, job=job)
                assert submissions == [job]
                assert len(observed) == 1
                assert observed[0] is not None
                record = observed[0].record
                assert isinstance(record, ManagementReviewRecordV2)
                assert record.operation_horizon == capture.horizon
                assert type(job.request) is ManagementCallRequest
                assert record.scope == job.request.scope
                assert record.pack_document.encode("ascii") == capture.pack.document
                assert record.request_sha256 == request_sha256(job.request)
                assert capture_owner._management_capture is None
            frame = await asyncio.wait_for(channel.sent.get(), WAIT_S)
            invocation = frame.body
            assert type(invocation) is BrainInvocationV2
            assert invocation.request == job.request
            assert invocation.context.request_sha256 == request_sha256(job.request)
            (position,) = pack.native_document().positions
            reply = canonical_bytes(
                {
                    "schema": "review.v2",
                    "pack_ref": pack.pack_ref,
                    "positions": [
                        {
                            "trade_ref": position.trade_ref,
                            "state_ver": position.state_ver,
                            "action": "RE_STUDY",
                            "reduce_fraction": "0",
                            "stop_price": "NONE",
                            "trail_callback_pct": "NONE",
                            "reason": "THESIS_INVALIDATED",
                            "data_used": [],
                        }
                    ],
                }
            ).decode("ascii")
            received = runtime.receive(
                connected.session,
                connected.answer(
                    clock,
                    job,
                    output_json=reply,
                    output_sha256=hashlib.sha256(reply.encode("utf-8")).hexdigest(),
                ),
            )
            assert received is await asyncio.wait_for(future, WAIT_S)
            (delivery,) = ManagementReviewResults(journal).pending()
            assert delivery.scope.evidence_ref == pack.native_document().evidence_ref
