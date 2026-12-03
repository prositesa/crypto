"""BT7 exact chronological boundaries, purging/embargo and complete CPCV paths."""

from typing import Any

import pytest
from pydantic import ValidationError

from trader_domain.clock import NS_PER_S
from trader_domain.lab_spec import TimeWindow
from trader_domain.lab_splits import (
    DAY_NS,
    CpcvDesign,
    CpcvSpec,
    LabelInterval,
    WalkForwardSpec,
    WfClass,
    cpcv_design,
    cpcv_splits,
    locked_partition,
    split_observations,
    walk_forward_windows,
    wf_template,
)


def _window(start: int, end: int) -> TimeWindow:
    return TimeWindow(start_ns=start * NS_PER_S, end_ns=end * NS_PER_S)


def _label(name: str, entry: int, exit_at: int) -> LabelInterval:
    return LabelInterval(
        observation_ref=name, entry_ns=entry * NS_PER_S, exit_ns=exit_at * NS_PER_S
    )


def _policy(hold: int = 5) -> CpcvSpec:
    return CpcvSpec(
        groups=10, test_groups=2, min_groups=6, max_hold_ns=hold * NS_PER_S, feature_lookback_ns=0
    )


@pytest.mark.parametrize(
    ("kind", "train", "test", "step", "minimum"),
    [
        (WfClass.A, 90, 30, 30, 8),
        (WfClass.B, 180, 30, 30, 8),
        (WfClass.C, 365, 90, 90, 6),
        (WfClass.D, 730, 180, 180, 5),
    ],
)
def test_wf_templates_match_planned_table_without_config_activation(
    kind: WfClass,
    train: int,
    test: int,
    step: int,
    minimum: int,
) -> None:
    spec = wf_template(kind)
    assert (spec.train_ns, spec.test_ns, spec.step_ns) == tuple(
        x * DAY_NS for x in (train, test, step)
    )
    assert spec.min_folds == minimum
    assert (spec.min_train_trades, spec.min_test_trades) == (100, 20)
    assert spec.mode == ("ANCHORED" if kind is WfClass.D else "ROLLING")


def test_wf_fold_boundaries_and_anchored_growth_do_not_peek_into_test() -> None:
    window = TimeWindow(start_ns=123, end_ns=123 + 360 * DAY_NS)
    folds = walk_forward_windows(window, wf_template(WfClass.A))
    assert len(folds) == 9
    assert folds[0].train == TimeWindow(start_ns=123, end_ns=123 + 90 * DAY_NS)
    assert folds[0].test == TimeWindow(start_ns=123 + 90 * DAY_NS, end_ns=123 + 120 * DAY_NS)
    assert folds[-1].train.start_ns == 123 + 240 * DAY_NS
    assert folds[-1].test.end_ns == window.end_ns
    anchored = walk_forward_windows(
        TimeWindow(start_ns=0, end_ns=1270 * DAY_NS), wf_template(WfClass.D)
    )
    assert len(anchored) == 3
    assert all(
        fold.train.start_ns == 0 and fold.train.end_ns == fold.test.start_ns for fold in anchored
    )
    assert anchored[-1].test.start_ns == 1090 * DAY_NS
    # Three observed folds remain below the requested minimum; no passing gate flag is invented.
    assert len(anchored) < wf_template(WfClass.D).min_folds


def test_locked_tail_uses_actual_coverage_and_no_padding_for_short_history() -> None:
    window = TimeWindow(start_ns=0, end_ns=1000 * DAY_NS)
    for kind, days in ((WfClass.A, 150), (WfClass.B, 150), (WfClass.C, 180), (WfClass.D, 365)):
        value = locked_partition(window, kind)
        assert value.locked_test.start_ns == (1000 - days) * DAY_NS
        assert value.dev is not None
        assert value.dev.end_ns == value.locked_test.start_ns
        assert value.full_locked_history is True
    short = locked_partition(TimeWindow(start_ns=0, end_ns=60 * DAY_NS), WfClass.A)
    assert short.dev is None
    assert short.full_locked_history is False
    assert short.required_locked_ns == 90 * DAY_NS
    object.__setattr__(short, "full_locked_history", True)
    with pytest.raises(ValidationError, match="sufficiency"):
        type(short).model_validate(short)


def test_exact_purge_equality_and_half_open_embargo_have_disjoint_sets() -> None:
    rows = (
        _label("before", 84, 84),
        _label("touch", 85, 85),
        _label("test-start", 100, 101),
        _label("test-last", 199, 199),
        _label("embargo-start", 200, 200),
        _label("embargo-last", 209, 209),
        _label("embargo-end", 210, 210),
        _label("outside", 300, 301),
    )
    value = split_observations(
        rows, (_window(100, 200),), train_window=_window(0, 250), embargo_ns=10 * NS_PER_S
    )
    assert value.train == (0, 6)
    assert value.test == (2, 3)
    assert value.purged == (1,)
    assert value.embargoed == (4, 5)
    assert value.outside == (7,)
    assert set(
        sum((value.train, value.test, value.purged, value.embargoed, value.outside), ())
    ) == set(range(8))


def test_cpcv_45_folds_nine_paths_bind_every_out_of_sample_prediction_once() -> None:
    design = cpcv_design(_window(0, 1000), _policy())
    assert design.status == "AVAILABLE"
    assert len(design.test_combinations) == 45
    assert len(design.paths) == 9
    assert len(design.groups) == 10
    assert design.embargo_ns == 10 * NS_PER_S
    pairs = [(fold, group) for path in design.paths for group, fold in enumerate(path)]
    assert len(pairs) == len(set(pairs)) == 90
    assert set(pairs) == {
        (fold, group) for fold, groups in enumerate(design.test_combinations) for group in groups
    }
    assert all(group in design.test_combinations[fold] for fold, group in pairs)
    assert CpcvDesign.from_bytes(design.canonical_bytes()) == design


def test_cpcv_splits_apply_buffer_and_embargo_across_all_test_groups() -> None:
    design = cpcv_design(_window(0, 1000), _policy())
    rows = (
        _label("past", 180, 184),
        _label("touch", 180, 185),
        _label("test", 200, 201),
        _label("embargo", 400, 401),
        _label("safe", 410, 411),
    )
    values = cpcv_splits(rows, design)
    number = design.test_combinations.index((2, 3))
    assert values[number].train == (0, 4)
    assert values[number].purged == (1,)
    assert values[number].test == (2,)
    assert values[number].embargoed == (3,)
    with pytest.raises(ValueError, match="maximum hold"):
        cpcv_splits((_label("too-long", 1, 7),), design)
    with pytest.raises(ValueError, match="exact design window"):
        cpcv_splits((_label("outside", 1000, 1001),), design)


def test_cpcv_fallback_is_floor_window_over_three_h_or_not_applicable() -> None:
    six = cpcv_design(_window(0, 1000), _policy(50))
    assert six.status == "AVAILABLE"
    assert len(six.groups) == 6
    assert len(six.test_combinations) == 15
    assert len(six.paths) == 5
    five = cpcv_design(_window(0, 1000), _policy(60))
    assert five.status == "NOT_APPLICABLE"
    assert five.groups == ()
    assert five.paths == ()
    assert cpcv_splits((), five) == ()
    with pytest.raises(ValidationError, match="applicability"):
        CpcvDesign.model_validate(five.model_copy(update={"status": "AVAILABLE"}))


def test_design_revalidates_tampered_paths_embargo_window_and_native_fields() -> None:
    good = cpcv_design(_window(0, 1000), _policy())
    for change in (
        {"embargo_ns": 0},
        {"paths": good.paths[:-1]},
        {"test_combinations": good.test_combinations[:-1]},
        {"groups": good.groups[:-1]},
    ):
        with pytest.raises(ValidationError):
            cpcv_splits((), good.model_copy(update=change))
    for field, bad in (("groups", True), ("max_hold_ns", 5.0), ("feature_lookback_ns", "0")):
        corrupt = _policy().model_copy(update={field: bad})
        with pytest.raises(ValidationError):
            cpcv_design(_window(0, 1000), corrupt)


@pytest.mark.parametrize("bad", [True, 1.0, "1", -1])
def test_durations_do_not_coerce_native_corruption(bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        split_observations((), (_window(100, 200),), train_window=None, embargo_ns=bad)


def test_duplicate_labels_overlapping_windows_and_combinatorial_explosion_are_refused() -> None:
    row = _label("duplicate", 1, 2)
    with pytest.raises(ValueError, match="identities"):
        split_observations((row, row), (_window(100, 200),), train_window=None, embargo_ns=0)
    with pytest.raises(ValueError, match="disjoint"):
        split_observations(
            (), (_window(100, 200), _window(150, 250)), train_window=None, embargo_ns=0
        )
    with pytest.raises(ValueError, match="allocation"):
        cpcv_design(
            _window(0, 1000),
            CpcvSpec(groups=30, test_groups=15, min_groups=6, max_hold_ns=0, feature_lookback_ns=0),
        )
    policy = WalkForwardSpec(
        class_id=WfClass.A,
        mode="ROLLING",
        train_ns=1,
        test_ns=1,
        step_ns=1,
        min_folds=1,
        min_train_trades=1,
        min_test_trades=1,
    )
    with pytest.raises(ValueError, match="allocation"):
        walk_forward_windows(TimeWindow(start_ns=0, end_ns=10005), policy)
