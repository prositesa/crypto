"""BT7 chronological partitions, purged walk-forward and CPCV plans (pure L0).

P12 PLAN4.5/BT7: entry < b1 and exit+15s >= b0 is purged; CPCV also embargoes
entries in [b1,b1+h). Required caller policies describe human-owned method inputs,
not active config or gate authority. Unknown trade lifetimes are never zero-filled.
CPCV paths assign each (fold,test-group) prediction once, in a fixed order independent
of returns. Paths share data/models and are not independent statistical experiments.
"""

from enum import StrEnum
from itertools import combinations, pairwise
from math import comb
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.clock import NS_PER_S
from trader_domain.lab_spec import TimeWindow
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref

DAY_NS = 86_400 * NS_PER_S
PURGE_BUFFER_NS = 15 * NS_PER_S
MAX_GROUPS = 64
MAX_FOLDS = 10_000
MAX_OBSERVATIONS = 1_000_000
PERCENT_DIVISOR = 100
LOCKED_PERCENT = 15


def _contains(window: TimeWindow, timestamp_ns: int) -> bool:
    return window.start_ns <= timestamp_ns < window.end_ns


class LabelInterval(LabModel):
    observation_ref: Ref
    entry_ns: Nanoseconds
    exit_ns: Nanoseconds

    @model_validator(mode="after")
    def _lifetime(self) -> Self:
        if self.exit_ns < self.entry_ns:
            raise ValueError("labelled exit cannot precede its entry")
        return self


class WfClass(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class WalkForwardSpec(LabModel):
    """Explicit method inputs; templates below do not register or activate config."""

    class_id: WfClass
    mode: Literal["ROLLING", "ANCHORED"]
    train_ns: Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]
    test_ns: Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]
    step_ns: Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]
    min_folds: Annotated[StrictInt, Field(gt=0, le=MAX_FOLDS)]
    min_train_trades: Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]
    min_test_trades: Annotated[StrictInt, Field(gt=0, le=INT64_MAX)]


def wf_template(kind: WfClass) -> WalkForwardSpec:
    """The planned A-D table as data, not proof of coverage or a registered config row."""
    if type(kind) is not WfClass:
        raise TypeError("walk-forward class is a native closed enum")
    train, test, step, minimum = {
        WfClass.A: (90, 30, 30, 8),
        WfClass.B: (180, 30, 30, 8),
        WfClass.C: (365, 90, 90, 6),
        WfClass.D: (730, 180, 180, 5),
    }[kind]
    return WalkForwardSpec(
        class_id=kind,
        mode="ANCHORED" if kind is WfClass.D else "ROLLING",
        train_ns=train * DAY_NS,
        test_ns=test * DAY_NS,
        step_ns=step * DAY_NS,
        min_folds=minimum,
        min_train_trades=100,
        min_test_trades=20,
    )


class DataPartition(LabModel):
    window: TimeWindow
    dev: TimeWindow | None
    locked_test: TimeWindow
    required_locked_ns: Annotated[Nanoseconds, Field(gt=0)]
    full_locked_history: StrictBool

    @model_validator(mode="after")
    def _contiguous(self) -> Self:
        if (
            self.locked_test.end_ns != self.window.end_ns
            or self.locked_test.start_ns < self.window.start_ns
        ):
            raise ValueError("locked test is the newest tail of the actual data window")
        if self.dev is None:
            if self.locked_test.start_ns != self.window.start_ns:
                raise ValueError("a missing DEV window cannot conceal a gap")
        elif (
            self.dev.start_ns != self.window.start_ns
            or self.dev.end_ns != self.locked_test.start_ns
        ):
            raise ValueError("DEV and locked test partition the actual window without overlap")
        if self.full_locked_history != (
            self.locked_test.end_ns - self.locked_test.start_ns >= self.required_locked_ns
        ):
            raise ValueError(
                "history sufficiency describes actual coverage, never a padded duration"
            )
        return self


def locked_partition(window: TimeWindow, kind: WfClass) -> DataPartition:
    data = TimeWindow.model_validate(window)
    if type(kind) is not WfClass:
        raise TypeError("partition class is a native enum")
    span = data.end_ns - data.start_ns
    if kind in (WfClass.A, WfClass.B):
        required = max(
            90 * DAY_NS, (span * LOCKED_PERCENT + PERCENT_DIVISOR - 1) // PERCENT_DIVISOR
        )
    else:
        required = (180 if kind is WfClass.C else 365) * DAY_NS
    boundary = max(data.start_ns, data.end_ns - required)
    return DataPartition(
        window=data,
        dev=None
        if boundary == data.start_ns
        else TimeWindow(start_ns=data.start_ns, end_ns=boundary),
        locked_test=TimeWindow(start_ns=boundary, end_ns=data.end_ns),
        required_locked_ns=required,
        full_locked_history=span >= required,
    )


class FoldWindows(LabModel):
    sequence: Annotated[StrictInt, Field(ge=0)]
    train: TimeWindow
    test: TimeWindow

    @model_validator(mode="after")
    def _chronology(self) -> Self:
        if self.train.end_ns > self.test.start_ns:
            raise ValueError("chronological training cannot reach into its test window")
        return self


def walk_forward_windows(window: TimeWindow, policy: WalkForwardSpec) -> tuple[FoldWindows, ...]:
    data, spec = TimeWindow.model_validate(window), WalkForwardSpec.model_validate(policy)
    span = data.end_ns - data.start_ns
    count = max(0, (span - spec.train_ns - spec.test_ns) // spec.step_ns + 1)
    if count > MAX_FOLDS:
        raise ValueError("walk-forward plan exceeds the fold allocation bound")
    output = []
    for number in range(count):
        test_start = data.start_ns + spec.train_ns + number * spec.step_ns
        train_start = data.start_ns if spec.mode == "ANCHORED" else test_start - spec.train_ns
        output.append(
            FoldWindows(
                sequence=number,
                train=TimeWindow(start_ns=train_start, end_ns=test_start),
                test=TimeWindow(start_ns=test_start, end_ns=test_start + spec.test_ns),
            )
        )
    return tuple(output)


class SplitIndices(LabModel):
    train: tuple[StrictInt, ...]
    test: tuple[StrictInt, ...]
    purged: tuple[StrictInt, ...]
    embargoed: tuple[StrictInt, ...]
    outside: tuple[StrictInt, ...]

    @model_validator(mode="after")
    def _disjoint(self) -> Self:
        groups = (self.train, self.test, self.purged, self.embargoed, self.outside)
        all_indices = tuple(x for group in groups for x in group)
        if len(set(all_indices)) != len(all_indices) or any(
            tuple(sorted(set(x))) != x or any(i < 0 for i in x) for x in groups
        ):
            raise ValueError("split indices are nonnegative, ordered and disjoint")
        return self


def _checked_labels(rows: tuple[LabelInterval, ...]) -> tuple[LabelInterval, ...]:
    if type(rows) is not tuple:
        raise TypeError("label arrays are immutable tuples")
    if len(rows) > MAX_OBSERVATIONS:
        raise ValueError("label array exceeds its allocation bound")
    values = tuple(LabelInterval.model_validate(x) for x in rows)
    if len({x.observation_ref for x in values}) != len(values):
        raise ValueError("label observation identities occur once")
    return values


def _split_checked(
    labels: tuple[LabelInterval, ...],
    tests: tuple[TimeWindow, ...],
    train_scope: TimeWindow | None,
    embargo_ns: int,
) -> SplitIndices:
    train = []
    test = []
    purged = []
    embargoed = []
    outside = []
    for index, row in enumerate(labels):
        if any(_contains(w, row.entry_ns) for w in tests):
            test.append(index)
        elif train_scope is not None and not _contains(train_scope, row.entry_ns):
            outside.append(index)
        elif any(
            row.entry_ns < w.end_ns and row.exit_ns + PURGE_BUFFER_NS >= w.start_ns for w in tests
        ):
            purged.append(index)
        elif any(w.end_ns <= row.entry_ns < w.end_ns + embargo_ns for w in tests):
            embargoed.append(index)
        else:
            train.append(index)
    return SplitIndices(
        train=tuple(train),
        test=tuple(test),
        purged=tuple(purged),
        embargoed=tuple(embargoed),
        outside=tuple(outside),
    )


def split_observations(
    rows: tuple[LabelInterval, ...],
    test_windows: tuple[TimeWindow, ...],
    *,
    train_window: TimeWindow | None,
    embargo_ns: int,
) -> SplitIndices:
    """Purge uses the normative 15s buffer, including equality at the left test edge."""
    labels = _checked_labels(rows)
    if type(test_windows) is not tuple:
        raise TypeError("test windows are an immutable tuple")
    tests = tuple(TimeWindow.model_validate(x) for x in test_windows)
    train_scope = None if train_window is None else TimeWindow.model_validate(train_window)
    if type(embargo_ns) is not int or not 0 <= embargo_ns <= INT64_MAX:
        raise ValueError("embargo is an explicit nonnegative native duration")
    if (
        not tests
        or tuple(sorted(tests, key=lambda x: x.start_ns)) != tests
        or any(a.end_ns > b.start_ns for a, b in pairwise(tests))
    ):
        raise ValueError("test windows are a nonempty chronological disjoint set")
    return _split_checked(labels, tests, train_scope, embargo_ns)


class CpcvSpec(LabModel):
    groups: Annotated[StrictInt, Field(ge=2, le=MAX_GROUPS)]
    test_groups: Annotated[StrictInt, Field(ge=1, le=MAX_GROUPS)]
    min_groups: Annotated[StrictInt, Field(ge=2, le=MAX_GROUPS)]
    max_hold_ns: Nanoseconds
    feature_lookback_ns: Nanoseconds

    @model_validator(mode="after")
    def _groups(self) -> Self:
        if self.test_groups >= self.groups or self.min_groups > self.groups:
            raise ValueError("CPCV leaves training groups and has a feasible minimum")
        return self


def _design_shape(window: TimeWindow, policy: CpcvSpec) -> tuple[int, int]:
    span = window.end_ns - window.start_ns
    embargo = max(
        policy.max_hold_ns,
        policy.feature_lookback_ns,
        (span + PERCENT_DIVISOR - 1) // PERCENT_DIVISOR,
    )
    groups = min(policy.groups, span // (3 * embargo))
    return embargo, groups


def _check_paths(
    folds: tuple[tuple[int, ...], ...], paths: tuple[tuple[int, ...], ...], count: int
) -> None:
    expected = {(fold, group) for fold, groups in enumerate(folds) for group in groups}
    actual = []
    for path in paths:
        if len(path) != count:
            raise ValueError("each path has one prediction for every chronological group")
        for group, fold in enumerate(path):
            if not 0 <= fold < len(folds) or group not in folds[fold]:
                raise ValueError("path segment comes from a model that excluded its test group")
            actual.append((fold, group))
    if len(set(actual)) != len(actual) or set(actual) != expected:
        raise ValueError("each fold/group prediction is consumed once across all paths")


class CpcvDesign(LabModel):
    status: Literal["AVAILABLE", "NOT_APPLICABLE"]
    window: TimeWindow
    policy: CpcvSpec
    embargo_ns: Nanoseconds
    groups: Annotated[tuple[TimeWindow, ...], Field(max_length=MAX_GROUPS)]
    test_combinations: Annotated[tuple[tuple[StrictInt, ...], ...], Field(max_length=MAX_FOLDS)]
    paths: Annotated[tuple[tuple[StrictInt, ...], ...], Field(max_length=MAX_FOLDS)]

    @model_validator(mode="after")
    def _paths(self) -> Self:
        embargo, count = _design_shape(self.window, self.policy)
        if self.embargo_ns != embargo:
            raise ValueError("embargo binds the full declared hold/lookback/window policy")
        applicable = count >= self.policy.min_groups and count > self.policy.test_groups
        if (self.status == "AVAILABLE") != applicable:
            raise ValueError("CPCV applicability is computed from the actual policy/window")
        if not applicable:
            if self.groups or self.test_combinations or self.paths:
                raise ValueError("NOT_APPLICABLE is not an empty passing design")
            return self
        if comb(count, self.policy.test_groups) > MAX_FOLDS:
            raise ValueError("CPCV combinations exceed the fold allocation bound")
        span = self.window.end_ns - self.window.start_ns
        expected_groups = tuple(
            TimeWindow(
                start_ns=self.window.start_ns + span * i // count,
                end_ns=self.window.start_ns + span * (i + 1) // count,
            )
            for i in range(count)
        )
        if self.groups != expected_groups:
            raise ValueError("CPCV groups are the complete chronological partition")
        if self.test_combinations != tuple(combinations(range(count), self.policy.test_groups)):
            raise ValueError("CPCV retains every declared test combination in order")
        _check_paths(self.test_combinations, self.paths, count)
        return self


def cpcv_design(window: TimeWindow, policy: CpcvSpec) -> CpcvDesign:
    data, spec = TimeWindow.model_validate(window), CpcvSpec.model_validate(policy)
    span = data.end_ns - data.start_ns
    embargo, groups = _design_shape(data, spec)
    if groups < spec.min_groups or groups <= spec.test_groups:
        return CpcvDesign(
            status="NOT_APPLICABLE",
            window=data,
            policy=spec,
            embargo_ns=embargo,
            groups=(),
            test_combinations=(),
            paths=(),
        )
    if comb(groups, spec.test_groups) > MAX_FOLDS:
        raise ValueError("CPCV combinations exceed the fold allocation bound")
    windows = tuple(
        TimeWindow(
            start_ns=data.start_ns + span * i // groups,
            end_ns=data.start_ns + span * (i + 1) // groups,
        )
        for i in range(groups)
    )
    folds = tuple(combinations(range(groups), spec.test_groups))
    # Pure chronological occurrence assignment, independent of returns/model scores.
    occurrences = tuple(
        tuple(i for i, combo in enumerate(folds) if group in combo) for group in range(groups)
    )
    paths = tuple(
        tuple(occurrences[group][path] for group in range(groups))
        for path in range(len(occurrences[0]))
    )
    return CpcvDesign(
        status="AVAILABLE",
        window=data,
        policy=spec,
        embargo_ns=embargo,
        groups=windows,
        test_combinations=folds,
        paths=paths,
    )


def cpcv_splits(rows: tuple[LabelInterval, ...], design: CpcvDesign) -> tuple[SplitIndices, ...]:
    data = CpcvDesign.model_validate(design)
    labels = _checked_labels(rows)
    if data.status != "AVAILABLE":
        return ()
    if any(x.exit_ns - x.entry_ns > data.policy.max_hold_ns for x in labels):
        raise ValueError("actual label lifetime exceeds the predeclared maximum hold")
    if any(not _contains(data.window, x.entry_ns) for x in labels):
        raise ValueError("CPCV labels belong to the exact design window")
    return tuple(
        _split_checked(labels, tuple(data.groups[i] for i in groups), None, data.embargo_ns)
        for groups in data.test_combinations
    )
