"""Core arming indexing, immutable times, revocations and bounded recovery."""

from dataclasses import replace
from decimal import Decimal

import pytest

from trader.plans.armings import (
    ArmingBook,
    ArmingBookLimits,
    ArmingBookSnapshot,
    ArmingUpdateCode,
)
from trader_domain.ai_health import AiHealthFacts, BoundAiHealth
from trader_domain.arming import (
    ArmingParams,
    Authority,
    CoverageMiss,
    NotCovered,
    ScopeKind,
    coverage,
)
from trader_domain.exchange_models import PositionDirection


class Health:
    def __init__(self) -> None:
        self.value = AiHealthFacts(ai_available=True, malformed_ai_response=False)

    def facts(self) -> AiHealthFacts:
        return self.value


def limits(**changes: int) -> ArmingBookLimits:
    values = {
        "max_scope_entries": 16,
        "max_exclusions": 8,
        "max_pending_sheets": 8,
        "max_sheet_ids": 32,
    }
    values.update(changes)
    return ArmingBookLimits(**values)


def book(health: Health | BoundAiHealth, **changes: int) -> ArmingBook:
    return ArmingBook(
        catalogue={"lin_fast", "lin_bar"},
        fast_lineages={"lin_fast"},
        params=ArmingParams(3600),
        limits=limits(**changes),
        health=health,
    )


def entry(
    *,
    lineage: str = "lin_fast",
    kind: str = "GLOBAL",
    value: str = "ALL",
    state: str = "ARMED",
    factor: str = "1.0",
    minutes: int = 5,
) -> dict[str, object]:
    return {
        "lineage_id": lineage,
        "scope_kind": kind,
        "scope_value": value,
        "state": state,
        "sides": "BOTH",
        "size_factor": factor,
        "valid_minutes": minutes,
        "rationale_code": "REGIME_FIT",
    }


def sheet(
    number: int,
    at: int,
    *entries: dict[str, object],
    excluded: tuple[str, ...] = (),
    disarm: bool = False,
) -> dict[str, object]:
    return {
        "arm_id": f"arm_{number:026d}",
        "decided_at_exch_ms": at,
        "discussion_ref": "epi_test",
        "entries": list(entries),
        "excluded": [{"symbol": symbol, "reason": "NEWS"} for symbol in excluded],
        "disarm_all": disarm,
    }


def ask(instance: ArmingBook, now: int, *, lineage: str = "lin_fast") -> Authority | NotCovered:
    return instance.coverage(
        lineage_id=lineage,
        symbol="ETHUSDT",
        side=PositionDirection.LONG,
        now_exch_ms=now,
        family="CRYPTO",
        cluster="L1",
    )


def test_scope_index_keeps_the_original_earliest_expiry_and_smallest_factor() -> None:
    instance = book(Health())
    instance.ingest(sheet(1, 0, entry(minutes=10)), now_exch_ms=0)
    instance.ingest(
        sheet(2, 1000, entry(kind="FAMILY", value="CRYPTO", factor="0.5")),
        now_exch_ms=1000,
    )
    instance.ingest(
        sheet(3, 2000, entry(kind="SYMBOL", value="ETHUSDT", factor="0.75", minutes=10)),
        now_exch_ms=2000,
    )
    assert ask(instance, 3000) == Authority(
        f"arm_{3:026d}", 301000, ScopeKind.SYMBOL, "ETHUSDT", Decimal("0.5")
    )


def test_replay_never_renews_the_original_exclusive_deadline() -> None:
    instance = book(Health())
    original = sheet(1, 0, entry())
    assert instance.ingest(original, now_exch_ms=0).code is ArmingUpdateCode.APPLIED
    assert instance.ingest(original, now_exch_ms=299999).code is ArmingUpdateCode.REPLAY
    assert isinstance(ask(instance, 299999), Authority)
    assert ask(instance, 300000) == NotCovered(CoverageMiss.NOT_ARMED)
    assert len(instance.snapshot().sheets) == 1


def test_same_source_id_with_different_content_is_a_visible_conflict() -> None:
    instance = book(Health())
    instance.ingest(sheet(1, 0, entry(factor="0.5")), now_exch_ms=0)
    conflict = instance.ingest(sheet(1, 1000, entry(factor="1.0")), now_exch_ms=1000)
    assert conflict.code is ArmingUpdateCode.CONFLICT
    found = ask(instance, 1000)
    assert isinstance(found, Authority)
    assert (found.size_factor, found.valid_until_ms) == (Decimal("0.5"), 300000)


def test_late_older_sheet_does_not_replace_the_latest_scope_entry() -> None:
    instance = book(Health())
    instance.ingest(sheet(3, 2000, entry(state="DISARMED")), now_exch_ms=2000)
    assert (
        instance.ingest(sheet(2, 1000, entry()), now_exch_ms=2000).code is ArmingUpdateCode.RECORDED
    )
    assert ask(instance, 3000) == NotCovered(CoverageMiss.DISARMED)
    instance.ingest(sheet(4, 4000, entry(factor="0.25")), now_exch_ms=4000)
    found = ask(instance, 4000)
    assert isinstance(found, Authority)
    assert found.size_factor == Decimal("0.25")


def test_future_sheet_waits_for_its_original_decision_time() -> None:
    instance = book(Health())
    instance.ingest(sheet(1, 0, entry(factor="0.5")), now_exch_ms=0)
    assert (
        instance.ingest(sheet(2, 5000, entry(factor="0.25")), now_exch_ms=0).code
        is ArmingUpdateCode.DEFERRED
    )
    before = ask(instance, 4999)
    after = ask(instance, 5000)
    assert isinstance(before, Authority)
    assert before.size_factor == Decimal("0.5")
    assert isinstance(after, Authority)
    assert after.size_factor == Decimal("0.25")
    assert after.valid_until_ms == 305000


@pytest.mark.parametrize("now", [0, 1000, 299999, 300000, 3600000])
def test_indexed_projection_agrees_with_the_original_l0_coverage(now: int) -> None:
    instance = book(Health())
    instance.ingest(sheet(1, 0, entry()), now_exch_ms=0)
    instance.ingest(
        sheet(2, 1000, entry(kind="FAMILY", value="CRYPTO", factor="0.25")),
        now_exch_ms=0,
    )
    instance.ingest(sheet(3, 2000, excluded=("BTCUSDT",)), now_exch_ms=0)
    expected = coverage(
        instance.snapshot().sheets,
        catalogue={"lin_fast", "lin_bar"},
        lineage_id="lin_fast",
        symbol="ETHUSDT",
        side=PositionDirection.LONG,
        now_exch_ms=now,
        family="CRYPTO",
        cluster="L1",
        params=ArmingParams(3600),
    )
    assert ask(instance, now) == expected


def test_exclusion_lapses_without_creating_or_renewing_an_arming() -> None:
    instance = book(Health())
    instance.ingest(sheet(1, 0, entry(minutes=60)), now_exch_ms=0)
    instance.ingest(sheet(2, 1000, excluded=("ETHUSDT",)), now_exch_ms=1000)
    assert ask(instance, 3599999) == NotCovered(CoverageMiss.EXCLUDED)
    assert ask(instance, 3601000) == NotCovered(CoverageMiss.NOT_ARMED)
    assert len(instance.snapshot().sheets) == 2


def test_ai_none_revokes_old_authority_and_health_recovery_does_not_rearm_it() -> None:
    health = Health()
    instance = book(health)
    instance.ingest(sheet(1, 0, entry()), now_exch_ms=0)
    assert isinstance(ask(instance, 1000), Authority)
    health.value = AiHealthFacts(ai_available=False, malformed_ai_response=False)
    assert ask(instance, 2000) == NotCovered(CoverageMiss.DISARM_ALL)
    health.value = AiHealthFacts(ai_available=True, malformed_ai_response=False)
    assert ask(instance, 2001) == NotCovered(CoverageMiss.DISARM_ALL)
    instance.ingest(sheet(2, 2002, entry()), now_exch_ms=2002)
    assert isinstance(ask(instance, 2002), Authority)


def test_observed_disarm_all_is_not_undone_by_a_clock_backstep() -> None:
    instance = book(Health())
    instance.ingest(sheet(1, 0, entry()), now_exch_ms=0)
    assert isinstance(ask(instance, 1000), Authority)
    instance.ingest(sheet(2, 2000, disarm=True), now_exch_ms=2000)
    assert ask(instance, 2000) == NotCovered(CoverageMiss.DISARM_ALL)
    assert ask(instance, 1000) == NotCovered(CoverageMiss.DISARM_ALL)
    instance.ingest(sheet(3, 3000, entry()), now_exch_ms=3000)
    assert isinstance(ask(instance, 3000), Authority)


def test_clock_backstep_keeps_the_older_causal_exclusion() -> None:
    instance = book(Health())
    instance.ingest(sheet(1, 0, entry(minutes=60)), now_exch_ms=0)
    instance.ingest(sheet(2, 1000, excluded=("ETHUSDT",)), now_exch_ms=1000)
    instance.ingest(sheet(3, 2000, excluded=("ETHUSDT",)), now_exch_ms=2000)
    assert ask(instance, 2500) == NotCovered(CoverageMiss.EXCLUDED)
    expected = coverage(
        instance.snapshot().sheets,
        catalogue={"lin_fast", "lin_bar"},
        lineage_id="lin_fast",
        symbol="ETHUSDT",
        side=PositionDirection.LONG,
        now_exch_ms=1500,
        family="CRYPTO",
        cluster="L1",
        params=ArmingParams(3600),
    )
    assert expected == NotCovered(CoverageMiss.EXCLUDED)
    assert ask(instance, 1500) == expected
    assert ask(instance, 2500) == NotCovered(CoverageMiss.EXCLUDED)


def test_clock_backstep_keeps_the_older_causal_scope_disarm() -> None:
    instance = book(Health())
    instance.ingest(sheet(1, 0, entry(minutes=60)), now_exch_ms=0)
    instance.ingest(
        sheet(2, 1000, entry(kind="SYMBOL", value="ETHUSDT", state="DISARMED")),
        now_exch_ms=1000,
    )
    instance.ingest(sheet(3, 2000, entry(kind="SYMBOL", value="ETHUSDT")), now_exch_ms=2000)
    assert isinstance(ask(instance, 2500), Authority)
    expected = coverage(
        instance.snapshot().sheets,
        catalogue={"lin_fast", "lin_bar"},
        lineage_id="lin_fast",
        symbol="ETHUSDT",
        side=PositionDirection.LONG,
        now_exch_ms=1500,
        family="CRYPTO",
        cluster="L1",
        params=ArmingParams(3600),
    )
    assert expected == NotCovered(CoverageMiss.DISARMED)
    assert ask(instance, 1500) == expected
    assert isinstance(ask(instance, 2500), Authority)


@pytest.mark.parametrize(
    "facts",
    [
        AiHealthFacts(ai_available=None, malformed_ai_response=None),
        AiHealthFacts(ai_available=True, malformed_ai_response=None),
        AiHealthFacts(ai_available=True, malformed_ai_response=True),
    ],
)
def test_unknown_or_malformed_health_never_gives_authority(facts: AiHealthFacts) -> None:
    health = Health()
    instance = book(health)
    instance.ingest(sheet(1, 0, entry()), now_exch_ms=0)
    health.value = facts
    assert ask(instance, 1) == NotCovered(CoverageMiss.DISARM_ALL)


def test_unbound_real_health_slot_is_unknown_until_its_producer_is_bound() -> None:
    slot = BoundAiHealth()
    instance = book(slot)
    instance.ingest(sheet(1, 0, entry()), now_exch_ms=0)
    assert ask(instance, 1) == NotCovered(CoverageMiss.DISARM_ALL)
    slot.bind(Health())
    assert isinstance(ask(instance, 2), Authority)


def test_fast_budget_restriction_ends_only_at_the_next_utc_day_and_leaves_bar_rules() -> None:
    instance = book(Health())
    at = 86300000
    instance.ingest(sheet(1, at, entry()), now_exch_ms=at)
    instance.ingest(sheet(2, at, entry(lineage="lin_bar")), now_exch_ms=at)
    instance.mark_fast_budget_exhausted(now_exch_ms=at + 1)
    assert ask(instance, 86399999) == NotCovered(CoverageMiss.DISARMED)
    assert isinstance(ask(instance, 86399999, lineage="lin_bar"), Authority)
    assert isinstance(ask(instance, 86400000), Authority)


def test_future_capacity_is_reserved_before_activation_without_partial_grants() -> None:
    instance = book(Health(), max_scope_entries=1)
    accepted = instance.ingest(sheet(1, 1000, entry()), now_exch_ms=0)
    rejected = instance.ingest(sheet(2, 2000, entry(kind="SYMBOL", value="ETHUSDT")), now_exch_ms=0)
    assert accepted.code is ArmingUpdateCode.DEFERRED
    assert rejected.code is ArmingUpdateCode.CAPACITY
    assert len(instance.snapshot().sheets) == 1
    assert ask(instance, 2000) == Authority(
        f"arm_{1:026d}", 301000, ScopeKind.GLOBAL, "ALL", Decimal("1.0")
    )


@pytest.mark.parametrize(
    ("allocation", "first", "second"),
    [
        ("max_sheet_ids", sheet(1, 0, entry()), sheet(2, 1, entry())),
        ("max_pending_sheets", sheet(1, 1000, entry()), sheet(2, 2000, entry())),
        (
            "max_exclusions",
            sheet(1, 0, excluded=("ETHUSDT",)),
            sheet(2, 0, excluded=("BTCUSDT",)),
        ),
    ],
)
def test_each_resource_limit_refuses_the_complete_incoming_record(
    allocation: str, first: dict[str, object], second: dict[str, object]
) -> None:
    instance = book(Health(), **{allocation: 1})
    assert instance.ingest(first, now_exch_ms=0).accepted
    prior = instance.snapshot()
    assert instance.ingest(second, now_exch_ms=0).code is ArmingUpdateCode.CAPACITY
    assert instance.snapshot() == prior


def test_schema_faults_remain_visible_without_mutation() -> None:
    instance = book(Health())
    record = sheet(1, 0, entry(factor="1.5"))
    outcome = instance.ingest(record, now_exch_ms=0)
    assert outcome.code is ArmingUpdateCode.INVALID_RECORD
    assert outcome.faults
    assert instance.snapshot().sheets == ()


def test_change_notifications_are_replay_safe_and_future_activation_is_observable() -> None:
    instance = book(Health())
    record = sheet(1, 0, entry())
    instance.ingest(record, now_exch_ms=0)
    instance.ingest(record, now_exch_ms=1)
    instance.ingest(sheet(2, 5000, entry(factor="0.5")), now_exch_ms=1)
    first = instance.drain_changes()
    assert [(x.kind, x.arm_id) for x in first] == [("ARMING_CHANGED", f"arm_{1:026d}")]
    assert instance.drain_changes() == ()
    instance.advance(now_exch_ms=5000)
    assert [x.arm_id for x in instance.drain_changes()] == [f"arm_{2:026d}"]


def test_snapshot_restore_preserves_revocations_expiry_and_current_health() -> None:
    health = Health()
    instance = book(health)
    instance.ingest(sheet(1, 0, entry()), now_exch_ms=0)
    health.value = AiHealthFacts(ai_available=False, malformed_ai_response=False)
    ask(instance, 1000)
    saved = instance.snapshot()
    health.value = AiHealthFacts(ai_available=True, malformed_ai_response=False)
    recovered = ArmingBook.restore(
        saved,
        catalogue={"lin_fast", "lin_bar"},
        fast_lineages={"lin_fast"},
        params=ArmingParams(3600),
        limits=limits(),
        health=health,
        now_exch_ms=2000,
    )
    assert recovered.snapshot() == saved
    assert ask(recovered, 2000) == NotCovered(CoverageMiss.DISARM_ALL)
    recovered.ingest(sheet(2, 2001, entry()), now_exch_ms=2001)
    assert isinstance(ask(recovered, 2001), Authority)
    assert ask(recovered, 302001) == NotCovered(CoverageMiss.NOT_ARMED)
    assert recovered.drain_changes()[0].arm_id == f"arm_{2:026d}"


@pytest.mark.parametrize("restore_at", [1000, 2000, 3000])
def test_restore_keeps_an_observed_sheet_disarm_after_a_clock_backstep(restore_at: int) -> None:
    health = Health()
    instance = book(health)
    instance.ingest(sheet(1, 0, entry(minutes=60)), now_exch_ms=0)
    instance.ingest(sheet(2, 2000, disarm=True), now_exch_ms=2000)
    saved = instance.snapshot()
    recovered = ArmingBook.restore(
        saved,
        catalogue={"lin_fast", "lin_bar"},
        fast_lineages={"lin_fast"},
        params=ArmingParams(3600),
        limits=limits(),
        health=health,
        now_exch_ms=restore_at,
    )
    assert ask(recovered, restore_at) == NotCovered(CoverageMiss.DISARM_ALL)
    assert recovered.snapshot() == saved
    recovered.ingest(sheet(3, 4000, entry()), now_exch_ms=4000)
    assert isinstance(ask(recovered, 4000), Authority)


def test_restore_does_not_turn_a_pending_future_disarm_into_an_observed_revocation() -> None:
    health = Health()
    instance = book(health)
    instance.ingest(sheet(1, 0, entry(minutes=60)), now_exch_ms=0)
    instance.ingest(sheet(2, 2000, disarm=True), now_exch_ms=0)
    saved = instance.snapshot()
    recovered = ArmingBook.restore(
        saved,
        catalogue={"lin_fast", "lin_bar"},
        fast_lineages={"lin_fast"},
        params=ArmingParams(3600),
        limits=limits(),
        health=health,
        now_exch_ms=1000,
    )
    assert saved.forced_disarm_ms is None
    assert isinstance(ask(recovered, 1000), Authority)
    assert ask(recovered, 2000) == NotCovered(CoverageMiss.DISARM_ALL)


def test_restore_refuses_invalid_saved_fields_instead_of_guessing_a_recovery() -> None:
    saved = ArmingBookSnapshot((), None, None)
    with pytest.raises(ValueError, match="saved FAST"):
        ArmingBook.restore(
            replace(saved, fast_block_until_ms=-1),
            catalogue={"lin_fast"},
            fast_lineages={"lin_fast"},
            params=ArmingParams(3600),
            limits=limits(),
            health=Health(),
            now_exch_ms=0,
        )


def test_unknown_lineage_and_clock_validation_are_not_default_permissions() -> None:
    instance = book(Health())
    assert ask(instance, 0, lineage="lin_missing") == NotCovered(CoverageMiss.UNKNOWN_LINEAGE)
    with pytest.raises(ValueError, match="exchange time"):
        ask(instance, now=True)
    with pytest.raises(ValueError, match="positive"):
        limits(max_sheet_ids=0)
