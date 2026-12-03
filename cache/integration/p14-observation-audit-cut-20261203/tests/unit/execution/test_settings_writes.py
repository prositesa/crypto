"""P5 E12 settings writes over SimExchange and the real ExecEngine system path.

H5-05 first; flat with both order stores empty; ISOLATED only; leverage at most
min(target, family cap, bracket); every write audited; the symbolConfig read-back decides:
a mismatch makes the entry NOT_SENT, and -4046/-4059 count as success only after it agrees.
The position and asset modes are never written.
"""

import asyncio
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.e11_support import MemoryJournal, SimRig, sim_clock, sim_entry, sim_venue
from tests.unit.execution.e12_support import SystemSink, VenueFacade, filled_rig, system_engine
from tests.unit.risk.input_support import make_spec
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.exchange import SimExchange
from trader.execution.settings_writes import (
    NO_CHANGE_CODES,
    SettingAuditEntry,
    SettingsError,
    SettingsOutcome,
    SettingsVerdict,
    SettingsWriter,
    SettingTarget,
)
from trader.execution.system import SystemStatus
from trader_domain.exchange_models import MarginType
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_plan import DispatchPlan, plan_dispatch
from trader_domain.risk_codes import RiskCode
from trader_domain.venue_models import VenueConfig, VenueResult
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from trader_domain.venue_ports import VenueReads

D = Decimal


@dataclass
class Check:
    """The H5-05 port spy (the service composes check_setting_change)."""

    codes: tuple[RiskCode, ...] = ()
    calls: list[tuple[InstrumentKey, int, MarginType]] = field(default_factory=list)

    def check(
        self, key: InstrumentKey, *, leverage: int, margin_type: MarginType
    ) -> tuple[RiskCode, ...]:
        self.calls.append((key, leverage, margin_type))
        return self.codes


@dataclass
class Audit:
    rows: list[SettingAuditEntry] = field(default_factory=list)

    def record(self, entry: SettingAuditEntry) -> None:
        self.rows.append(entry)


class Reads:
    """The venue's reads, with scripted symbolConfig/position-mode answers first."""

    def __init__(self, venue: SimExchange) -> None:
        self.venue = venue
        self.configs: list[VenueConfig] = []
        self.dual: bool | None = None

    def __getattr__(self, name: str) -> object:
        return getattr(self.venue, name)

    async def symbol_config(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        result = await self.venue.symbol_config(key, deadline_ns=deadline_ns)
        if self.configs:
            return VenueResult(result.outcome, self.configs.pop(0))
        return result

    async def position_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        result = await self.venue.position_mode(deadline_ns=deadline_ns)
        if self.dual is not None and result.snapshot is not None:
            changed = result.snapshot.model_copy(update={"dual_side_position": self.dual})
            return VenueResult(result.outcome, changed)
        return result


@dataclass
class Rig:
    sim: SimRig
    facade: VenueFacade
    reads: Reads
    check: Check
    audit: Audit
    writer: SettingsWriter

    def calls(self, operation: str) -> list[object]:
        return [call for call in self.sim.venue.log if call.operation == operation]

    def leverage(self) -> int | None:
        key = target().key
        result = asyncio.run(
            self.sim.venue.symbol_config(key, deadline_ns=self.sim.clock.monotonic_ns() + 10**9)
        )
        assert result.snapshot is not None
        return result.snapshot.leverage


def target(leverage: int = 5, family_cap: int = 20, bracket_cap: int = 20) -> SettingTarget:
    intent, approved, _ = sim_entry(7)
    planned = plan_dispatch(approved, make_spec(), plan_cases.facts(approved))
    assert isinstance(planned, DispatchPlan)
    envelope = planned.request.envelope
    assert envelope is not None
    return SettingTarget(
        scope=planned.request.scope,
        key=planned.request.key,
        family=approved.family,
        leverage=leverage,
        family_cap=family_cap,
        bracket_cap=bracket_cap,
        intent_id=intent.intent_id,
        envelope=envelope,
    )


def flat_rig(codes: tuple[RiskCode, ...] = (), *, sim: SimRig | None = None) -> Rig:
    if sim is None:
        clock = sim_clock()
        sim = SimRig(clock, sim_venue(clock), MemoryJournal(), WRITE_TABLE)
    assert isinstance(sim.sink, MemoryJournal)
    facade = VenueFacade(sim.venue)
    engine = system_engine(sim, SystemSink(sim.sink), facade)
    reads = Reads(sim.venue)
    check, audit = Check(codes), Audit()
    writer = SettingsWriter(
        clock=sim.clock,
        writer=engine,
        reads=cast("VenueReads", reads),
        check=check,
        audit=audit,
        handoff_ms=1000,
    )
    return Rig(sim, facade, reads, check, audit, writer)


def prepare(rig: Rig, settings: SettingTarget) -> SettingsOutcome:
    return asyncio.run(rig.writer.prepare(settings))


def test_flat_leverage_write_is_read_back_and_audited() -> None:
    rig = flat_rig()
    assert rig.leverage() == 10
    outcome = prepare(rig, target(5))
    assert outcome.verdict is SettingsVerdict.READY
    assert outcome.leverage == 5
    assert outcome.writes == (WriteOperation.LEVERAGE,)
    assert rig.leverage() == 5
    assert len(rig.calls("set_leverage")) == 1
    assert rig.calls("set_margin_type") == []
    assert [row.operation for row in rig.audit.rows] == [WriteOperation.LEVERAGE]
    assert rig.audit.rows[0].status is SystemStatus.RECORDED
    assert rig.check.calls == [(target().key, 5, MarginType.ISOLATED)]


def test_already_set_needs_no_write() -> None:
    rig = flat_rig()
    outcome = prepare(rig, target(10))
    assert (outcome.verdict, outcome.writes) == (SettingsVerdict.READY, ())
    assert rig.calls("set_leverage") == []
    assert rig.audit.rows == []


def test_check_setting_change_decides_first_and_nothing_is_read_or_written() -> None:
    rig = flat_rig((RiskCode.LIMIT_LEVERAGE,))
    outcome = prepare(rig, target(5))
    assert (outcome.verdict, outcome.code) == (SettingsVerdict.NOT_SENT, RiskCode.LIMIT_LEVERAGE)
    assert rig.sim.venue.log == []
    assert rig.audit.rows == []


def test_leverage_is_capped_by_family_and_bracket() -> None:
    rig = flat_rig()
    outcome = prepare(rig, target(9, family_cap=6, bracket_cap=8))
    assert outcome.leverage == 6
    assert rig.leverage() == 6
    assert rig.check.calls[0][1] == 6


def test_open_position_is_never_relevered_and_the_entry_is_not_sent() -> None:
    """G15/D6: never lower (or raise) the leverage of an open position."""
    filled = filled_rig()
    rig = flat_rig(sim=filled.sim)
    before = rig.leverage()
    outcome = prepare(rig, target(5))
    assert (outcome.verdict, outcome.code) == (
        SettingsVerdict.NOT_SENT,
        RiskCode.POSITION_CONFLICT,
    )
    assert rig.leverage() == before
    assert rig.calls("set_leverage") == []
    assert rig.audit.rows == []


def test_read_back_mismatch_makes_the_entry_not_sent() -> None:
    rig = flat_rig()
    rig.facade.noop.add("set_leverage")  # accepted, but nothing changed at the venue
    outcome = prepare(rig, target(5))
    assert outcome.verdict is SettingsVerdict.NOT_SENT
    assert outcome.code is RiskCode.LIMIT_LEVERAGE
    assert outcome.leverage == 10
    assert len(rig.audit.rows) == 1


def test_no_change_margin_answer_counts_only_after_the_read_back() -> None:
    """-4046: success only when symbolConfig then shows ISOLATED."""
    rig = flat_rig()
    current = asyncio.run(
        rig.sim.venue.symbol_config(target().key, deadline_ns=rig.sim.clock.monotonic_ns() + 1)
    ).snapshot
    assert current is not None
    rig.reads.configs = [current.model_copy(update={"margin_type": MarginType.CROSSED})]
    rig.facade.answers["set_margin_type"] = (400, -4046)
    outcome = prepare(rig, target(10))
    assert outcome.verdict is SettingsVerdict.READY
    assert outcome.writes == (WriteOperation.MARGIN_TYPE,)
    assert rig.audit.rows[0].exchange_code == -4046
    assert -4046 in NO_CHANGE_CODES
    assert -4059 in NO_CHANGE_CODES


def test_no_change_answer_with_a_disagreeing_read_back_is_not_sent() -> None:
    rig = flat_rig()
    current = asyncio.run(
        rig.sim.venue.symbol_config(target().key, deadline_ns=rig.sim.clock.monotonic_ns() + 1)
    ).snapshot
    assert current is not None
    crossed = current.model_copy(update={"margin_type": MarginType.CROSSED})
    rig.reads.configs = [crossed, crossed]
    rig.facade.answers["set_margin_type"] = (400, -4046)
    outcome = prepare(rig, target(10))
    assert (outcome.verdict, outcome.code) == (
        SettingsVerdict.NOT_SENT,
        RiskCode.ACCOUNT_MODE_UNSUPPORTED,
    )


def test_hedge_mode_is_never_written_and_refuses_the_entry() -> None:
    rig = flat_rig()
    rig.reads.dual = True
    outcome = prepare(rig, target(5))
    assert (outcome.verdict, outcome.code) == (
        SettingsVerdict.NOT_SENT,
        RiskCode.ACCOUNT_MODE_UNSUPPORTED,
    )
    assert [call for call in rig.sim.venue.log if call.operation.startswith("set_")] == []


def test_a_repeated_preparation_never_resends_the_same_setting() -> None:
    rig = flat_rig()
    rig.facade.noop.add("set_leverage")
    prepare(rig, target(5))
    rig.facade.noop.clear()
    outcome = prepare(rig, target(5))
    # The SETTING_LEVERAGE row of this entry exists: the engine answers DUPLICATE, nothing
    # is sent again, and the read-back still decides.
    assert outcome.verdict is SettingsVerdict.NOT_SENT
    assert len([c for c in rig.sim.venue.log if c.operation == "set_leverage"]) == 0
    assert [row.status for row in rig.audit.rows] == [
        SystemStatus.RECORDED,
        SystemStatus.DUPLICATE,
    ]
    rows = [
        key for key in rig.sim.sink.load_keys() if key.purpose is DispatchPurpose.SETTING_LEVERAGE
    ]
    assert len(rows) == 1


@pytest.mark.parametrize("bad", [0, -1, True])
def test_targets_refuse_non_positive_leverage(bad: int) -> None:
    with pytest.raises(SettingsError):
        target(bad)
