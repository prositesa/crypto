"""P5 H4 generated divergences: every drift the plan names, alone and combined.

Owner document: .cache/p5-design/PLAN.md task H4 (the divergences and the required properties:
convergence within 3 passes, never flatten on drift, never touch foreign, idempotent, fail
closed), 7.4 (a late order after ABSENT is adopted and protected), 7.5 (D1-D16), N11-N13 and
M66. Written by a non-author of Recon.

``tests.hardening.h4.catalogue`` makes each divergence and holds every run of the real Recon to
the five properties (``check_properties``) plus the divergence's own drift-table verdict. The
seeded generator composes pairs and triples of divergences of different groups. The two late
order timelines and the closed-session silence need their own clocks and are written out here.
"""

from decimal import Decimal
from typing import TYPE_CHECKING, Final

import pytest

from tests.hardening.h4.catalogue import (
    BY_NAME,
    CATALOGUE,
    GENERATED_PAIRS,
    GENERATED_TRIPLES,
    check_properties,
    generated,
    observe,
)
from tests.hardening.h4.drift import (
    BOOT,
    DriftRig,
    Make,
    h4_rig,
    not_match,
    reducing_writes,
    signature,
)
from tests.unit.execution.e12_support import TRADE_ID
from tests.unit.recon.e13_support import stream_state
from trader.execution.protection import ProtectionStatus
from trader.recon.recon import LinkState, PassKind
from trader_domain.contract_family import ContractVenue
from trader_domain.recon_model import (
    ClientBinding,
    ContractFact,
    QuarantineSeed,
    QuarantineState,
    start_quarantine,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect

if TYPE_CHECKING:
    from trader.recon.recon import ReconPass

D = Decimal
NS: Final = 1_000_000_000
GENERATED: Final = generated()


@pytest.mark.parametrize("name", [d.name for d in CATALOGUE])
def test_each_divergence_keeps_every_h4_property(name: str) -> None:
    check_properties(observe(BY_NAME[name]))


@pytest.mark.parametrize("index", range(len(GENERATED)), ids=[d.name for d in GENERATED])
def test_generated_combinations_keep_every_h4_property(index: int) -> None:
    check_properties(observe(GENERATED[index]))


def test_the_generator_is_seeded_and_spans_every_pairable_group() -> None:
    again = generated()
    assert [d.name for d in again] == [d.name for d in GENERATED]
    assert len(GENERATED) == GENERATED_PAIRS + GENERATED_TRIPLES
    groups = {g for d in GENERATED for g in d.group.split("+")}
    assert groups == {d.group for d in CATALOGUE if d.pairable}
    for divergence in GENERATED:
        parts = divergence.group.split("+")
        assert len(parts) == len(set(parts)) in {2, 3}


def test_a_converged_account_decides_the_same_and_writes_nothing_for_an_hour() -> None:
    """Idempotent: a quiet, converged account read again and again (FULL every 10 min, QUICK
    between) gives the same decision every time and writes nothing."""
    h4 = h4_rig()
    first = h4.settle()
    writes = len(h4.log())
    quicks = set()
    for _ in range(6):
        h4.advance_s(300)
        quick = h4.quick({h4.key}, "L-D")
        assert quick is not None
        # a QUICK never proves the account (its account rows stay UNKNOWN), but finds nothing
        assert [row for row in not_match(quick) if row[3] is not None] == []
        assert quick.verdicts.blocked_keys == frozenset()
        quicks.add(signature(quick))
        h4.advance_s(300)
        assert signature(h4.must_full()) == signature(first)
    assert len(quicks) == 1
    assert h4.log()[writes:] == []
    assert h4.recon.entries_allowed()


# --- a late order after ABSENT (7.4, Q01-Q06, N8) ----------------------------------------------


def quarantined(lag_s: int, make: Make = h4_rig) -> tuple[DriftRig, str, int]:
    """The entry executed, its answer was lost and the venue's queries lag ``lag_s``: the
    journal judged it ABSENT after the horizon and holds the quarantine (Q01)."""
    h4 = make(protect=False, rebase=True)
    cid = h4.rig.binding.trade.entry_client_id
    base = h4.local.base
    base.absent_entry = True
    base.positions = []
    h4.usd.hidden.add(cid)
    h4.usd.edit["positions"] = lambda row: row.model_copy(  # type: ignore[attr-defined]
        update={"signed_quantity": D(0), "entry_price": None}
    )
    now_ms = h4.clock.now_utc_ns() // 1_000_000
    seed = QuarantineSeed(
        boot_id=BOOT,
        absent_utc_ns=h4.clock.now_utc_ns(),
        absent_mono_ns=h4.clock.monotonic_ns(),
        sent_exchange_ms=now_ms,
        pre_signed_quantity=D(0),
        pre_fill_cursor=str(now_ms - 3_600_000),
        pre_fill_ids=frozenset(),
        reservation_quantity=base.entry_quantity,
    )
    quarantine = start_quarantine(
        ClientBinding(h4.scope, h4.key, cid),
        h4.rig.binding.trade.family,
        seed,
        effect=IntentEffect.RISK_INCREASING,
    )
    assert quarantine is not None
    base.quarantines = [quarantine]
    return h4, cid, h4.clock.monotonic_ns() + lag_s * NS


def _late_runs(h4: DriftRig, cid: str, visible_at: int, steps: int) -> "list[ReconPass]":
    runs = []
    for index in range(steps):
        h4.advance_s(7 if index else 6)
        if h4.clock.monotonic_ns() >= visible_at:
            h4.usd.hidden.discard(cid)
            h4.usd.edit.pop("positions", None)
        runs.append(h4.must_full(boot=index == 0))
    return runs


def late_order_in_quarantine(make: Make = h4_rig) -> None:
    """RC-FT30 v1 (Q04): frozen while ABSENT; when the late order shows, it is adopted by its
    client id and protected in that pass, and the account is consistent by the next one; one
    entry and one stop in all, never a close."""
    h4, cid, visible_at = quarantined(12, make)
    runs = _late_runs(h4, cid, visible_at, 5)
    assert (cid, "HOLD") in runs[0].quarantine_effects
    assert h4.passes[0].kind is PassKind.FULL
    seen = next(i for i, r in enumerate(runs) if (cid, "ADOPT_AND_VERIFY") in r.quarantine_effects)
    assert "BELIEF_CORRECTED" in runs[seen].changes
    assert all(r.consistent for r in runs[seen + 1 : seen + 3]), [not_match(r) for r in runs]
    assert h4.rig.desk.cover(TRADE_ID).status is ProtectionStatus.VERIFIED
    operations = [row[0] for row in h4.log()]
    assert operations.count("submit_order") == 1  # the one entry, never sent again
    assert operations.count("submit_algo") == 1  # its one stop
    assert reducing_writes(h4.log()) == []
    assert h4.recon.entry_code(h4.key) is RiskCode.SYMBOL_FROZEN  # Q04 keeps the entry hold
    assert h4.local.base.quarantines[0].state is QuarantineState.ADOPTED


def test_a_late_order_in_quarantine_is_adopted_and_protected_within_3_passes() -> None:
    late_order_in_quarantine()


def late_order_after_release(make: Make = h4_rig) -> None:
    """RC-FT30 v2 / 7.4: the quarantine released at 60 s and two stable reads; the late order
    and its fill show at 90 s: adopted, protected and consistent within 3 passes, never a
    second entry, never a close."""
    h4, cid, visible_at = quarantined(90, make)
    runs = _late_runs(h4, cid, visible_at, 15)
    released = next(i for i, r in enumerate(runs) if (cid, "RELEASE") in r.quarantine_effects)
    seen = next(i for i, r in enumerate(runs) if r.closures or not r.consistent)
    assert released < seen
    assert h4.passes[released].read.started_mono_ns < visible_at
    after = runs[seen : seen + 3]
    assert after[0].kind is PassKind.FULL
    assert after[-1].consistent, [not_match(r) for r in after]
    assert h4.rig.desk.cover(TRADE_ID).status is ProtectionStatus.VERIFIED
    operations = [row[0] for row in h4.log()]
    assert operations.count("submit_order") == 1
    assert operations.count("submit_algo") == 1
    assert reducing_writes(h4.log()) == []


def test_a_late_order_after_the_release_is_adopted_and_protected_within_3_passes() -> None:
    late_order_after_release()


# --- TradFi closed-session silence (D16) -----------------------------------------------------


def test_closed_session_silence_is_a_gap_never_a_fault() -> None:
    """D16: an hour of silence on a closed session (the stream quiet, the mark frozen) is a
    stream gap like any other: STALE, a FULL run, the buffer released, entries after the hold;
    never HALTED, never an alarm, the stop rests."""
    h4 = h4_rig()
    h4.local.contracts = (
        ContractFact(scope=h4.scope, key=h4.key, delivered=False, session_open=False),
    )
    h4.settle()
    writes = len(h4.log())
    h4.recon.on_event(stream_state(h4.scope, h4.clock, connected=False))
    assert h4.recon.state() is LinkState.STALE
    assert not h4.recon.entries_allowed()
    h4.advance_s(3600)
    h4.streams[ContractVenue.USD_M].epoch = 2
    h4.recon.on_event(stream_state(h4.scope, h4.clock, connected=True))
    (gap,) = h4.tick()
    assert gap.kind is PassKind.FULL
    assert gap.consistent, not_match(gap)
    assert h4.streams[ContractVenue.USD_M].released == [2]
    assert h4.recon.state() is LinkState.RUNNING
    for _ in range(2):
        h4.advance_s(20)
        run = h4.must_full()
        assert ("D16", "D16:closed-session") in {
            (v.rule.value, v.table_row) for v in run.verdicts.verdicts
        }
    assert h4.recon.entries_allowed()
    assert not h4.recon.halted
    assert h4.log()[writes:] == []


def test_closed_session_silence_while_connected_is_never_a_fault() -> None:
    """D16 with the stream connected: an hour without one event, Recon ticking and running a
    FULL pass every five minutes, is never STALE, never HALTED, writes nothing, keeps the D16
    closed-session row and leaves the position exactly as it was."""
    h4 = h4_rig()
    h4.local.contracts = (
        ContractFact(scope=h4.scope, key=h4.key, delivered=False, session_open=False),
    )
    h4.settle()
    writes = len(h4.log())
    position = h4.position()
    for _ in range(12):
        h4.advance_s(300)
        h4.tick()
        run = h4.must_full()
        assert run.consistent, not_match(run)
        assert h4.recon.state() is not LinkState.STALE
        assert not h4.recon.halted
        assert ("D16", "D16:closed-session") in {
            (v.rule.value, v.table_row) for v in run.verdicts.verdicts
        }
    assert h4.recon.entries_allowed()
    assert h4.log()[writes:] == []
    assert h4.position() == position
