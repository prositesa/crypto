"""BT20a: shadow thinning, the shadow governor and the shadow caps (LE9) as a pure L0 kernel.

BT20b hardening: ``GovernorVerdict`` and ``ThinResult`` revalidate themselves, the unreachable
outcome guard of ``ShadowObservation`` has a forged-record control, and ``admit_studies`` names its
count ``active_including_new``. The mutation tests at the end recompile ONE real function or
method of the module from its source text with one textual change
(tests/hardening/h2/mutants.py: a missing or ambiguous anchor is ``MutantNotAppliedError``, never a
pass) and install it for that test only. Each named check first passes on the real product, then
must fail with an AssertionError on the mutant.
"""

import inspect
import time
from collections.abc import Callable
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from functools import partial
from types import ModuleType
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.hardening.h2.mutants import assert_bites, install
from trader_domain import shadow_thinning
from trader_domain.shadow_thinning import (
    HARD_MAX_VARIANTS,
    HOUR_MS,
    MAX_EXCHANGE_MS,
    PLAN_TWIN_MULTIPLIERS,
    CapDecision,
    GovernorDecision,
    GovernorReason,
    GovernorVerdict,
    ShadowInstance,
    ShadowObservation,
    ShadowOutcome,
    ThinResult,
    admit_studies,
    admit_variants,
    exchange_hour,
    governor_decision,
    plan_twin_multipliers,
    thin,
)

T0 = 1_700_000_000_000 - (1_700_000_000_000 % HOUR_MS)  # the start of an exchange-clock hour
PLAN_PAUSE_MS = 50  # learn.shadow.pause_loop_lag_ms, plan value (key unregistered)
PLAN_MAX_VARIANTS = 4  # learn.shadow.max_variants
PLAN_MAX_STUDIES = 6  # learn.shadow.max_studies


def obs(
    ms: int,
    *,
    lineage: str = "lin_A",
    cluster: str = "clu_1",
    symbol: str = "BTCUSDT",
    net_r: str = "0.5",
    instance: ShadowInstance = ShadowInstance.SH_2,
) -> ShadowObservation:
    return ShadowObservation(
        lineage_ref=lineage,
        instance=instance,
        cluster_ref=cluster,
        symbol=symbol,
        trigger_exchange_ms=ms,
        net_r=Decimal(net_r),
    )


# --- the record --------------------------------------------------------------------------------


def test_instances_are_the_closed_set_sh1_to_sh5() -> None:
    assert [member.value for member in ShadowInstance] == ["SH_1", "SH_2", "SH_3", "SH_4", "SH_5"]


def test_outcome_label_is_fixed_hypothetical_and_cannot_be_given() -> None:
    record = obs(T0)
    assert record.outcome is ShadowOutcome.HYPOTHETICAL
    assert [member.value for member in ShadowOutcome] == ["HYPOTHETICAL"]
    with pytest.raises(TypeError):
        ShadowObservation(  # type: ignore[call-arg]
            lineage_ref="lin_A",
            instance=ShadowInstance.SH_1,
            cluster_ref="clu_1",
            symbol="BTCUSDT",
            trigger_exchange_ms=T0,
            net_r=Decimal(1),
            outcome=ShadowOutcome.HYPOTHETICAL,
        )
    with pytest.raises(FrozenInstanceError):
        record.outcome = ShadowOutcome.HYPOTHETICAL  # type: ignore[misc]
    assert record.canonical_mapping()["outcome"] == "HYPOTHETICAL"


def test_record_has_no_balance_usd_or_order_field() -> None:
    names = {item.name for item in fields(ShadowObservation)}
    assert names == {
        "lineage_ref",
        "instance",
        "cluster_ref",
        "symbol",
        "trigger_exchange_ms",
        "net_r",
        "outcome",
    }
    for forbidden in ("balance", "usd", "order", "equity", "amount", "qty"):
        assert not any(forbidden in name for name in names)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"trigger_exchange_ms": MAX_EXCHANGE_MS + 1}, "trigger_exchange_ms"),
        ({"trigger_exchange_ms": -1}, "trigger_exchange_ms"),
        ({"trigger_exchange_ms": True}, "trigger_exchange_ms"),
        ({"trigger_exchange_ms": 1_700_000_000_000_000}, "trigger_exchange_ms"),
        ({"net_r": Decimal("NaN")}, "net_r"),
        ({"net_r": Decimal("Infinity")}, "net_r"),
        ({"net_r": 0.5}, "net_r"),
        ({"net_r": 1}, "net_r"),
        ({"lineage_ref": ""}, "lineage_ref"),
        ({"lineage_ref": "a b"}, "lineage_ref"),
        ({"cluster_ref": "x" * 129}, "cluster_ref"),
        ({"symbol": "BTC" + chr(0xE9)}, "symbol"),
        ({"instance": "SH_1"}, "instance"),
    ],
)
def test_record_refuses_invalid_fields(change: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        replace(obs(T0), **change)


def test_record_accepts_bounds() -> None:
    assert obs(0).trigger_exchange_ms == 0
    assert obs(MAX_EXCHANGE_MS).trigger_exchange_ms == MAX_EXCHANGE_MS
    assert obs(T0, lineage="x" * 128).lineage_ref == "x" * 128


# --- the hour bucket ---------------------------------------------------------------------------


def test_hour_boundary_at_3_599_999_and_3_600_000() -> None:
    assert HOUR_MS == 3_600_000
    assert exchange_hour(0) == 0
    assert exchange_hour(3_599_999) == 0
    assert exchange_hour(3_600_000) == 1
    same = thin((obs(0), obs(3_599_999)))
    assert len(same.kept) == 1
    assert same.thinned_out == 1
    split = thin((obs(3_599_999), obs(3_600_000)))
    assert len(split.kept) == 2
    assert split.thinned_out == 0


def test_hour_bucket_follows_the_exchange_clock_not_the_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Two observations an exchange hour apart stay separate; the host clock is frozen and unread.
    monkeypatch.setattr(time, "time", lambda: 0.0)
    monkeypatch.setattr(time, "time_ns", lambda: 0)
    result = thin((obs(T0), obs(T0 + HOUR_MS), obs(T0 + 2 * HOUR_MS + 5)))
    assert [exchange_hour(item.trigger_exchange_ms) for item in result.kept] == [
        T0 // HOUR_MS,
        T0 // HOUR_MS + 1,
        T0 // HOUR_MS + 2,
    ]
    assert result.thinned_out == 0


def test_exchange_hour_refuses_out_of_bound_values() -> None:
    for bad in (-1, MAX_EXCHANGE_MS + 1, True, Decimal(5)):
        with pytest.raises(ValueError, match="trigger_exchange_ms"):
            exchange_hour(bad)  # type: ignore[arg-type]


# --- thinning ----------------------------------------------------------------------------------


def test_thinning_keeps_one_per_group_earliest_trigger_and_all_raw() -> None:
    late, early, mid = obs(T0 + 900, net_r="3"), obs(T0 + 10, net_r="-1"), obs(T0 + 500)
    result = thin((late, early, mid))
    assert result.kept == (early,)
    assert set(result.raw) == {late, early, mid}
    assert len(result.raw) == 3
    assert result.thinned_out == 2


def test_tie_break_on_equal_trigger_is_canonical_bytes() -> None:
    # Same trigger: canonical bytes decide; "BTCUSDT" sorts before "ETHUSDT" inside equal prefixes.
    eth, btc = obs(T0, symbol="ETHUSDT"), obs(T0, symbol="BTCUSDT")
    assert thin((eth, btc)).kept == (btc,)
    assert thin((btc, eth)).kept == (btc,)
    # Equal canonical bytes (1.5 and 1.50) fall to the exact text: "1.5" < "1.50".
    short, long_ = obs(T0, net_r="1.5"), obs(T0, net_r="1.50")
    assert str(thin((long_, short)).kept[0].net_r) == "1.5"
    assert str(thin((short, long_)).kept[0].net_r) == "1.5"


def test_distinct_lineages_and_clusters_are_never_merged() -> None:
    items = (
        obs(T0, lineage="lin_A", cluster="clu_1"),
        obs(T0 + 1, lineage="lin_B", cluster="clu_1"),
        obs(T0 + 2, lineage="lin_A", cluster="clu_2"),
        obs(T0 + 3, lineage="lin_B", cluster="clu_2"),
    )
    result = thin(items)
    assert set(result.kept) == set(items)
    assert result.thinned_out == 0


def test_symbol_and_instance_do_not_split_a_group() -> None:
    # The plan's key is (lineage, cluster, hour) only.
    first = obs(T0, symbol="BTCUSDT", instance=ShadowInstance.SH_1)
    second = obs(T0 + 1, symbol="ETHUSDT", instance=ShadowInstance.SH_5)
    assert thin((second, first)).kept == (first,)


def test_empty_input_gives_an_empty_result() -> None:
    assert thin(()) == ThinResult(kept=(), raw=(), thinned_out=0)


def test_thin_refuses_non_observation_input() -> None:
    with pytest.raises(ValueError, match="ShadowObservation"):
        thin((obs(T0), "x"))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="tuple or list"):
        thin(iter((obs(T0),)))  # type: ignore[arg-type]


def test_thin_result_refuses_inconsistent_counts_and_duplicate_groups() -> None:
    one = obs(T0)
    with pytest.raises(ValueError, match="thinned_out"):
        ThinResult(kept=(one,), raw=(one,), thinned_out=1)
    with pytest.raises(ValueError, match="more than one"):
        ThinResult(kept=(one, obs(T0 + 1)), raw=(one, obs(T0 + 1)), thinned_out=0)


_OBSERVATIONS = st.lists(
    st.builds(
        obs,
        st.integers(min_value=T0, max_value=T0 + 3 * HOUR_MS),
        lineage=st.sampled_from(["lin_A", "lin_B"]),
        cluster=st.sampled_from(["clu_1", "clu_2"]),
        symbol=st.sampled_from(["BTCUSDT", "ETHUSDT"]),
        net_r=st.sampled_from(["-1", "0", "0.5", "0.50", "2"]),
        instance=st.sampled_from(list(ShadowInstance)),
    ),
    max_size=30,
)


@given(items=_OBSERVATIONS, data=st.data())
def test_thinning_is_permutation_invariant_and_deterministic(
    items: list[ShadowObservation], data: st.DataObject
) -> None:
    permuted = data.draw(st.permutations(items))
    first, second = thin(tuple(items)), thin(tuple(permuted))
    assert first == second
    assert [str(item.net_r) for item in first.kept] == [str(item.net_r) for item in second.kept]
    assert first == thin(tuple(items))
    groups = {item.thinning_key() for item in items}
    assert len(first.kept) == len(groups)
    assert first.thinned_out == len(items) - len(groups)
    assert sorted(map(repr, first.raw)) == sorted(map(repr, items))
    for kept in first.kept:
        members = [item for item in items if item.thinning_key() == kept.thinning_key()]
        assert kept.trigger_exchange_ms == min(item.trigger_exchange_ms for item in members)


# --- the governor ------------------------------------------------------------------------------


def test_governor_boundary_is_strictly_above_the_threshold() -> None:
    run = GovernorVerdict(GovernorDecision.RUN, GovernorReason.WITHIN_LIMIT)
    pause = GovernorVerdict(GovernorDecision.PAUSE, GovernorReason.LAG_ABOVE_LIMIT)
    assert governor_decision(0, PLAN_PAUSE_MS) == run
    assert governor_decision(49, PLAN_PAUSE_MS) == run
    assert governor_decision(50, PLAN_PAUSE_MS) == run
    assert governor_decision(Decimal("50.000"), PLAN_PAUSE_MS) == run
    assert governor_decision(Decimal("50.001"), PLAN_PAUSE_MS) == pause
    assert governor_decision(51, PLAN_PAUSE_MS) == pause


def test_governor_pauses_when_not_measured() -> None:
    assert governor_decision(None, PLAN_PAUSE_MS) == GovernorVerdict(
        GovernorDecision.PAUSE, GovernorReason.NOT_MEASURED
    )


@pytest.mark.parametrize(
    ("lag", "threshold"),
    [
        (50.0, 50),
        (True, 50),
        (-1, 50),
        (Decimal("NaN"), 50),
        (Decimal(-1), 50),
        (10, 0),
        (10, True),
        (10, Decimal(50)),
        (10, None),
    ],
)
def test_governor_refuses_invalid_inputs(lag: object, threshold: object) -> None:
    with pytest.raises(ValueError, match=r"loop_lag_p99_ms|pause_threshold_ms"):
        governor_decision(lag, threshold)  # type: ignore[arg-type]


# --- the caps ----------------------------------------------------------------------------------


def test_variant_cap_at_the_limit_and_limit_plus_one() -> None:
    assert admit_variants(0, PLAN_MAX_VARIANTS) is CapDecision.ADMIT
    assert admit_variants(PLAN_MAX_VARIANTS, PLAN_MAX_VARIANTS) is CapDecision.ADMIT
    assert admit_variants(PLAN_MAX_VARIANTS + 1, PLAN_MAX_VARIANTS) is CapDecision.REFUSE
    assert admit_variants(HARD_MAX_VARIANTS, HARD_MAX_VARIANTS) is CapDecision.ADMIT
    assert admit_variants(HARD_MAX_VARIANTS + 1, HARD_MAX_VARIANTS) is CapDecision.REFUSE


def test_variant_cap_refuses_a_cap_above_the_c12_maximum() -> None:
    assert HARD_MAX_VARIANTS == 8
    for bad in (0, HARD_MAX_VARIANTS + 1, True):
        with pytest.raises(ValueError, match="max_variants"):
            admit_variants(1, bad)
    with pytest.raises(ValueError, match="requested"):
        admit_variants(-1, PLAN_MAX_VARIANTS)


def test_study_cap_at_the_limit_and_limit_plus_one() -> None:
    assert admit_studies(PLAN_MAX_STUDIES, PLAN_MAX_STUDIES) is CapDecision.ADMIT
    assert admit_studies(PLAN_MAX_STUDIES + 1, PLAN_MAX_STUDIES) is CapDecision.REFUSE
    assert admit_studies(1, 1) is CapDecision.ADMIT
    assert admit_studies(2, 1) is CapDecision.REFUSE
    for bad in (0, True, shadow_thinning.MAX_STUDIES_BOUND + 1):
        with pytest.raises(ValueError, match="max_studies"):
            admit_studies(1, bad)
    with pytest.raises(ValueError, match="active_including_new"):
        admit_studies(active_including_new=False, max_studies=PLAN_MAX_STUDIES)


# --- SH-4 plan twins ---------------------------------------------------------------------------


def test_plan_twin_multipliers_are_the_four_sh4_pairs() -> None:
    expected = (
        (Decimal("0.8"), Decimal("0.8")),
        (Decimal("0.8"), Decimal("1.25")),
        (Decimal("1.2"), Decimal("0.8")),
        (Decimal("1.2"), Decimal("1.25")),
    )
    assert expected == PLAN_TWIN_MULTIPLIERS
    assert plan_twin_multipliers(4) == PLAN_TWIN_MULTIPLIERS
    assert plan_twin_multipliers(0) == ()
    assert plan_twin_multipliers(2) == PLAN_TWIN_MULTIPLIERS[:2]
    for bad in (5, -1, True):
        with pytest.raises(ValueError, match="count"):
            plan_twin_multipliers(bad)


# --- BT20b: checks that run the product on concrete inputs (reused by the mutants) -------------

_GOVERNOR_PAIRS: Final = (
    (GovernorDecision.RUN, GovernorReason.WITHIN_LIMIT),
    (GovernorDecision.PAUSE, GovernorReason.LAG_ABOVE_LIMIT),
    (GovernorDecision.PAUSE, GovernorReason.NOT_MEASURED),
)


def _refused(call: Callable[[], object], text: str) -> bool:
    try:
        call()
    except ValueError as caught:
        return text in str(caught)
    return False


def _verdict(decision: Any, reason: Any) -> GovernorVerdict:
    return GovernorVerdict(decision, reason)


def check_governor_verdict_refuses_raw_strings() -> None:
    """A raw string equal to a member is refused for the decision and for the reason."""
    run = _verdict(GovernorDecision.RUN, GovernorReason.WITHIN_LIMIT)
    assert run.decision is GovernorDecision.RUN
    assert run.reason is GovernorReason.WITHIN_LIMIT
    # Equal by value: only the exact type tells them apart, and the pair itself is allowed.
    raw_run: Any = "RUN"
    raw_within: Any = "WITHIN_LIMIT"
    assert raw_run == GovernorDecision.RUN
    assert raw_within == GovernorReason.WITHIN_LIMIT
    raw_decision = partial(_verdict, raw_run, GovernorReason.WITHIN_LIMIT)
    assert _refused(raw_decision, "decision must be a GovernorDecision")
    raw_reason = partial(_verdict, GovernorDecision.RUN, raw_within)
    assert _refused(raw_reason, "reason must be a GovernorReason")


def check_governor_verdict_reason_belongs_to_its_decision() -> None:
    """Only RUN/WITHIN_LIMIT, PAUSE/LAG_ABOVE_LIMIT and PAUSE/NOT_MEASURED are records."""
    for decision in GovernorDecision:
        for reason in GovernorReason:
            build = partial(_verdict, decision, reason)
            if (decision, reason) in _GOVERNOR_PAIRS:
                assert build().reason is reason
            else:
                assert _refused(build, "does not belong to its decision"), (decision, reason)


def check_thin_result_refuses_a_raw_group_without_a_kept_member() -> None:
    lin_a, lin_b = obs(T0), obs(T0, lineage="lin_B")
    both = ThinResult(kept=(lin_a, lin_b), raw=(lin_a, lin_b), thinned_out=0)
    assert both.kept == (lin_a, lin_b)
    # raw holds two groups and kept covers one: the count rule and the one-per-group rule hold,
    # kept is in raw and is its group's minimum, so only the group rule refuses it.
    missing = partial(ThinResult, kept=(lin_a,), raw=(lin_a, lin_b), thinned_out=1)
    assert _refused(missing, "the kept groups must equal the raw groups")


def check_thin_result_refuses_a_kept_observation_not_in_raw() -> None:
    seen = obs(T0 + 5, net_r="1.5")
    assert ThinResult(kept=(seen,), raw=(seen,), thinned_out=0).kept == (seen,)
    # Same group, never observed.
    foreign = obs(T0, net_r="1.5")
    assert foreign.thinning_key() == seen.thinning_key()
    unseen = partial(ThinResult, kept=(foreign,), raw=(seen,), thinned_out=0)
    assert _refused(unseen, "every kept observation must be in raw")
    # 1.50 equals 1.5 as a Decimal, so the two records compare equal; the exact text differs.
    longer = obs(T0 + 5, net_r="1.50")
    assert longer == seen
    respelled = partial(ThinResult, kept=(longer,), raw=(seen,), thinned_out=0)
    assert _refused(respelled, "every kept observation must be in raw")


def check_thin_result_refuses_a_kept_observation_that_is_not_its_group_minimum() -> None:
    early, late = obs(T0 + 1), obs(T0 + 2)
    assert ThinResult(kept=(early,), raw=(early, late), thinned_out=1).kept == (early,)
    later = partial(ThinResult, kept=(late,), raw=(early, late), thinned_out=1)
    assert _refused(later, "the minimum of its group")
    # Equal trigger: the canonical bytes decide (BTCUSDT before ETHUSDT).
    btc, eth = obs(T0, symbol="BTCUSDT"), obs(T0, symbol="ETHUSDT")
    by_bytes = partial(ThinResult, kept=(eth,), raw=(btc, eth), thinned_out=1)
    assert _refused(by_bytes, "the minimum of its group")
    # Equal canonical bytes: the exact text decides ("1.5" before "1.50").
    short, long_ = obs(T0, net_r="1.5"), obs(T0, net_r="1.50")
    by_text = partial(ThinResult, kept=(long_,), raw=(short, long_), thinned_out=1)
    assert _refused(by_text, "the minimum of its group")


def check_observation_refuses_a_forged_outcome() -> None:
    """``outcome`` forged on a built record with object.__setattr__ is refused on revalidation."""
    healthy = obs(T0)
    ShadowObservation.__post_init__(healthy)  # the unforged record revalidates cleanly
    for forged_value in ("HYPOTHETICAL", "REALISED"):
        forged = obs(T0)
        object.__setattr__(forged, "outcome", forged_value)
        assert forged.outcome == forged_value
        revalidate = partial(ShadowObservation.__post_init__, forged)
        assert _refused(revalidate, "outcome must be HYPOTHETICAL"), forged_value


def check_study_cap_counts_the_new_study() -> None:
    """6 studies running with a cap of 6: the 7th is refused; 5 running: the 6th is admitted."""
    six_running, five_running = 6, 5
    seventh = shadow_thinning.admit_studies(
        active_including_new=six_running + 1, max_studies=PLAN_MAX_STUDIES
    )
    assert seventh is CapDecision.REFUSE
    sixth = shadow_thinning.admit_studies(
        active_including_new=five_running + 1, max_studies=PLAN_MAX_STUDIES
    )
    assert sixth is CapDecision.ADMIT


_CHECKS: Final = (
    check_governor_verdict_refuses_raw_strings,
    check_governor_verdict_reason_belongs_to_its_decision,
    check_thin_result_refuses_a_raw_group_without_a_kept_member,
    check_thin_result_refuses_a_kept_observation_not_in_raw,
    check_thin_result_refuses_a_kept_observation_that_is_not_its_group_minimum,
    check_observation_refuses_a_forged_outcome,
    check_study_cap_counts_the_new_study,
)


@pytest.mark.parametrize("check", _CHECKS, ids=[check.__name__ for check in _CHECKS])
def test_check_holds_on_the_product(check: Callable[[], None]) -> None:
    check()


def test_governor_decision_builds_only_allowed_pairs() -> None:
    lags: tuple[int | Decimal | None, ...] = (None, 0, 50, Decimal("50.001"), 51)
    for lag in lags:
        verdict = governor_decision(lag, PLAN_PAUSE_MS)
        assert type(verdict.decision) is GovernorDecision
        assert type(verdict.reason) is GovernorReason
        assert (verdict.decision, verdict.reason) in _GOVERNOR_PAIRS


def test_governor_verdict_refuses_a_forged_pair_on_revalidation() -> None:
    forged = governor_decision(10, PLAN_PAUSE_MS)
    GovernorVerdict.__post_init__(forged)  # the unforged verdict revalidates cleanly
    object.__setattr__(forged, "reason", GovernorReason.LAG_ABOVE_LIMIT)
    with pytest.raises(ValueError, match="does not belong to its decision"):
        GovernorVerdict.__post_init__(forged)
    with pytest.raises(ValueError, match="does not belong to its decision"):
        GovernorVerdict(GovernorDecision.PAUSE, GovernorReason.WITHIN_LIMIT)


def test_thin_result_refuses_a_kept_group_absent_from_raw() -> None:
    lin_a, lin_a_later, lin_b = obs(T0), obs(T0 + 1), obs(T0, lineage="lin_B")
    with pytest.raises(ValueError, match="the kept groups must equal the raw groups"):
        ThinResult(kept=(lin_b,), raw=(lin_a, lin_a_later), thinned_out=1)


def test_study_cap_parameter_names_the_convention() -> None:
    names = list(inspect.signature(shadow_thinning.admit_studies).parameters)
    assert names == ["active_including_new", "max_studies"]


# --- BT20b mutations ---------------------------------------------------------------------------

_MUTANTS: Final = [
    pytest.param(
        GovernorVerdict,
        "__post_init__",
        "if type(self.decision) is not GovernorDecision:",
        "if False:",
        check_governor_verdict_refuses_raw_strings,
        id="governor-raw-decision-accepted",
    ),
    pytest.param(
        GovernorVerdict,
        "__post_init__",
        "if type(self.reason) is not GovernorReason:",
        "if False:",
        check_governor_verdict_refuses_raw_strings,
        id="governor-raw-reason-accepted",
    ),
    pytest.param(
        GovernorVerdict,
        "__post_init__",
        "if allowed is None or self.reason not in allowed:",
        "if False:",
        check_governor_verdict_reason_belongs_to_its_decision,
        id="governor-foreign-reason-accepted",
    ),
    pytest.param(
        ThinResult,
        "__post_init__",
        "if set(keys) != set(minimum):",
        "if False:",
        check_thin_result_refuses_a_raw_group_without_a_kept_member,
        id="thin-result-raw-group-without-kept",
    ),
    pytest.param(
        ThinResult,
        "__post_init__",
        "if any(full not in raw_keys for full in kept_keys):",
        "if False:",
        check_thin_result_refuses_a_kept_observation_not_in_raw,
        id="thin-result-kept-not-in-raw",
    ),
    pytest.param(
        ThinResult,
        "__post_init__",
        "if any(full[3:] != minimum[full[:3]] for full in kept_keys):",
        "if False:",
        check_thin_result_refuses_a_kept_observation_that_is_not_its_group_minimum,
        id="thin-result-kept-not-group-minimum",
    ),
    pytest.param(
        ShadowObservation,
        "__post_init__",
        "if self.outcome is not ShadowOutcome.HYPOTHETICAL:",
        "if False:",
        check_observation_refuses_a_forged_outcome,
        id="outcome-guard-removed",
    ),
    pytest.param(
        shadow_thinning,
        "admit_studies",
        "active_including_new <= max_studies",
        "active_including_new <= max_studies + 1",
        check_study_cap_counts_the_new_study,
        id="study-cap-admits-one-too-many",
    ),
    pytest.param(
        shadow_thinning,
        "admit_studies",
        "active_including_new <= max_studies",
        "active_including_new < max_studies",
        check_study_cap_counts_the_new_study,
        id="study-cap-refuses-the-last-slot",
    ),
]


@pytest.mark.parametrize(("owner", "name", "old", "new", "check"), _MUTANTS)
def test_mutant_is_caught(
    monkeypatch: pytest.MonkeyPatch,
    owner: type | ModuleType,
    name: str,
    old: str,
    new: str,
    check: Callable[[], None],
) -> None:
    check()
    install(monkeypatch, owner, name, old, new)
    assert_bites(check)
