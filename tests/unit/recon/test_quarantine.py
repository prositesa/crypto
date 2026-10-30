"""RC-Q01..Q06 quarantine boundaries; actual five-read facts, never sleeps."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.execution import test_venue_models as native
from tests.unit.recon import test_compare as f
from trader_domain import recon_model as recon
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_machine import ReadObservation
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_intent import IntentEffect
from trader_domain.venue_models import VenueResult

D = Decimal


def quarantine() -> recon.Quarantine:
    q = recon.start_quarantine(
        f.binding(),
        f.FAMILY,
        recon.QuarantineSeed(
            boot_id="boot-a",
            absent_utc_ns=1700000000000000000,
            absent_mono_ns=0,
            sent_exchange_ms=1000,
            pre_signed_quantity=D(0),
            pre_fill_cursor="before",
            pre_fill_ids=frozenset(),
            reservation_quantity=D(10),
        ),
        effect=IntentEffect.RISK_INCREASING,
    )
    assert q is not None
    return q


def clear_read(at: int, **changes: object) -> recon.ReadSet:
    p = f.packet(
        at,
        all_orders=replace(f.capture((), at=at), since_exchange_ms=1000),
        fills=replace(f.capture((), at=at), cursor="before"),
        by_id=(
            ReadObservation(
                native.scope(),
                f.KEY,
                f.FAMILY,
                f.CID,
                at,
                VenueResult(
                    ClassifiedOutcome(OutcomeClass.STATE_CONFLICT, "native:-2013", 400, -2013), None
                ),
            ),
        ),
    )
    fields: dict[str, object] = {"segments": (p, f.packet(at, native.scope(ContractVenue.COIN_M)))}
    fields.update(changes)
    return f.read(at, **fields)


def test_q01_only_explicit_risk_increasing_entry_or_manual_enters_quarantine() -> None:
    q = quarantine()
    assert q.entry_hold
    assert q.reservation_quantity == 10
    reduced = recon.start_quarantine(
        f.binding("redL00" + "0" * 26),
        f.FAMILY,
        recon.QuarantineSeed(
            boot_id=q.boot_id,
            absent_utc_ns=q.absent_utc_ns,
            absent_mono_ns=0,
            sent_exchange_ms=1000,
            pre_signed_quantity=D(0),
            pre_fill_cursor="before",
            pre_fill_ids=frozenset(),
            reservation_quantity=D(1),
        ),
        effect=IntentEffect.RISK_REDUCING,
    )
    assert reduced is None


def test_q03_requires_full_window_and_latest_two_complete_samples() -> None:
    q, effect = recon.quarantine_step(
        quarantine(), clear_read(59 * f.NS), 59 * f.NS, recon.ReconPolicy()
    )
    assert q.entry_hold
    assert effect == (recon.QuarantineEffect.HOLD,)
    q, effect = recon.quarantine_step(q, clear_read(60 * f.NS), 60 * f.NS, recon.ReconPolicy())
    assert q.state is recon.QuarantineState.RELEASED
    assert effect == (recon.QuarantineEffect.RELEASE,)
    assert not q.entry_hold


@pytest.mark.parametrize("missing", ["positions", "orders", "algos", "fills", "all_orders"])
def test_failed_required_read_resets_stability_and_never_releases(missing: str) -> None:
    q, _ = recon.quarantine_step(
        quarantine(), clear_read(59 * f.NS), 59 * f.NS, recon.ReconPolicy()
    )
    read = clear_read(60 * f.NS)
    read = replace(read, segments=(f.without(read.segments[0], missing), read.segments[1]))
    q, _ = recon.quarantine_step(q, read, 60 * f.NS, recon.ReconPolicy())
    assert q.entry_hold
    assert q.stable_observations == ()


def test_q04_positive_late_fill_adopts_but_keeps_entry_hold_and_full_reservation() -> None:
    read = clear_read(60 * f.NS)
    p = replace(
        read.segments[0], fills=replace(f.capture((f.fill(),), at=60 * f.NS), cursor="before")
    )
    q, effect = recon.quarantine_step(
        quarantine(), replace(read, segments=(p, read.segments[1])), 60 * f.NS, recon.ReconPolicy()
    )
    assert q.state is recon.QuarantineState.ADOPTED
    assert q.entry_hold
    assert q.reservation_quantity == 10
    assert effect == (recon.QuarantineEffect.ADOPT_AND_VERIFY,)


def test_q06_restart_requires_new_boot_and_restarts_whole_window() -> None:
    q, _ = recon.quarantine_step(
        quarantine(), clear_read(59 * f.NS), 59 * f.NS, recon.ReconPolicy()
    )
    first = replace(clear_read(60 * f.NS), boot_id="boot-b")
    restarted = recon.restart_quarantine(q, first)
    assert restarted.period_started_mono_ns == first.observed_mono_ns
    assert restarted.absent_utc_ns == q.absent_utc_ns
    assert restarted.pre_fill_cursor == q.pre_fill_cursor
    assert restarted.stable_observations == ()
    with pytest.raises(ValueError, match="FULL_REQUIRED"):
        recon.restart_quarantine(q, replace(first, full=False))


def test_unresolved_timeout_halts_without_releasing_reservation() -> None:
    q, effect = recon.quarantine_step(
        quarantine(), f.read(120 * f.NS), 120 * f.NS, recon.ReconPolicy()
    )
    assert q.state is recon.QuarantineState.HALTED
    assert q.entry_hold
    assert q.reservation_quantity == 10
    assert effect == (recon.QuarantineEffect.HALT,)


def test_q05_requires_fresh_quick_and_caps_late_fill_close_to_actual_position() -> None:
    q, _ = recon.quarantine_step(
        quarantine(), clear_read(59 * f.NS), 59 * f.NS, recon.ReconPolicy()
    )
    q, _ = recon.quarantine_step(q, clear_read(60 * f.NS), 60 * f.NS, recon.ReconPolicy())
    with pytest.raises(ValueError, match="FRESH_QUICK"):
        recon.quarantine_pre_entry(q, clear_read(60 * f.NS))
    read = clear_read(62 * f.NS)
    p = replace(
        read.segments[0],
        positions=f.capture((f.held(signed_quantity=D("0.5")),), at=62 * f.NS),
        fills=f.capture((f.fill(quantity=D(2)),), at=62 * f.NS),
    )
    result = recon.quarantine_pre_entry(q, replace(read, segments=(p, read.segments[1])))
    assert not result.entries_allowed
    assert result.excess_quantity == D("0.5")
    # N12/RC-O11: the excess becomes the same reduce-only close of exactly that quantity.
    assert result.actions == (
        recon.RepairAction(recon.RepairKind.REDUCE_EXCESS, native.scope(), f.KEY, None, D("0.5")),
    )


def test_history_window_and_fill_cursor_cannot_be_invented_or_partial() -> None:
    read = clear_read(60 * f.NS)
    p = replace(
        read.segments[0], all_orders=replace(f.capture((), at=60 * f.NS), since_exchange_ms=1001)
    )
    q, _ = recon.quarantine_step(
        quarantine(), replace(read, segments=(p, read.segments[1])), 60 * f.NS, recon.ReconPolicy()
    )
    assert q.stable_observations == ()
    assert q.entry_hold


def test_q05_late_fill_does_not_close_preexisting_position_quantity() -> None:
    q = replace(
        quarantine(),
        pre_signed_quantity=D(1),
        state=recon.QuarantineState.RELEASED,
        last_observed_mono_ns=60 * f.NS,
    )
    read = clear_read(62 * f.NS)
    p = replace(
        read.segments[0],
        positions=f.capture((f.held(signed_quantity=D("1.5")),), at=62 * f.NS),
        fills=f.capture((f.fill(quantity=D(2)),), at=62 * f.NS),
    )
    result = recon.quarantine_pre_entry(q, replace(read, segments=(p, read.segments[1])))
    assert result.excess_quantity == D("0.5")
    assert not result.entries_allowed
    assert [(a.kind, a.quantity) for a in result.actions] == [
        (recon.RepairKind.REDUCE_EXCESS, D("0.5"))
    ]


def test_q05_duplicate_fill_ids_never_authorize_an_excess_close() -> None:
    q = replace(quarantine(), state=recon.QuarantineState.RELEASED, last_observed_mono_ns=60 * f.NS)
    read = clear_read(62 * f.NS)
    p = replace(
        read.segments[0],
        positions=f.capture((f.held(),), at=62 * f.NS),
        fills=f.capture((f.fill(), f.fill()), at=62 * f.NS),
    )
    result = recon.quarantine_pre_entry(q, replace(read, segments=(p, read.segments[1])))
    assert result.excess_quantity is None
    assert not result.entries_allowed
    assert result.actions == ()


def test_q05_late_fill_that_would_flip_or_add_nothing_closes_nothing() -> None:
    q = replace(quarantine(), state=recon.QuarantineState.RELEASED, last_observed_mono_ns=60 * f.NS)
    read = clear_read(62 * f.NS)
    for position in (f.held(signed_quantity=D(-1)), f.held(signed_quantity=D(0))):
        p = replace(
            read.segments[0],
            positions=f.capture((position,), at=62 * f.NS),
            fills=f.capture((f.fill(),), at=62 * f.NS),
        )
        result = recon.quarantine_pre_entry(q, replace(read, segments=(p, read.segments[1])))
        assert not result.entries_allowed
        assert result.actions == ()
