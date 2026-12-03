"""An original absolute settings parent survives all real SimRig read/write stages."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution import test_settings_writes as cases
from trader.execution.settings_writes import SettingsVerdict, SettingsWriter
from trader.execution.system import SystemStatus
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from trader_domain.clock import ManualClock
    from trader_domain.venue_models import VenueAlgo, VenueConfig, VenueResult
    from trader_domain.venue_ports import VenueReads
    from trader_domain.venues import InstrumentKey


class ParentReads(cases.Reads):
    """Delegate the original venue reads; advance only the test's injected clock."""

    def __init__(self, rig: cases.Rig, parent: int, expire_after: str | None) -> None:
        super().__init__(rig.sim.venue)
        self.clock: ManualClock = rig.sim.clock
        self.parent = parent
        self.expire_after = expire_after
        self.deadlines: list[tuple[str, int]] = []

    def _after(self, name: str, deadline: int) -> None:
        self.deadlines.append((name, deadline))
        if name == self.expire_after:
            self.clock.advance_ns(self.parent - self.clock.monotonic_ns() + 1)

    async def position_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        result = await super().position_mode(deadline_ns=deadline_ns)
        self._after("position_mode", deadline_ns)
        return result

    async def asset_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        result = await self.venue.asset_mode(deadline_ns=deadline_ns)
        self._after("asset_mode", deadline_ns)
        return result

    async def symbol_config(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        result = await super().symbol_config(key, deadline_ns=deadline_ns)
        self._after("symbol_config", deadline_ns)
        return result

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        result = await self.venue.working_algos(key, deadline_ns=deadline_ns)
        self._after("working_algos", deadline_ns)
        return result


def parent_writer(rig: cases.Rig, reads: ParentReads, parent: int) -> SettingsWriter:
    return SettingsWriter(
        clock=rig.sim.clock,
        writer=rig.writer._writer,
        reads=cast("VenueReads", reads),
        check=rig.check,
        audit=rig.audit,
        handoff_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        deadline_ns=parent,
    )


def test_expired_original_parent_cannot_write_even_with_a_larger_local_wait() -> None:
    rig = cases.flat_rig()
    parent = rig.sim.clock.monotonic_ns()
    reads = ParentReads(rig, parent, None)
    outcome = asyncio.run(parent_writer(rig, reads, parent).prepare(cases.target(5)))
    assert outcome.verdict is SettingsVerdict("NOT_SENT")
    assert outcome.code is RiskCode("RISK.STATE_NOT_RESTORED")
    assert reads.deadlines == [("position_mode", parent), ("asset_mode", parent)]
    assert rig.calls("set_leverage") == []
    assert rig.audit.rows == []
    assert rig.sim.sink.load_keys() == ()


@pytest.mark.parametrize(
    "expire_after",
    ["position_mode", "working_algos"],
    ids=["after-position-mode", "after-working-algos"],
)
def test_original_parent_is_not_renewed_between_reads_or_before_real_handoff(
    expire_after: str,
) -> None:
    rig = cases.flat_rig()
    parent = rig.sim.clock.monotonic_ns() + 20_000_000
    reads = ParentReads(rig, parent, expire_after)
    outcome = asyncio.run(parent_writer(rig, reads, parent).prepare(cases.target(5)))
    assert outcome.verdict is SettingsVerdict("NOT_SENT")
    assert outcome.code is RiskCode("RISK.STATE_NOT_RESTORED")
    assert rig.sim.clock.monotonic_ns() == parent + 1
    assert reads.deadlines
    assert all(deadline == parent for _name, deadline in reads.deadlines)
    assert rig.calls("set_leverage") == []
    assert rig.calls("set_margin_type") == []
    if expire_after == "position_mode":
        assert reads.deadlines == [("position_mode", parent), ("asset_mode", parent)]
        assert rig.audit.rows == []
        assert rig.sim.sink.load_keys() == ()
    else:
        # The actual ExecEngine got the attempt after the original parent expired.
        # Its real journal may settle NOT_SENT, but the venue receives no write.
        assert reads.deadlines[-2:] == [("working_algos", parent), ("symbol_config", parent)]
        assert [row.status for row in rig.audit.rows] == [SystemStatus("NOT_SENT")]
        keys = rig.sim.sink.load_keys()
        assert len(keys) == 1
        assert keys[0].purpose is DispatchPurpose("SETTING_LEVERAGE")
        assert rig.sim.sink.dispatch_state(keys[0]) == "NOT_SENT"
