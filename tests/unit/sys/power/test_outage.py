"""Closed outage bounds, same-boot clock-jump refusals and the input guards of checked_bounds.

Each guard control runs the real subject on concrete inputs, and each named mutant of the subject
(built from its own source text and loaded in memory) turns its control RED (lesson 81). Pure: no
clock is read.
"""

import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest

from trader.sys.power import outage
from trader.sys.power.outage import OUTAGE_PRECISION_NS, ClockJumpError, outage_bounds
from trader_domain.clock import NS_PER_S
from trader_domain.health_wire import CoreHealth

ALIVE_UTC_NS = 100 * NS_PER_S
ALIVE_MONO_NS = 40 * NS_PER_S
NOW_UTC_NS = 130 * NS_PER_S
NOW_MONO_NS = 70 * NS_PER_S
BOUNDS = (100_000, 130_000)
"""30 s on both clocks: the evidence passes at every precision of one nanosecond or more."""

MUTANTS: dict[str, tuple[tuple[str, str], ...]] = {
    "precision_isinstance": (
        ("type(precision_ns) is not int", "not isinstance(precision_ns, int)"),
    ),
    "precision_zero_accepted": (("precision_ns <= 0", "precision_ns < 0"),),
    "stamp_isinstance": (
        (
            "    if type(value) is not int or value < 0:\n",
            "    if not isinstance(value, int) or value < 0:\n",
        ),
    ),
    "stamp_negative_accepted": (
        ("    if type(value) is not int or value < 0:\n", "    if type(value) is not int:\n"),
    ),
    "alive_stamps_unchecked": (
        ('valid_stamp(alive_ts_utc_ns, "alive_ts_utc_ns")', "alive_ts_utc_ns"),
        ('valid_stamp(alive_ts_mono_ns, "alive_ts_mono_ns")', "alive_ts_mono_ns"),
    ),
    "same_boot_int": (("type(same_boot) is not bool", "not isinstance(same_boot, int)"),),
}


def mutated_source(replacements: tuple[tuple[str, str], ...]) -> str:
    """The subject's source with each exact text replaced once."""
    source = Path(outage.__file__).read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in replacements:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    return source


@pytest.fixture
def mutant() -> Iterator[Callable[[str], ModuleType]]:
    """Load each mutant from its source text in memory; no file is written."""
    loaded: list[str] = []

    def load(name: str) -> ModuleType:
        module_name = f"outage_mutant_{name}"
        module = ModuleType(module_name)
        sys.modules[module_name] = module
        loaded.append(module_name)
        code = compile(mutated_source(MUTANTS[name]), f"<{module_name}>", "exec")
        exec(code, module.__dict__)  # noqa: S102 - the subject's own source, one exact edit
        return module

    yield load
    for module_name in loaded:
        del sys.modules[module_name]


def _bounds(subject: ModuleType, **changes: object) -> object:
    """``checked_bounds`` of the subject on the healthy evidence with the named changes."""
    arguments: dict[str, object] = {
        "alive_ts_utc_ns": ALIVE_UTC_NS,
        "alive_ts_mono_ns": ALIVE_MONO_NS,
        "now_utc_ns": NOW_UTC_NS,
        "now_mono_ns": NOW_MONO_NS,
        "same_boot": True,
        "precision_ns": OUTAGE_PRECISION_NS,
    }
    arguments.update(changes)
    result: object = subject.checked_bounds(**arguments)
    return result


# --- guard controls: each takes the subject module, so a mutant can be put in its place ---------


def _control_precision(subject: ModuleType) -> None:
    """precision_ns that is bool, float, zero or negative is refused on checked_bounds itself."""
    assert _bounds(subject, precision_ns=1) == BOUNDS
    for precision in (True, 5.0, 0, -1, -OUTAGE_PRECISION_NS):
        with pytest.raises(ValueError, match="precision_ns must be a positive native integer"):
            _bounds(subject, precision_ns=precision)


def _control_alive_stamps(subject: ModuleType) -> None:
    """Alive stamps that are bool or negative are refused on checked_bounds itself.

    Across boots the monotonic stamps are never compared, so only the stamp guard can refuse.
    """
    assert _bounds(subject, same_boot=False) == BOUNDS
    for name in ("alive_ts_utc_ns", "alive_ts_mono_ns"):
        for value in (True, False, -1, -NS_PER_S):
            with pytest.raises(ValueError, match=f"{name} must be a non-negative native integer"):
                _bounds(subject, same_boot=False, **{name: value})


def _control_same_boot(subject: ModuleType) -> None:
    """same_boot that is not a native bool is refused, whatever its truth value."""
    assert _bounds(subject, same_boot=True) == BOUNDS
    assert _bounds(subject, same_boot=False) == BOUNDS
    for value in (1, 0, None, "True"):
        with pytest.raises(TypeError, match="same_boot must be explicit native bool evidence"):
            _bounds(subject, same_boot=value)


def _control_stamp_rule(subject: ModuleType) -> None:
    """The one public stamp rule: a non-negative native integer, returned unchanged."""
    for stamp in (0, 1, 2**63 - 1):
        assert subject.valid_stamp(stamp, "now_utc_ns") == stamp
    for refused in (True, False, -1, 1.0, None, "1"):
        with pytest.raises(ValueError, match=r"^now_utc_ns must be a non-negative native integer$"):
            subject.valid_stamp(refused, "now_utc_ns")


CONTROLS: dict[str, Callable[[ModuleType], None]] = {
    "precision": _control_precision,
    "alive_stamps": _control_alive_stamps,
    "same_boot": _control_same_boot,
    "stamp_rule": _control_stamp_rule,
}
KILLS: tuple[tuple[str, str], ...] = (
    ("precision_isinstance", "precision"),
    ("precision_zero_accepted", "precision"),
    ("stamp_isinstance", "alive_stamps"),
    ("stamp_isinstance", "stamp_rule"),
    ("stamp_negative_accepted", "alive_stamps"),
    ("stamp_negative_accepted", "stamp_rule"),
    ("alive_stamps_unchecked", "alive_stamps"),
    ("same_boot_int", "same_boot"),
)
"""(mutant, control): the control that the mutant turns RED."""


@pytest.mark.parametrize("control", sorted(CONTROLS))
def test_guard_control_passes_on_the_subject(control: str) -> None:
    CONTROLS[control](outage)


def test_every_mutant_and_every_control_is_paired() -> None:
    assert {name for name, _ in KILLS} == set(MUTANTS)
    assert {control for _, control in KILLS} == set(CONTROLS)
    assert len(set(KILLS)) == len(KILLS)


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_each_mutant_changes_the_subject_and_keeps_healthy_bounds(
    name: str, mutant: Callable[[str], ModuleType]
) -> None:
    assert mutated_source(MUTANTS[name]) != mutated_source(())
    module = mutant(name)
    assert _bounds(module) == BOUNDS
    assert _bounds(module, same_boot=False) == BOUNDS


@pytest.mark.parametrize(("name", "control"), KILLS)
def test_each_mutant_turns_its_control_red(
    name: str, control: str, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant(name)
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        CONTROLS[control](module)


# --- outage_bounds ------------------------------------------------------------------------------


def _alive() -> CoreHealth:
    return CoreHealth(
        ts_utc_ns=100 * NS_PER_S,
        ts_mono_ns=40 * NS_PER_S,
        service_state="RUNNING",
        store_state="PASS",
        vault_state="PASS",
        preflight_state="UNVERIFIED",
        non_flat=None,
        last_protect_verified_ns=None,
    )


def test_outage_bounds_are_closed_utc_milliseconds_with_explicit_precision() -> None:
    assert outage_bounds(_alive(), 130 * NS_PER_S, 70 * NS_PER_S, same_boot=True) == (
        100_000,
        130_000,
    )


def test_host_reboot_does_not_compare_monotonic_epochs() -> None:
    assert outage_bounds(_alive(), 140 * NS_PER_S, 2 * NS_PER_S, same_boot=False) == (
        100_000,
        140_000,
    )


def test_backward_utc_and_monotonic_clocks_are_refused() -> None:
    with pytest.raises(ClockJumpError, match="UTC clock moved backwards"):
        outage_bounds(_alive(), 99 * NS_PER_S, 70 * NS_PER_S, same_boot=True)
    with pytest.raises(ClockJumpError, match="monotonic clock moved backwards"):
        outage_bounds(_alive(), 130 * NS_PER_S, 39 * NS_PER_S, same_boot=True)


def test_same_boot_clock_disagreement_beyond_precision_is_refused() -> None:
    with pytest.raises(ClockJumpError, match="disagree beyond precision"):
        outage_bounds(
            _alive(),
            130 * NS_PER_S,
            70 * NS_PER_S + OUTAGE_PRECISION_NS + 1,
            same_boot=True,
        )


def test_empty_window_and_invalid_clock_evidence_are_refused() -> None:
    with pytest.raises(ValueError, match="elapsed UTC"):
        outage_bounds(_alive(), 100 * NS_PER_S, 70 * NS_PER_S, same_boot=True)
    with pytest.raises(ValueError, match="at least one millisecond"):
        outage_bounds(_alive(), 100 * NS_PER_S + 1, 40 * NS_PER_S + 1, same_boot=True)
    with pytest.raises(TypeError, match="CoreHealth"):
        outage_bounds(None, 130 * NS_PER_S, 70 * NS_PER_S, same_boot=True)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="explicit native bool"):
        outage_bounds(_alive(), 130 * NS_PER_S, 70 * NS_PER_S, same_boot=1)  # type: ignore[arg-type]
