"""Explicit native ARM DATA/DI diagnostic, never public credential-closure acceptance.

Inherit R12 bootstrap unchanged. Forward original quote/depth/StageA objects,
collect once, bind through native engine helpers and run genuine L0 on that view.
The original cold test, wait10/equity10000, limits and assert0 remain untouched.
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict

from tests.unit.ctl.risk_support import ScenarioRiskWiring, run_risk_check, scenario_intent
from trader.adapters.binance.budget import WeightBudget
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.risk import CheckRequest, offline_ceiling_copy
from trader.admin.ctl.risk_wiring import CheckResult, HubRiskInputs, R12CheckWiring, _corrected_public_now
from trader.admin.ctl.virtual_account import VirtualAccountRuntime, build_risk_engine
from trader.config.settings import Settings
from trader.marketdata.session import MarketHub
from trader.risk import engine as native
from trader.risk.inputs import MarketQuote, NativeStageA, OwnedInstruments, RepositoryClock, offline_guard_selection, SyntheticBrackets
from trader.risk.paper_leverage import PaperLeverageBound
from trader_domain.clock import Clock
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import _GateRun
from trader_domain.risk_inputs import DepthSample
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet
from trader_domain.risk_records import content_hash
from trader_domain.risk_state import RiskState
from trader_domain.venues import InstrumentKey
from trader_domain.virtual_account import paper_account_of

pytestmark = pytest.mark.probes


class Reading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["quote", "depth", "StageA"]
    elapsed_ns: int


class Age(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["spec", "mark", "top", "depth", "volume"]
    present: bool
    as_of_utc_ns: int | None
    age_ns: int | None
    max_age_ns: int | None
    native_fresh: bool


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["risk.arm.cold.diagnostic.v1"] = "risk.arm.cold.diagnostic.v1"
    diagnostic_only: Literal[True] = True
    nondefault_DI_pipeline: Literal[True] = True
    machine: str
    command_exit: int
    original_expected_exit: Literal[0] = 0
    original_assertion_holds: bool
    wait_s: Literal[10] = 10
    equity: Literal["10000"] = "10000"
    packet_now_utc_ns: int | None
    stage_now_utc_ns: int | None
    spec_present: bool
    market_present: bool
    samples: tuple[Age, ...]
    reads: tuple[Reading, ...]
    bootstrap_elapsed_ns: int | None
    collect_elapsed_ns: int | None
    pre_StageA_elapsed_ns: int | None
    instrument_codes: tuple[RiskCode, ...]
    liquidity_codes: tuple[RiskCode, ...]
    verdict_codes: tuple[RiskCode, ...]
    verdict_decision: str | None
    hub_closed: bool
    no_financial_effects: bool
    preview_failed: bool


class ReadPorts:
    def __init__(self, inner: HubRiskInputs, readings: list[Reading]) -> None:
        self.inner, self.readings = inner, readings

    def quote(self, key: InstrumentKey) -> MarketQuote | None:
        start = self.inner.clock.monotonic_ns()
        try:
            return self.inner.quote(key)
        finally:
            self.readings.append(Reading(kind="quote", elapsed_ns=self.inner.clock.monotonic_ns()-start))

    async def depth(self, key: InstrumentKey) -> DepthSample | None:
        start = self.inner.clock.monotonic_ns()
        try:
            return await self.inner.depth(key)
        finally:
            self.readings.append(Reading(kind="depth", elapsed_ns=self.inner.clock.monotonic_ns()-start))


class Diagnostic(R12CheckWiring):
    def __init__(self) -> None:
        self.original = ScenarioRiskWiring()
        self.readings: list[Reading] = []
        self.bootstrap_start: int | None = None
        self.bootstrap_elapsed: int | None = None
        self.collect_start: int | None = None
        self.collect_elapsed: int | None = None
        self.pre_stage: int | None = None
        self.packet: native.PreviewPacket | None = None
        self.ages: list[Age] = []
        self.instrument_codes: tuple[RiskCode, ...] = ()
        self.liquidity_codes: tuple[RiskCode, ...] = ()
        self.result: CheckResult | None = None
        self.no_effects = False
        self.preview_failed = True
        super().__init__(self.original.resources, self.inputs)

    def inputs(self, runtime: VirtualAccountRuntime, hub: MarketHub, clock: Clock) -> HubRiskInputs:
        value = self.original.inputs(runtime, hub, clock)
        self.bootstrap_start = clock.monotonic_ns()
        return value

    async def _preview(self, request: CheckRequest, settings: Settings,
                       runtime: VirtualAccountRuntime, pool: WeightBudget,
                       source: BinanceMarketSource, inputs: HubRiskInputs) -> CheckResult:
        assert request.wait_s == 10 and request.equity == Decimal(10000)
        assert self.bootstrap_start is not None
        self.bootstrap_elapsed = inputs.clock.monotonic_ns() - self.bootstrap_start
        repository = runtime.clock_bundle.repository
        owned = OwnedInstruments(repository.market_source())
        guard = runtime.guard
        if guard is None:
            raise ValueError("native virtual guard unavailable")
        leverage = PaperLeverageBound(request.intent.book, guard=guard,
                                     brackets=SyntheticBrackets(owned), clock=RepositoryClock(repository))
        ports = ReadPorts(inputs, self.readings)

        def stage(intent: TradeIntent) -> NativeStageA:
            start = inputs.clock.monotonic_ns()
            assert self.collect_start is not None
            self.pre_stage = start - self.collect_start
            try:
                return source.collect_stage_a(intent)
            finally:
                self.readings.append(Reading(kind="StageA", elapsed_ns=inputs.clock.monotonic_ns()-start))

        engine = build_risk_engine(settings, runtime, operating=inputs, quotes=ports,
                                  funding=inputs, status=inputs, candles=inputs, depth=ports,
                                  sessions=inputs, stage_a=stage, leverage=leverage)
        limits = RiskLimitSet.from_values(settings.values, status=(LimitSetStatus.USER_SET
                    if request.limits_document else LimitSetStatus.REGISTRY_DEFAULT))
        ceiling = offline_ceiling_copy(limits)
        snapshot = repository.read(request.intent.book)
        assert snapshot is not None
        account = paper_account_of(runtime.genesis.genesis, runtime.account.static_positions(),
                                   snapshot.ledger, await _corrected_public_now(runtime, inputs))
        selection = offline_guard_selection(account, ceilings=ceiling.ceilings,
                                           steps=ceiling.steps, leverage=leverage)
        before = repository.read(request.intent.book)
        original = native._model(TradeIntent, request.intent)
        root, expected = native._stamp(repository, original.book)
        self.collect_start = inputs.clock.monotonic_ns()
        try:
            packet = await native._collect_preview_packet(engine._source,
                native._model(TradeIntent, original), native._copied_stamp(expected), selection)
        finally:
            self.collect_elapsed = inputs.clock.monotonic_ns() - self.collect_start
        self.packet = packet
        native._bind(packet, content_hash(original), expected, original.book)
        assert repository._capture_root() is root
        view = native._increase_view(repository, original, packet, expected)
        assert view.state is not None and view.policy is not None and view.limits is not None
        state = native._model(RiskState, view.state)
        policy = replace(view.policy, dry_run=True, reservation_id=None)
        gates = _GateRun(original, view.inputs, view.limits, state, policy, view.aggregate)
        assert gates.inputs is view.inputs and view.inputs.now_utc_ns == packet.inputs.now_utc_ns
        market = gates.market
        liquidity = None if market is None else market.liquidity
        for kind, value, maximum in (
            ("spec", gates.spec, gates.settings.instrument_max_age_ns),
            ("mark", None if market is None else market.mark, policy.book_terms.max_price_age_ns),
            ("top", None if liquidity is None else liquidity.top, policy.book_terms.max_price_age_ns),
            ("depth", None if liquidity is None else liquidity.depth, gates.settings.depth_snapshot_max_age_ns),
            ("volume", None if liquidity is None else liquidity.volume, policy.book_terms.max_price_age_ns),
        ):
            at = None if value is None else value.as_of_utc_ns
            self.ages.append(Age(kind=kind, present=value is not None, as_of_utc_ns=at,
                                 age_ns=None if at is None else view.inputs.now_utc_ns-at,
                                 max_age_ns=maximum, native_fresh=gates.fresh(at, maximum)))
        gates.instrument()
        self.instrument_codes = tuple(sorted(gates.codes))
        gates.liquidity()
        self.liquidity_codes = tuple(sorted(gates.codes))
        answer = native._public(native.evaluate(original, view.inputs, view.limits, state,
                                native._derived(packet, view.inputs), policy, prior=None,
                                aggregate=view.aggregate))
        assert repository._capture_root() is root
        if (repository.read(request.intent.book) != before or answer.approval is not None
                or answer.protection_approval is not None or not answer.verdict.dry_run
                or answer.verdict.reservation_id is not None):
            raise RuntimeError("diagnostic financial effects refused")
        self.no_effects = True
        self.preview_failed = False
        self.result = CheckResult(verdict=answer.verdict,
                                  used_request_weight=pool.lifetime_charged_weight,
                                  public_data_gaps=(*inputs.public_data_gaps, *inputs.public_read_gaps))
        return self.result

    def report(self, code: int) -> Report:
        key = scenario_intent().instrument_key
        packet = self.packet
        market = None if packet is None else packet.inputs.market(key)
        return Report(machine=platform.machine(), command_exit=code,
                      original_assertion_holds=code == 0,
                      packet_now_utc_ns=None if packet is None else packet.inputs.now_utc_ns,
                      stage_now_utc_ns=None if packet is None or packet.stage_a is None else packet.stage_a.now_utc_ns,
                      spec_present=packet is not None and packet.inputs.instrument(key) is not None,
                      market_present=market is not None, samples=tuple(self.ages), reads=tuple(self.readings),
                      bootstrap_elapsed_ns=self.bootstrap_elapsed, collect_elapsed_ns=self.collect_elapsed,
                      pre_StageA_elapsed_ns=self.pre_stage, instrument_codes=self.instrument_codes,
                      liquidity_codes=self.liquidity_codes,
                      verdict_codes=() if self.result is None else self.result.verdict.reason_codes,
                      verdict_decision=None if self.result is None else self.result.verdict.decision.value,
                      hub_closed=self.original.hub is not None and self.original.hub.live_tasks == 0 and not self.original.hub.running,
                      no_financial_effects=self.no_effects, preview_failed=self.preview_failed)


def _run() -> None:
    assert sys.gettrace() is None and sys.getprofile() is None
    wiring = Diagnostic()
    with TemporaryDirectory() as directory:
        path = Path(directory) / "intent.json"
        path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
        code, _out, _err = run_risk_check(wiring, ["check", "--intent", str(path),
                                                "--wait-s", "10", "--equity", "10000"])
    print(wiring.report(code).model_dump_json())


def test_native_arm_public_risk_cold_diagnostic() -> None:
    result = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__)), "--diagnostic"],
                            capture_output=True, timeout=60, check=False)
    assert result.returncode == 0
    assert len(result.stdout) <= 32768 and len(result.stderr) <= 8192
    report = Report.model_validate_json(result.stdout)
    assert report.machine == "aarch64"
    assert report.hub_closed and report.no_financial_effects and not report.preview_failed
    assert report.packet_now_utc_ns is not None and len(report.samples) == 5
    assert {row.kind for row in report.reads} == {"quote", "depth", "StageA"}
    assert all(row.elapsed_ns >= 0 for row in report.reads)
    assert all(row.age_ns == report.packet_now_utc_ns-row.as_of_utc_ns for row in report.samples if row.as_of_utc_ns is not None)
    assert report.original_expected_exit == 0 and report.original_assertion_holds == (report.command_exit == 0)
    # This check validates diagnostics even on native rejection; it never repairs/asserts oldGREEN.
    print(report.model_dump_json())


if __name__ == "__main__":
    assert sys.argv[1:] == ["--diagnostic"]
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    _run()
