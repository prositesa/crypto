"""FN24 NTC.ON_BATTERY: strict power-source codec, idempotent events and the entry-block bit.

Each control runs the real subject on a concrete input, and each named mutant of the subject
(built from its own source text) turns its control RED (lesson 81). Pure: no clock is read.
"""

import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import ValidationError

from trader.sys.power import battery
from trader.sys.power.battery import (
    CLOCK_TOLERANCE_NS,
    MAX_BLOCK_AFTER_MIN,
    NS_PER_MIN,
    PROPOSED_BLOCK_AFTER_MIN,
    PowerSource,
    PowerSourceError,
    PowerState,
    apply_power_event,
    decode_power_source,
    entries_blocked,
)
from trader_domain.clock import NS_PER_S

BOOT = "123e4567-e89b-12d3-a456-426614174000"
OTHER_BOOT = "00000000-0000-4000-8000-000000000001"
T0 = 1_800_000_000_000_000_000
CANONICAL = (
    b'{"boot_id":"123e4567-e89b-12d3-a456-426614174000",'
    b'"since_utc_ns":1800000000000000000,"state":"ON_BATTERY","v":1}'
)

MUTANTS: dict[str, tuple[tuple[str, str], ...]] = {
    "repeat_resets_since": (("since_utc_ns=prior.since_utc_ns", "since_utc_ns=now"),),
    "boundary_strict": (
        ("    return elapsed >= block_after_min", "    return elapsed > block_after_min"),
    ),
    "on_mains_ignored": (
        ("    if current.state is not PowerState.ON_BATTERY:\n        return False\n", ""),
    ),
    "on_mains_returns_none": (
        (
            "    if current.state is not PowerState.ON_BATTERY:\n        return False\n",
            "    if current.state is not PowerState.ON_BATTERY:\n        return None\n",
        ),
    ),
    "future_since_accepted": (
        ("    if source.since_utc_ns > now_utc_ns + CLOCK_TOLERANCE_NS:\n", "    if False:\n"),
    ),
}


def mutated_source(replacements: tuple[tuple[str, str], ...]) -> str:
    """The subject's source with each exact text replaced once."""
    source = Path(battery.__file__).read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in replacements:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    return source


@pytest.fixture
def mutant() -> Iterator[Callable[[str], ModuleType]]:
    """Load each mutant from its source text in memory; no file is written."""
    loaded: list[str] = []

    def load(name: str) -> ModuleType:
        module_name = f"battery_mutant_{name}"
        module = ModuleType(module_name)
        sys.modules[module_name] = module
        loaded.append(module_name)
        code = compile(mutated_source(MUTANTS[name]), f"<{module_name}>", "exec")
        exec(code, module.__dict__)  # noqa: S102 - the subject's own source, one exact edit
        return module

    yield load
    for module_name in loaded:
        del sys.modules[module_name]


def _record(state: str = "ON_BATTERY", since: int = T0) -> PowerSource:
    return PowerSource.model_validate(
        {"v": 1, "state": state, "since_utc_ns": since, "boot_id": BOOT}
    )


# --- codec --------------------------------------------------------------------------------------


def test_codec_round_trip_is_the_one_canonical_form() -> None:
    record = _record()
    assert record.to_bytes() == CANONICAL
    assert decode_power_source(CANONICAL) == record
    assert decode_power_source(CANONICAL).state is PowerState.ON_BATTERY
    mains = _record("ON_MAINS", T0 + 5)
    assert decode_power_source(mains.to_bytes()) == mains


@pytest.mark.parametrize(
    "payload",
    [
        CANONICAL.replace(b'"v":1', b'"v":2'),
        CANONICAL.replace(b'"v":1', b'"v":true'),
        CANONICAL.replace(b"ON_BATTERY", b"on_battery"),
        CANONICAL.replace(b"ON_BATTERY", b"UNKNOWN"),
        CANONICAL.replace(b"1800000000000000000", b"-1"),
        CANONICAL.replace(b"1800000000000000000", b'"1800000000000000000"'),
        CANONICAL.replace(b"123e4567", b"123E4567"),
        CANONICAL.replace(b',"v":1}', b',"v":1,"x":0}'),
        CANONICAL.replace(b',"v":1}', b"}"),
        CANONICAL.replace(b'{"boot_id"', b'{ "boot_id"'),
        CANONICAL + b"\n",
        b"",
        b"[]",
    ],
)
def test_decoder_refuses_every_other_form(payload: bytes) -> None:
    with pytest.raises(PowerSourceError):
        decode_power_source(payload)


def test_decoder_refuses_non_bytes_and_model_refuses_loose_fields() -> None:
    with pytest.raises(TypeError):
        decode_power_source(CANONICAL.decode("ascii"))  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        PowerSource.model_validate({"v": 1, "state": 1, "since_utc_ns": T0, "boot_id": BOOT})
    with pytest.raises(ValidationError):
        PowerSource.model_validate(
            {"v": 1, "state": "ON_BATTERY", "since_utc_ns": T0 * 1.0, "boot_id": BOOT}
        )


# --- controls: each takes the subject module, so a mutant can be put in its place ---------------


def _control_idempotent_repeat(subject: ModuleType) -> None:
    first = subject.apply_power_event(
        None, subject.PowerState.ON_BATTERY, now_utc_ns=T0, boot_id=BOOT
    )
    later = T0 + 20 * NS_PER_MIN
    again = subject.apply_power_event(
        first, subject.PowerState.ON_BATTERY, now_utc_ns=later, boot_id=BOOT
    )
    assert again == first
    assert again.since_utc_ns == T0
    assert subject.entries_blocked(again, now_utc_ns=T0 + 30 * NS_PER_MIN, block_after_min=30)


def _control_boundary(subject: ModuleType) -> None:
    record = subject.apply_power_event(
        None, subject.PowerState.ON_BATTERY, now_utc_ns=T0, boot_id=BOOT
    )
    before = T0 + 29 * NS_PER_MIN + 59 * NS_PER_S
    at = T0 + 30 * NS_PER_MIN
    assert subject.entries_blocked(record, now_utc_ns=before, block_after_min=30) is False
    assert subject.entries_blocked(record, now_utc_ns=at - 1, block_after_min=30) is False
    assert subject.entries_blocked(record, now_utc_ns=at, block_after_min=30) is True


def _control_on_mains_clears(subject: ModuleType) -> None:
    battery_record = subject.apply_power_event(
        None, subject.PowerState.ON_BATTERY, now_utc_ns=T0, boot_id=BOOT
    )
    mains_at = T0 + 40 * NS_PER_MIN
    assert subject.entries_blocked(battery_record, now_utc_ns=mains_at, block_after_min=30)
    mains = subject.apply_power_event(
        battery_record, subject.PowerState.ON_MAINS, now_utc_ns=mains_at, boot_id=BOOT
    )
    assert mains.state is subject.PowerState.ON_MAINS
    assert mains.since_utc_ns == mains_at
    later = mains_at + 31 * NS_PER_MIN
    assert subject.entries_blocked(mains, now_utc_ns=later, block_after_min=30) is False


def _control_future_since_refused(subject: ModuleType) -> None:
    record = subject.apply_power_event(
        None, subject.PowerState.ON_BATTERY, now_utc_ns=T0, boot_id=BOOT
    )
    backwards = T0 - CLOCK_TOLERANCE_NS - 1
    with pytest.raises(subject.PowerSourceError, match="future"):
        subject.entries_blocked(record, now_utc_ns=backwards, block_after_min=0)
    with pytest.raises(subject.PowerSourceError, match="future"):
        subject.apply_power_event(
            record, subject.PowerState.ON_BATTERY, now_utc_ns=backwards, boot_id=BOOT
        )
    # Within the tolerance a slightly earlier now is zero elapsed time, never a negative one.
    inside = T0 - CLOCK_TOLERANCE_NS
    assert subject.entries_blocked(record, now_utc_ns=inside, block_after_min=1) is False
    assert subject.entries_blocked(record, now_utc_ns=inside, block_after_min=0) is True


def _control_on_mains_never_blocks(subject: ModuleType) -> None:
    """Only the entry bit, a native bool, is returned, and ON_MAINS never sets it."""
    mains = subject.apply_power_event(
        None, subject.PowerState.ON_MAINS, now_utc_ns=T0, boot_id=BOOT
    )
    for minutes in (0, PROPOSED_BLOCK_AFTER_MIN, MAX_BLOCK_AFTER_MIN):
        for elapsed_min in (0, minutes, MAX_BLOCK_AFTER_MIN + 1):
            bit = subject.entries_blocked(
                mains, now_utc_ns=T0 + elapsed_min * NS_PER_MIN, block_after_min=minutes
            )
            assert type(bit) is bool
            assert bit is False
    on_battery = subject.apply_power_event(
        None, subject.PowerState.ON_BATTERY, now_utc_ns=T0, boot_id=BOOT
    )
    at_default = T0 + PROPOSED_BLOCK_AFTER_MIN * NS_PER_MIN
    for now, expected in ((at_default - 1, False), (at_default, True)):
        bit = subject.entries_blocked(
            on_battery, now_utc_ns=now, block_after_min=PROPOSED_BLOCK_AFTER_MIN
        )
        assert type(bit) is bool
        assert bit is expected
    assert subject.entries_blocked(None, now_utc_ns=at_default, block_after_min=0) is False


CONTROLS: dict[str, Callable[[ModuleType], None]] = {
    "repeat_resets_since": _control_idempotent_repeat,
    "boundary_strict": _control_boundary,
    "on_mains_ignored": _control_on_mains_clears,
    "on_mains_returns_none": _control_on_mains_never_blocks,
    "future_since_accepted": _control_future_since_refused,
}


@pytest.mark.parametrize("name", sorted(CONTROLS))
def test_control_passes_on_the_subject(name: str) -> None:
    CONTROLS[name](battery)


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_each_mutant_changes_the_subject_and_still_round_trips(
    name: str, mutant: Callable[[str], ModuleType]
) -> None:
    assert mutated_source(MUTANTS[name]) != mutated_source(())
    module = mutant(name)
    assert module.decode_power_source(CANONICAL).to_bytes() == CANONICAL


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_each_mutant_turns_its_control_red(name: str, mutant: Callable[[str], ModuleType]) -> None:
    # Built outside the block: a drifted anchor fails this test as an error, never as a pass.
    module = mutant(name)
    with pytest.raises((AssertionError, pytest.fail.Exception)):
        CONTROLS[name](module)


def test_every_mutant_has_its_control() -> None:
    assert set(CONTROLS) == set(MUTANTS)


# --- remaining behaviour ------------------------------------------------------------------------


def test_repeated_on_mains_keeps_its_since_and_none_is_not_blocked() -> None:
    mains = apply_power_event(None, PowerState.ON_MAINS, now_utc_ns=T0, boot_id=BOOT)
    again = apply_power_event(mains, PowerState.ON_MAINS, now_utc_ns=T0 + NS_PER_S, boot_id=BOOT)
    assert again == mains
    assert entries_blocked(None, now_utc_ns=T0, block_after_min=0) is False
    assert entries_blocked(mains, now_utc_ns=T0 + NS_PER_MIN, block_after_min=0) is False


def test_battery_after_mains_starts_a_new_interval() -> None:
    mains = apply_power_event(None, PowerState.ON_MAINS, now_utc_ns=T0, boot_id=BOOT)
    later = T0 + 50 * NS_PER_MIN
    on_battery = apply_power_event(mains, PowerState.ON_BATTERY, now_utc_ns=later, boot_id=BOOT)
    assert on_battery.since_utc_ns == later
    assert not entries_blocked(on_battery, now_utc_ns=later + NS_PER_MIN, block_after_min=30)


def test_a_reboot_on_battery_keeps_the_interval_and_records_the_new_boot() -> None:
    first = apply_power_event(None, PowerState.ON_BATTERY, now_utc_ns=T0, boot_id=BOOT)
    after = apply_power_event(
        first, PowerState.ON_BATTERY, now_utc_ns=T0 + NS_PER_MIN, boot_id=OTHER_BOOT
    )
    assert after.since_utc_ns == T0
    assert after.boot_id == OTHER_BOOT


def test_inputs_are_refused_when_not_native() -> None:
    record = _record()
    with pytest.raises(TypeError):
        apply_power_event(None, "ON_BATTERY", now_utc_ns=T0, boot_id=BOOT)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        apply_power_event(record.model_dump(), PowerState.ON_MAINS, now_utc_ns=T0, boot_id=BOOT)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="boot id"):
        apply_power_event(None, PowerState.ON_MAINS, now_utc_ns=T0, boot_id="x")
    for now in (-1, True, T0 * 1.0, 2**63):
        with pytest.raises(ValueError, match="now_utc_ns"):
            entries_blocked(record, now_utc_ns=now, block_after_min=30)  # type: ignore[arg-type]
    for minutes in (-1, True, 30.0, 7 * 24 * 60 + 1):
        with pytest.raises(ValueError, match="block_after_min"):
            entries_blocked(record, now_utc_ns=T0, block_after_min=minutes)  # type: ignore[arg-type]


def test_on_mains_never_blocks_and_only_the_entry_bit_is_returned() -> None:
    _control_on_mains_never_blocks(battery)
    assert PROPOSED_BLOCK_AFTER_MIN == 30


def test_the_clock_tolerance_is_its_own_ten_seconds() -> None:
    assert battery.CLOCK_TOLERANCE_S == 10
    assert CLOCK_TOLERANCE_NS == 10 * NS_PER_S
    assert not hasattr(battery, "OUTAGE_PRECISION_NS")
    record = _record(since=T0)
    # A since 10 s after now is zero elapsed time; one nanosecond more is a backwards clock.
    assert entries_blocked(record, now_utc_ns=T0 - 10 * NS_PER_S, block_after_min=0) is True
    assert entries_blocked(record, now_utc_ns=T0 - 10 * NS_PER_S, block_after_min=1) is False
    with pytest.raises(PowerSourceError, match="future"):
        entries_blocked(record, now_utc_ns=T0 - 10 * NS_PER_S - 1, block_after_min=0)
