"""P5 H4 fail closed on any failed read: every read Recon judges with, failed every way.

Owner document: .cache/p5-design/PLAN.md task H4 ("Required: ... fail closed on any failed
read"), 7.3 ("UNKNOWN (a read failed: never 'missing', never 'flat')"), 7.2 L-B and M66.
Written by a non-author of Recon.

Each read of a FULL run, on both listing segments, answers with each non-ban outcome class
that carries no data (a 503, an unknown 5XX, a connect failure, a 429, a -1021). The pass must
judge UNKNOWN, never flat, never missing: it is not consistent, risk-increasing entries are
refused, nothing is closed, written or classified, the history cursor of a failed history read
does not move, and after the read heals the stable count starts again from zero (two agreeing
reads before entries). A QUICK, a by-id lookup, the permission read and a whole-venue outage
are attacked the same way.

The FULL run's allOrders, allAlgoOrders, forceOrders and income reads do NOT fail closed
today: they are not attacked here (a passing test would pin the defect); see the H4 report,
defects H4-D1 and H4-D2, and their reproducers under .cache/hardening/h4/defects/.
"""

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING, Final

import pytest

from tests.hardening.h4.drift import (
    FAILURES,
    NOT_FOUND,
    DriftRig,
    Make,
    flattening_actions,
    h4_rig,
    not_match,
    outside_entry,
    reducing_writes,
)
from tests.unit.execution.e12_support import KEYS
from trader.recon.recon import LinkState
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.recon_model import ClientBinding, ReconKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import ReconciliationStatus

if TYPE_CHECKING:
    from trader.recon.recon import ReconPass

D = Decimal
NS: Final = 1_000_000_000

FAIL_CLOSED_READS: Final = (
    "working_orders",
    "working_algos",
    "positions",
    "fills_since",
    "balances",
    "symbol_config",
    "position_mode",
    "asset_mode",
    "trading_status",
)
"""Every FULL-run read that feeds a judged store (H4-D1 lists the four that do not)."""
COIN_READS: Final = (
    "positions",
    "fills_since",
    "balances",
    "symbol_config",
    "position_mode",
    "asset_mode",
    "trading_status",
)
"""The reads a periodic FULL run makes on the segment we hold nothing on (positionRisk lists
its symbol flat, so its history and its symbolConfig are read too)."""


def assert_failed_closed(h4: DriftRig, result: "ReconPass", writes_before: int) -> None:
    """A pass that judged a failed read: UNKNOWN, never flat; nothing let through or done."""
    assert not result.consistent
    assert ReconKind.UNKNOWN in {v.kind for v in result.verdicts.verdicts}, not_match(result)
    assert not h4.recon.entries_allowed()
    assert h4.recon.entry_code(h4.key) is not None
    facts = h4.recon.venue_facts(as_of_utc_ns=1, clock_usable=True, live_lock_passed=False)
    assert facts.reconciliation is not ReconciliationStatus.CLEAN
    assert result.closures == ()
    assert "BELIEF_CORRECTED" not in result.changes
    assert flattening_actions(result) == []
    assert h4.log()[writes_before:] == []
    assert h4.position() == D("0.030")


def failed_full(
    read: str, failure: str, segment: ContractVenue = ContractVenue.USD_M, make: Make = h4_rig
) -> None:
    """One read of a FULL run fails; the pass fails closed; healing needs two stable reads."""
    h4 = make()
    h4.settle()
    assert h4.recon.entries_allowed()
    cursors = dict(h4.recon._cursor_ms)
    writes = len(h4.log())
    port = h4.reads[segment]
    calls = len(port.calls)
    port.fail[read] = FAILURES[failure]
    h4.advance_s(6)
    result = h4.must_full()
    assert any(name == read for name, _ in port.calls[calls:])  # the failed read was made
    assert_failed_closed(h4, result, writes)
    if read == "fills_since":
        held = h4.key if segment is ContractVenue.USD_M else None
        assert held is None or h4.recon._cursor_ms[held] == cursors[held]
    h4.reads[segment].fail.clear()
    h4.advance_s(6)
    healed = h4.must_full()
    assert healed.consistent, not_match(healed)
    assert not h4.recon.entries_allowed()  # the stable count started again (M5-46)
    h4.advance_s(6)
    assert h4.must_full().consistent
    assert h4.recon.entries_allowed()
    assert h4.log()[writes:] == []


@pytest.mark.parametrize("failure", sorted(FAILURES))
@pytest.mark.parametrize("read", FAIL_CLOSED_READS)
def test_a_failed_read_of_the_held_segment_fails_closed(read: str, failure: str) -> None:
    failed_full(read, failure)


@pytest.mark.parametrize("read", COIN_READS)
def test_a_failed_read_of_the_other_segment_fails_closed(read: str) -> None:
    failed_full(read, "RETRYABLE_503", ContractVenue.COIN_M)


def test_unreadable_key_permissions_fail_closed() -> None:
    """D13: permissions that cannot be read are UNKNOWN, never the baseline."""
    h4 = h4_rig()
    h4.settle()
    writes = len(h4.log())
    h4.perms.value = None
    h4.advance_s(6)
    result = h4.must_full()
    assert ("D13", "UNKNOWN", "D13", None) in not_match(result)
    assert_failed_closed(h4, result, writes)


def failed_quick(make: Make = h4_rig) -> None:
    """A QUICK whose per-instrument positions read fails: UNKNOWN, never flat, never closed."""
    h4 = make()
    h4.settle()
    writes = len(h4.log())
    h4.usd.fail["positions"] = FAILURES["RETRYABLE_503"]
    h4.advance_s(1)
    result = h4.quick({h4.key}, "L-A")
    assert result is not None
    assert ("D2", "UNKNOWN", "RC-O07", h4.key.symbol) in not_match(result)
    assert h4.key in result.verdicts.blocked_keys
    assert h4.recon.entry_code(h4.key) is RiskCode.SYMBOL_FROZEN
    assert result.closures == ()
    assert not result.exchange_fault
    assert h4.log()[writes:] == []


def test_a_failed_read_in_a_quick_is_unknown_never_flat() -> None:
    failed_quick()


def _own_resting(h4: DriftRig) -> str:
    """Our resting LIMIT entry with its journal row, ACKED in the OMS."""
    request = outside_entry(h4.venue, serial=9, price="80000.00", quantity="0.010")
    rows = asyncio.run(h4.venue.working_orders(h4.key, deadline_ns=h4.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    (native,) = (row for row in rows.snapshot if row.client_id == request.client_id)
    h4.local.base.extra_clients.add(ClientBinding(h4.scope, h4.key, request.client_id))
    h4.local.base.extra_orders.append(
        OrderRecord(
            scope=h4.scope,
            key=h4.key,
            family=native.family,
            client_id=request.client_id,
            quantity=request.quantity,
            settle_window_ns=KEYS.settle_window_ms * NS_PER_MS,
            fills_cursor=None,
            pre_dispatch_position=None,
            state=OrderState.ACKED,
            order_id=native.order_id,
        )
    )
    return request.client_id


@pytest.mark.parametrize("failure", sorted(FAILURES))
def test_an_own_order_missing_from_the_stores_with_a_failed_lookup_stays_unknown(
    failure: str,
) -> None:
    """S6: an order of ours absent from openOrders and allOrders is resolved by its own id; a
    failed lookup is UNKNOWN (frozen), never ABSENT, never cancelled or sent again."""
    h4 = h4_rig()
    cid = _own_resting(h4)
    h4.settle()
    writes = len(h4.log())
    h4.usd.hidden.add(cid)
    h4.usd.fail["order_by_client_id"] = FAILURES[failure]
    for _ in range(3):
        h4.advance_s(6)
        result = h4.must_full()
        assert ("order_by_client_id", cid) in h4.usd.calls
        mine = {
            (v.rule.value, v.kind, v.table_row)
            for v in result.verdicts.verdicts
            if v.client_id == cid
        }
        assert mine == {("D1", ReconKind.UNKNOWN, "RC-D09")}, mine
        assert h4.key in result.verdicts.blocked_keys
        assert not result.verdicts.order_updates
        assert result.quarantine_effects == ()
    assert h4.recon.entry_code(h4.key) is RiskCode.SYMBOL_FROZEN
    assert h4.log()[writes:] == []
    assert h4.local.base.extra_orders[0].state is OrderState.ACKED


def test_a_not_found_lookup_alone_is_evidence_never_a_resend() -> None:
    """ABSENT is evidence, not proof (7.4, O17): our order unseen by every read and answered
    -2013 by id is never sent again and never cancelled by Recon."""
    h4 = h4_rig()
    cid = _own_resting(h4)
    h4.settle()
    writes = len(h4.log())
    h4.usd.hidden.add(cid)
    h4.usd.fail["order_by_client_id"] = NOT_FOUND
    for _ in range(3):
        h4.advance_s(6)
        h4.must_full()
    assert reducing_writes(h4.log()[writes:]) == []
    assert [row for row in h4.log()[writes:] if row[1] == cid] == []


def test_every_read_failing_is_an_outage_never_a_flat_account() -> None:
    """M66: nothing answers: NETWORK_DOWN, no pass is judged, nothing is written."""
    h4 = h4_rig()
    h4.settle()
    writes = len(h4.log())
    last = h4.recon.last
    for port in h4.reads.values():
        for read in (
            "working_orders",
            "working_algos",
            "positions",
            "fills_since",
            "orders_since",
            "algos_since",
            "liquidations_since",
            "balances",
            "symbol_config",
            "income_window",
            "position_mode",
            "asset_mode",
            "trading_status",
            "order_by_client_id",
            "algo_by_client_id",
        ):
            port.fail[read] = FAILURES["CONNECT_NOT_SENT"]
    h4.advance_s(6)
    assert h4.full() is None
    assert h4.recon.network_down
    assert h4.recon.state() is LinkState.NETWORK_DOWN
    assert h4.recon.entry_code(h4.key) is RiskCode.NETWORK_DOWN
    assert h4.recon.last is last
    assert h4.log()[writes:] == []


def outage_over_a_stop(make: Make = h4_rig) -> None:
    """A userTrades outage longer than recon.max_resolve_s while our stop fills: no closure is
    classified and nothing is judged flat-and-explained while the fills are unknown; the
    history window does not move past the failed reads, so once they heal the stop's fill is
    found: STOP_LOSS_HIT, the drift explained (adopted), consistent within 3 passes."""
    h4 = make()
    h4.settle()
    cursor = h4.recon._cursor_ms[h4.key]
    writes = len(h4.log())
    h4.usd.fail["fills_since"] = FAILURES["RETRYABLE_503"]
    h4.advance_s(5)
    h4.rig.mark("81000.00")
    for _ in range(4):
        h4.advance_s(60)
        during = h4.must_full()
        assert during.closures == ()
        assert not during.consistent
        assert ("D10", "UNKNOWN", "D10:missing-fills", None) in not_match(during)
        assert h4.recon._cursor_ms[h4.key] == cursor
    h4.usd.fail.clear()
    healed: list[ReconPass] = []
    for _ in range(3):
        h4.advance_s(6)
        healed.append(h4.must_full())
    first = healed[0]
    assert first.closures == (("trd_e12_sim_0001", "STOP_LOSS_HIT"),), first.closures
    assert ("D2", "DRIFT", "RC-O06", h4.key.symbol) in not_match(first), not_match(first)
    assert healed[-1].consistent, not_match(healed[-1])
    assert reducing_writes(h4.log()[writes:]) == []


def test_a_fill_inside_a_long_failed_window_is_still_found_after_it() -> None:
    outage_over_a_stop()
