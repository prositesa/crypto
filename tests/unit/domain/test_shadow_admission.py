"""BT20b: the L0 admission of shadow work (LE9).

Every expectation is a literal (the instance sets, the order of the refusals and the reasons are
spelled out here, not read from the module), so a governor ignored, a pause that spares one work
kind, tape replay widened past SH_1 and SH_2, or a forged governor verdict trusted is caught. The
governor verdicts come from the real producer ``governor_decision`` with the plan's 50 ms
threshold.

The mutation tests at the end recompile ONE real function or method of the module from its source
text with one textual change (tests/hardening/h2/mutants.py: a missing or ambiguous anchor is
``MutantNotAppliedError``, never a pass) and install it for that test only. Each named check first
passes on the real product, then must fail with an AssertionError on the mutant.
"""

import inspect
from collections.abc import Callable
from dataclasses import dataclass, fields
from functools import partial
from types import ModuleType
from typing import Any, Final

import pytest

from tests.hardening.h2.mutants import assert_bites, install
from trader_domain import shadow_admission
from trader_domain.shadow_admission import (
    TAPE_REPLAY_INSTANCES,
    AdmissionDecision,
    AdmissionReason,
    ShadowAdmission,
    ShadowWork,
)
from trader_domain.shadow_thinning import (
    GovernorDecision,
    GovernorReason,
    GovernorVerdict,
    ShadowInstance,
    governor_decision,
)

PLAN_PAUSE_MS: Final = 50  # learn.shadow.pause_loop_lag_ms, plan value (key unregistered)

SH_1, SH_2, SH_3, SH_4, SH_5 = (
    ShadowInstance.SH_1,
    ShadowInstance.SH_2,
    ShadowInstance.SH_3,
    ShadowInstance.SH_4,
    ShadowInstance.SH_5,
)
LIVE_FORWARD: Final = ShadowWork.LIVE_FORWARD
TAPE_REPLAY: Final = ShadowWork.TAPE_REPLAY
ADMIT: Final = AdmissionDecision.ADMIT
REFUSE: Final = AdmissionDecision.REFUSE


def _run() -> GovernorVerdict:
    """A fresh RUN verdict from the real producer (loop-lag p99 10 ms against 50 ms)."""
    verdict = governor_decision(10, PLAN_PAUSE_MS)
    assert verdict == GovernorVerdict(GovernorDecision.RUN, GovernorReason.WITHIN_LIMIT)
    return verdict


def _lag_pause() -> GovernorVerdict:
    """A fresh PAUSE verdict: loop-lag p99 51 ms against 50 ms."""
    verdict = governor_decision(51, PLAN_PAUSE_MS)
    assert verdict == GovernorVerdict(GovernorDecision.PAUSE, GovernorReason.LAG_ABOVE_LIMIT)
    return verdict


def _unmeasured_pause() -> GovernorVerdict:
    """A fresh PAUSE verdict: the loop-lag p99 is not measured."""
    verdict = governor_decision(None, PLAN_PAUSE_MS)
    assert verdict == GovernorVerdict(GovernorDecision.PAUSE, GovernorReason.NOT_MEASURED)
    return verdict


def _refused(call: Callable[[], object], text: str) -> bool:
    try:
        call()
    except ValueError as caught:
        return text in str(caught)
    return False


def _admit(instance: Any, work: Any, governor: Any) -> ShadowAdmission:
    """Call the module's CURRENT function, so an installed mutant is the one exercised."""
    return shadow_admission.admit_shadow_work(instance, work, governor)


def _record(decision: Any, reason: Any) -> ShadowAdmission:
    return ShadowAdmission(decision, reason)


@dataclass(frozen=True)
class _LookalikeVerdict:
    """Has the fields of a GovernorVerdict, and a valid pair, but is not one."""

    decision: GovernorDecision
    reason: GovernorReason


# --- the closed sets ---------------------------------------------------------------------------


def test_work_kinds_are_the_closed_set() -> None:
    assert [member.value for member in ShadowWork] == ["LIVE_FORWARD", "TAPE_REPLAY"]


def test_tape_replay_instances_are_the_champion_twin_and_the_challengers() -> None:
    assert frozenset({SH_1, SH_2}) == TAPE_REPLAY_INSTANCES
    assert [member.value for member in ShadowInstance] == ["SH_1", "SH_2", "SH_3", "SH_4", "SH_5"]


def test_decisions_and_reasons_are_closed() -> None:
    assert [member.value for member in AdmissionDecision] == ["ADMIT", "REFUSE"]
    assert [member.value for member in AdmissionReason] == [
        "ADMITTED",
        "GOVERNOR_LAG_ABOVE_LIMIT",
        "GOVERNOR_NOT_MEASURED",
        "TAPE_REPLAY_INSTANCE_REFUSED",
    ]


def test_record_holds_only_a_decision_and_a_reason() -> None:
    assert [item.name for item in fields(ShadowAdmission)] == ["decision", "reason"]


def test_admission_takes_no_threshold_and_no_default() -> None:
    parameters = inspect.signature(shadow_admission.admit_shadow_work).parameters
    assert list(parameters) == ["instance", "work", "governor"]
    assert all(item.default is inspect.Parameter.empty for item in parameters.values())


# --- checks that run the product on concrete inputs (reused by the mutants) ---------------------


def check_pause_refuses_every_work_kind_first() -> None:
    """A governor PAUSE refuses every instance and every work kind with the governor's cause."""
    for pause, reason in (
        (_lag_pause, AdmissionReason.GOVERNOR_LAG_ABOVE_LIMIT),
        (_unmeasured_pause, AdmissionReason.GOVERNOR_NOT_MEASURED),
    ):
        for instance in (SH_1, SH_2, SH_3, SH_4, SH_5):
            for work in (LIVE_FORWARD, TAPE_REPLAY):
                result = _admit(instance, work, pause())
                assert result.decision is REFUSE, (pause, instance, work)
                assert result.reason is reason, (pause, instance, work)


def check_live_forward_runs_for_every_instance() -> None:
    for instance in (SH_1, SH_2, SH_3, SH_4, SH_5):
        result = _admit(instance, LIVE_FORWARD, _run())
        assert result.decision is ADMIT, instance
        assert result.reason is AdmissionReason.ADMITTED, instance


def check_tape_replay_only_for_the_champion_twin_and_the_challengers() -> None:
    for instance in (SH_1, SH_2):
        result = _admit(instance, TAPE_REPLAY, _run())
        assert result.decision is ADMIT, instance
        assert result.reason is AdmissionReason.ADMITTED, instance
    for instance in (SH_3, SH_4, SH_5):
        result = _admit(instance, TAPE_REPLAY, _run())
        assert result.decision is REFUSE, instance
        assert result.reason is AdmissionReason.TAPE_REPLAY_INSTANCE_REFUSED, instance


def check_admission_refuses_inputs_of_the_wrong_type() -> None:
    """A raw string equal to a member, or a governor lookalike, is refused, never admitted."""
    assert _admit(SH_1, LIVE_FORWARD, _run()).decision is ADMIT
    raw_instance: Any = "SH_1"
    raw_work: Any = "TAPE_REPLAY"
    assert raw_instance == SH_1
    assert raw_work == TAPE_REPLAY
    instance_call = partial(_admit, raw_instance, LIVE_FORWARD, _run())
    assert _refused(instance_call, "instance must be a ShadowInstance")
    # SH_5 may not replay the tape, so only the type check stands between it and an ADMIT.
    work_call = partial(_admit, SH_5, raw_work, _run())
    assert _refused(work_call, "work must be a ShadowWork")
    lookalike = _LookalikeVerdict(GovernorDecision.RUN, GovernorReason.WITHIN_LIMIT)
    governor_call = partial(_admit, SH_1, LIVE_FORWARD, lookalike)
    assert _refused(governor_call, "governor must be a GovernorVerdict")


def check_admission_revalidates_a_forged_governor() -> None:
    """A RUN verdict forged after construction is refused at the admission boundary."""
    forgeries: tuple[tuple[str, object, str], ...] = (
        ("reason", GovernorReason.LAG_ABOVE_LIMIT, "does not belong to its decision"),
        ("reason", GovernorReason.NOT_MEASURED, "does not belong to its decision"),
        ("decision", "RUN", "decision must be a GovernorDecision"),
        ("reason", "WITHIN_LIMIT", "reason must be a GovernorReason"),
    )
    for field_name, value, text in forgeries:
        forged = _run()
        assert _admit(SH_1, LIVE_FORWARD, forged).decision is ADMIT
        object.__setattr__(forged, field_name, value)
        call = partial(_admit, SH_1, LIVE_FORWARD, forged)
        assert _refused(call, text), (field_name, value)


def check_admission_record_refuses_raw_strings() -> None:
    assert _record(ADMIT, AdmissionReason.ADMITTED).decision is ADMIT
    raw_admit: Any = "ADMIT"
    raw_admitted: Any = "ADMITTED"
    assert raw_admit == ADMIT
    assert raw_admitted == AdmissionReason.ADMITTED
    raw_decision = partial(_record, raw_admit, AdmissionReason.ADMITTED)
    assert _refused(raw_decision, "decision must be an AdmissionDecision")
    raw_reason = partial(_record, ADMIT, raw_admitted)
    assert _refused(raw_reason, "reason must be an AdmissionReason")


_ALLOWED_PAIRS: Final = (
    (ADMIT, AdmissionReason.ADMITTED),
    (REFUSE, AdmissionReason.GOVERNOR_LAG_ABOVE_LIMIT),
    (REFUSE, AdmissionReason.GOVERNOR_NOT_MEASURED),
    (REFUSE, AdmissionReason.TAPE_REPLAY_INSTANCE_REFUSED),
)


def check_admission_record_reason_belongs_to_its_decision() -> None:
    for decision in AdmissionDecision:
        for reason in AdmissionReason:
            build = partial(_record, decision, reason)
            if (decision, reason) in _ALLOWED_PAIRS:
                assert build().reason is reason
            else:
                assert _refused(build, "does not belong to its decision"), (decision, reason)


_CHECKS: Final = (
    check_pause_refuses_every_work_kind_first,
    check_live_forward_runs_for_every_instance,
    check_tape_replay_only_for_the_champion_twin_and_the_challengers,
    check_admission_refuses_inputs_of_the_wrong_type,
    check_admission_revalidates_a_forged_governor,
    check_admission_record_refuses_raw_strings,
    check_admission_record_reason_belongs_to_its_decision,
)


@pytest.mark.parametrize("check", _CHECKS, ids=[check.__name__ for check in _CHECKS])
def test_check_holds_on_the_product(check: Callable[[], None]) -> None:
    check()


# --- the whole table and the remaining refusals ------------------------------------------------

_RUN_TABLE: Final = {
    (SH_1, LIVE_FORWARD): (ADMIT, AdmissionReason.ADMITTED),
    (SH_2, LIVE_FORWARD): (ADMIT, AdmissionReason.ADMITTED),
    (SH_3, LIVE_FORWARD): (ADMIT, AdmissionReason.ADMITTED),
    (SH_4, LIVE_FORWARD): (ADMIT, AdmissionReason.ADMITTED),
    (SH_5, LIVE_FORWARD): (ADMIT, AdmissionReason.ADMITTED),
    (SH_1, TAPE_REPLAY): (ADMIT, AdmissionReason.ADMITTED),
    (SH_2, TAPE_REPLAY): (ADMIT, AdmissionReason.ADMITTED),
    (SH_3, TAPE_REPLAY): (REFUSE, AdmissionReason.TAPE_REPLAY_INSTANCE_REFUSED),
    (SH_4, TAPE_REPLAY): (REFUSE, AdmissionReason.TAPE_REPLAY_INSTANCE_REFUSED),
    (SH_5, TAPE_REPLAY): (REFUSE, AdmissionReason.TAPE_REPLAY_INSTANCE_REFUSED),
}


def test_run_table_covers_every_instance_and_work_kind() -> None:
    assert set(_RUN_TABLE) == {
        (instance, work) for instance in ShadowInstance for work in ShadowWork
    }
    for (instance, work), (decision, reason) in _RUN_TABLE.items():
        result = shadow_admission.admit_shadow_work(instance, work, _run())
        assert result == ShadowAdmission(decision, reason), (instance, work)
        assert type(result.decision) is AdmissionDecision
        assert type(result.reason) is AdmissionReason


def test_an_unmeasured_loop_lag_never_runs_shadow_work() -> None:
    for instance in ShadowInstance:
        for work in ShadowWork:
            result = shadow_admission.admit_shadow_work(instance, work, _unmeasured_pause())
            assert result == ShadowAdmission(REFUSE, AdmissionReason.GOVERNOR_NOT_MEASURED)


def test_a_forged_pause_within_limit_is_refused() -> None:
    forged = _lag_pause()
    object.__setattr__(forged, "reason", GovernorReason.WITHIN_LIMIT)
    with pytest.raises(ValueError, match="does not belong to its decision"):
        shadow_admission.admit_shadow_work(SH_1, LIVE_FORWARD, forged)


def test_admission_refuses_other_wrong_types() -> None:
    for instance, work, governor, text in (
        (1, LIVE_FORWARD, _run(), "instance must be a ShadowInstance"),
        (None, LIVE_FORWARD, _run(), "instance must be a ShadowInstance"),
        (SH_1, None, _run(), "work must be a ShadowWork"),
        (SH_1, LIVE_FORWARD, None, "governor must be a GovernorVerdict"),
        (SH_1, LIVE_FORWARD, ("RUN", "WITHIN_LIMIT"), "governor must be a GovernorVerdict"),
    ):
        with pytest.raises(ValueError, match=text):
            _admit(instance, work, governor)


# --- mutations ---------------------------------------------------------------------------------

_MUTANTS: Final = [
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "if type(instance) is not ShadowInstance:",
        "if False:",
        check_admission_refuses_inputs_of_the_wrong_type,
        id="raw-instance-accepted",
    ),
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "if type(work) is not ShadowWork:",
        "if False:",
        check_admission_refuses_inputs_of_the_wrong_type,
        id="raw-work-accepted",
    ),
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "if type(governor) is not GovernorVerdict:",
        "if False:",
        check_admission_refuses_inputs_of_the_wrong_type,
        id="lookalike-governor-accepted",
    ),
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "GovernorVerdict.__post_init__(governor)",
        "None",
        check_admission_revalidates_a_forged_governor,
        id="forged-governor-trusted",
    ),
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "if governor.decision is GovernorDecision.PAUSE:",
        "if False:",
        check_pause_refuses_every_work_kind_first,
        id="governor-ignored",
    ),
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "if governor.decision is GovernorDecision.PAUSE:",
        "if governor.decision is GovernorDecision.PAUSE and work is ShadowWork.LIVE_FORWARD:",
        check_pause_refuses_every_work_kind_first,
        id="pause-spares-tape-replay",
    ),
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "_PAUSE_REASONS[governor.reason]",
        "AdmissionReason.GOVERNOR_LAG_ABOVE_LIMIT",
        check_pause_refuses_every_work_kind_first,
        id="pause-reason-collapsed",
    ),
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "if work is ShadowWork.TAPE_REPLAY and instance not in TAPE_REPLAY_INSTANCES:",
        "if False:",
        check_tape_replay_only_for_the_champion_twin_and_the_challengers,
        id="tape-replay-unrestricted",
    ),
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "instance not in TAPE_REPLAY_INSTANCES",
        "instance not in TAPE_REPLAY_INSTANCES | {ShadowInstance.SH_3}",
        check_tape_replay_only_for_the_champion_twin_and_the_challengers,
        id="tape-replay-for-throttled-lineages",
    ),
    pytest.param(
        shadow_admission,
        "admit_shadow_work",
        "work is ShadowWork.TAPE_REPLAY and",
        "work in ShadowWork and",
        check_live_forward_runs_for_every_instance,
        id="live-forward-limited-to-champion-and-challengers",
    ),
    pytest.param(
        ShadowAdmission,
        "__post_init__",
        "if type(self.decision) is not AdmissionDecision:",
        "if False:",
        check_admission_record_refuses_raw_strings,
        id="record-raw-decision-accepted",
    ),
    pytest.param(
        ShadowAdmission,
        "__post_init__",
        "if type(self.reason) is not AdmissionReason:",
        "if False:",
        check_admission_record_refuses_raw_strings,
        id="record-raw-reason-accepted",
    ),
    pytest.param(
        ShadowAdmission,
        "__post_init__",
        "if allowed is None or self.reason not in allowed:",
        "if False:",
        check_admission_record_reason_belongs_to_its_decision,
        id="record-foreign-reason-accepted",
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
