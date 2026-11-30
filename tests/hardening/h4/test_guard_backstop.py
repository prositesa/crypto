"""P5 H4 AMENDMENT 5: sbox view differences and the GUARD_BACKSTOP adoption of guard orders.

Owner document: .cache/p5-design/PLAN.md AMENDMENT 5 section 5 ("H4 adds sbox view differences
and the GUARD_BACKSTOP adoption of gps, gfl and gfd orders"; E3: "D14 does not apply to a gps,
gfl or gfd order whose cid is in sbox_sent_cids ... a guard-role cid that sbox reports as
NEVER_SENT or UNKNOWN, or that cannot be checked, stays under D14 (fail closed)"; RC-P07 keeps
the tightest VALID_STOP and never cancels a guard stop) and N11. Written by a non-author of
Recon.

The view shows a real stop of the venue under a guard-minted id (core has no journal row for
it), and ``SboxView`` answers sbox's write.status for each exact binding. Recon asks sbox only
about guard roles it does not journal, and only a SENT answer for that exact binding adopts.
What a SENT adoption must give: NTC.GUARD_BACKSTOP, D14 MATCH, no DURABILITY_VIOLATION, no
EXCHANGE_FAULT input, no HALT, no N13 sweep, the gps kept as the position's protection (with
the pinned StopFact sbox reports), and no request that names a guard id. Everything else
(NEVER_SENT, UNKNOWN, a SENT for another binding, a stop sbox reports no facts for) fails
closed and still never touches the guard order.

Not attacked here: a FILLED gfl or gfd close sbox SENT (Recon never asks sbox about it, so its
fill never explains D2: defect H4-D3, reproducer under .cache/hardening/h4/defects/), and a
write.status port that raises (H4-D6).
"""

from decimal import Decimal
from typing import TYPE_CHECKING, Final

import pytest

from tests.hardening.h4.catalogue import expected_n13
from tests.hardening.h4.drift import (
    ETH_KEY,
    DriftRig,
    Make,
    Shown,
    gfd_id,
    gfl_id,
    gps_id,
    h4_rig,
    not_match,
    outside_close,
    outside_stop,
    reducing_writes,
    stop_fact,
)
from trader_domain.exec_ids import ClientIdRole, Ownership
from trader_domain.recon_model import ClientBinding, RepairKind
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from trader.recon.recon import ReconPass

D = Decimal
GUARD_PREFIXES: Final = tuple(
    role.value for role in (ClientIdRole.GPS, ClientIdRole.GFL, ClientIdRole.GFD)
)
PASSES: Final = 4
GAP_S: Final = 6


def _runs(h4: DriftRig, passes: int = PASSES) -> "list[ReconPass]":
    runs = []
    for _ in range(passes):
        h4.advance_s(GAP_S)
        runs.append(h4.must_full())
    return runs


def _no_guard_request(h4: DriftRig) -> None:
    """Core never names a guard-minted id in any request: no write, and no cancel proposal."""
    assert [row for row in h4.log() if (row[1] or "")[:3] in GUARD_PREFIXES] == []
    for run in h4.passes:
        for action in run.verdicts.actions:
            if action.kind is RepairKind.CANCEL_BY_ID:
                assert action.target_id not in h4.notes.values(), action
        for outcome in run.repairs:
            assert outcome.detail != "GUARD_ORDER", outcome


def _rows(run: "ReconPass", rule: str) -> set[tuple[str, str]]:
    return {(v.kind.value, v.table_row) for v in run.verdicts.verdicts if v.rule.value == rule}


def gps_backstop(answer: bool | None, *, facts: bool = True, make: Make = h4_rig) -> DriftRig:
    """Our desk's stop, shown as sbox's gps backstop: core lost its row (it never journaled a
    guard order), sbox answers ``answer`` for the exact binding (``None``: unknown to sbox)."""
    h4 = make()
    h4.settle()
    stop = h4.stop_cid()
    algo = h4.stop_algo_id()
    trigger = h4.local.base.local_state().algos[0].request.trigger_price
    assert trigger is not None
    h4.local.lost_rows.add(stop)
    h4.usd.rename[stop] = Shown(gps_id(), Ownership.OWN)
    h4.notes["guard_algo"] = algo
    if facts:
        h4.local.guard_facts.append(stop_fact(h4, algo, trigger))
    if answer is not None:
        h4.sbox.answer(h4.scope, h4.key, gps_id(), value=answer)
    return h4


def adopted_gps(make: Make = h4_rig) -> None:
    h4 = gps_backstop(answer=True, make=make)
    writes = len(h4.log())
    runs = _runs(h4)
    binding = ClientBinding(h4.scope, h4.key, gps_id())
    for run in runs:
        assert RiskCode.GUARD_BACKSTOP in run.verdicts.ntc
        assert ("MATCH", "AMEND5:SENT-guard") in _rows(run, "D14")
        assert not run.durability_violation
        assert not run.exchange_fault
        assert not run.verdicts.halted
        assert run.n13_queries == ()
        assert run.consistent, not_match(run)
        assert ("MATCH", "RC-P01") in _rows(run, "D9")  # the gps is the position's protection
        assert not {a.kind for a in run.verdicts.actions} & {
            RepairKind.PROTECT,
            RepairKind.CANCEL_BY_ID,
            RepairKind.EMERGENCY_CLOSE,
        }
    assert set(h4.sbox.asked) == {binding}
    assert len(h4.sbox.asked) == PASSES
    assert h4.recon.entries_allowed()
    assert h4.log()[writes:] == []
    _no_guard_request(h4)


def test_a_gps_stop_sbox_sent_is_adopted_as_the_guard_backstop_with_no_trip() -> None:
    adopted_gps()


def unadopted_gps(answer: bool | None, *, make: Make = h4_rig) -> None:
    """NEVER_SENT or UNKNOWN stays under D14: DURABILITY_VIOLATION, EXCHANGE_INCONSISTENT, the
    EXCHANGE_FAULT input and one N13 sweep; a protective role is adopted, never cancelled."""
    h4 = gps_backstop(answer=answer, make=make)
    runs = _runs(h4)
    for run in runs:
        assert ("MISMATCH", "RC-O02") in _rows(run, "D14")
        assert run.durability_violation
        assert run.exchange_fault
        assert RiskCode.EXCHANGE_INCONSISTENT in run.verdicts.ntc
        assert RiskCode.GUARD_BACKSTOP not in run.verdicts.ntc
        assert h4.key in run.verdicts.blocked_keys
        kinds = {a.kind for a in run.verdicts.actions if a.target_id == h4.notes["guard_algo"]}
        assert kinds == {RepairKind.ADOPT_ORDER}
    assert [r.n13_queries for r in runs] == [expected_n13(h4), (), (), ()]
    assert signature_tail(runs)
    assert not h4.recon.entries_allowed()
    assert reducing_writes(h4.log()) == []
    _no_guard_request(h4)


def signature_tail(runs: "list[ReconPass]") -> bool:
    return not_match(runs[2]) == not_match(runs[3])


@pytest.mark.parametrize("answer", [False, None])
def test_a_gps_stop_sbox_never_sent_or_does_not_know_stays_under_d14(
    answer: bool | None,
) -> None:
    unadopted_gps(answer, make=h4_rig)


def test_a_sent_answer_for_another_binding_never_adopts() -> None:
    """sbox_sent_cids is keyed by the full binding: the same text SENT on another instrument
    is not a SENT for this one (Recon asks with the row's own scope and instrument)."""
    h4 = gps_backstop(answer=None)
    h4.sbox.answer(h4.scope, ETH_KEY, gps_id(), value=True)
    run = _runs(h4, 1)[0]
    assert h4.sbox.asked == [ClientBinding(h4.scope, h4.key, gps_id())]
    assert ("MISMATCH", "RC-O02") in _rows(run, "D14")
    assert RiskCode.GUARD_BACKSTOP not in run.verdicts.ntc
    _no_guard_request(h4)


def test_journaled_orders_are_never_asked_of_sbox() -> None:
    """Only guard roles without a journal row reach write.status; core's own stop never does."""
    h4 = h4_rig()
    h4.settle()
    _runs(h4)
    assert h4.sbox.asked == []


@pytest.mark.parametrize("journaled", [False, True])
def test_a_journaled_guard_role_id_is_never_asked_of_sbox(journaled: bool) -> None:
    """The journal filter itself (AMENDMENT 5 E13: write.status only for a guard cid with no
    journal row): a gps-shaped id core holds a journal row for is skipped before sbox is
    asked. The twin without the row is asked, so the role filter alone cannot pass this."""
    h4 = h4_rig()
    h4.settle()
    h4.usd.rename[h4.stop_cid()] = Shown(gps_id(), Ownership.OWN)
    if journaled:
        h4.local.base.extra_clients.add(ClientBinding(h4.scope, h4.key, gps_id()))
    _runs(h4, 1)
    if journaled:
        assert h4.sbox.asked == []
    else:
        assert h4.sbox.asked == [ClientBinding(h4.scope, h4.key, gps_id())]


def test_a_gps_stop_without_the_pinned_facts_is_unknown_never_replaced_or_cancelled() -> None:
    """A SENT gps whose VALID_STOP facts core does not hold: adopted (no D14), but the join is
    UNKNOWN (RC-P02), never MISSING: nothing is placed or cancelled inside recon.max_resolve_s."""
    h4 = gps_backstop(answer=True, facts=False)
    writes = len(h4.log())
    runs = _runs(h4)
    for run in runs:
        assert ("UNKNOWN", "RC-P02") in _rows(run, "D9")
        assert ("MATCH", "AMEND5:SENT-guard") in _rows(run, "D14")
        assert not run.durability_violation
        assert not {a.kind for a in run.verdicts.actions} & {
            RepairKind.PROTECT,
            RepairKind.CANCEL_BY_ID,
        }
    assert h4.log()[writes:] == []
    _no_guard_request(h4)


@pytest.mark.parametrize(("trigger", "kept_own"), [(D("80000.00"), True), (D("82000.00"), False)])
def test_rc_p07_keeps_the_tightest_stop_and_never_cancels_a_guard_stop(
    trigger: Decimal, kept_own: bool
) -> None:
    """Our journaled stop and sbox's gps backstop on one position: the tightest VALID_STOP is
    kept; a looser gps is left in place (only sbox removes it); when the gps is tighter, our
    own looser stop is the duplicate, cancelled by its own id after protection is verified."""
    h4 = h4_rig()
    h4.settle()
    real, algo = outside_stop(h4, trigger)
    h4.usd.rename[real] = Shown(gps_id(), Ownership.OWN)
    h4.notes["guard_algo"] = algo
    h4.local.guard_facts.append(stop_fact(h4, algo, trigger))
    h4.sbox.answer(h4.scope, h4.key, gps_id(), value=True)
    own = h4.stop_cid()
    own_algo = h4.stop_algo_id()
    writes = len(h4.log())
    runs = _runs(h4)
    first = runs[0]
    cancels = [a for a in first.verdicts.actions if a.kind is RepairKind.CANCEL_BY_ID]
    assert all(
        a.target_id != algo
        for r in runs
        for a in r.verdicts.actions
        if a.kind is RepairKind.CANCEL_BY_ID
    )
    assert all(a.after_protection_verified for a in cancels)
    cancelled = [row for row in h4.log()[writes:] if row[0] == "cancel_algo"]
    if kept_own:
        assert cancels == []
        assert cancelled == []
    else:
        assert [a.target_id for a in cancels] == [own_algo]
        assert cancelled == [("cancel_algo", own, True)]
    assert all(RiskCode.GUARD_BACKSTOP in r.verdicts.ntc for r in runs)
    assert runs[-1].consistent, not_match(runs[-1])
    _no_guard_request(h4)


@pytest.mark.parametrize("answer", [False, None])
@pytest.mark.parametrize(("shown", "quantity"), [(gfl_id(), "0.030"), (gfd_id(), "0.010")])
def test_a_guard_close_sbox_never_sent_never_explains_the_position(
    shown: str, quantity: str, answer: bool | None
) -> None:
    """A gfl or gfd fill sbox does not confirm explains nothing (D2 unexplained: frozen,
    UNKNOWN_POSITION_STATE); Recon closes or reduces nothing more and never names the id."""
    h4 = h4_rig()
    h4.settle()
    real = outside_close(h4, D(quantity))
    h4.usd.rename[real] = Shown(shown, Ownership.OWN)
    if answer is not None:
        h4.sbox.answer(h4.scope, h4.key, shown, value=answer)
    writes = len(h4.log())
    position = h4.position()
    runs = _runs(h4)
    for run in runs:
        assert ("MISMATCH", "RC-O06" if quantity == "0.030" else "RC-O07") in _rows(run, "D2")
        assert RiskCode.UNKNOWN_POSITION_STATE in run.verdicts.ntc
        assert RiskCode.GUARD_BACKSTOP not in run.verdicts.ntc
        assert h4.key in run.verdicts.blocked_keys
    assert not_match(runs[2]) == not_match(runs[3])
    assert reducing_writes(h4.log()[writes:]) == []
    assert h4.position() == position
    _no_guard_request(h4)
