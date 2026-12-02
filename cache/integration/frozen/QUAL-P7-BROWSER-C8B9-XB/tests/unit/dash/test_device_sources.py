"""Native production selection and actual injected-source failure controls."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_devices as original
from trader_dash import _device_sources as source
from trader_dash.devices import DeviceCustody
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def source_root(tmp_path: Path) -> Path:
    root = tmp_path / "during-consumption-DATA"
    root.mkdir(mode=original.PRIVATE_DIRECTORY)
    root.chmod(original.PRIVATE_DIRECTORY)
    return root


@pytest.mark.parametrize("substitution", ["manual_clock", "random_callback"])
def test_native_source_predicate_requires_native_production_inputs(substitution: str) -> None:
    clock = SystemClock()
    random_data = original.RandomData()
    supplied_clock = ManualClock(0) if substitution == "manual_clock" else clock
    supplied_random = random_data if substitution == "random_callback" else os.urandom
    with pytest.raises(source._SourceChangedError):
        source._native_sources(supplied_clock, supplied_random)
    source._native_sources(clock, os.urandom)
    assert random_data.counter == 0


@dataclass
class _FailureData:
    error: RuntimeError | AttributeError
    armed: bool = False
    calls: int = 0

    def consume(self) -> None:
        if self.armed:
            self.calls += 1
            raise self.error


class _FailureClock(ManualClock):
    def __init__(self, failure: _FailureData) -> None:
        super().__init__(original.START_MS * NS_PER_MS)
        self.failure = failure

    def now_utc_ns(self) -> int:
        self.failure.consume()
        return super().now_utc_ns()


@pytest.mark.parametrize("changing", ["clock", "random"])
@pytest.mark.parametrize("error_kind", ["runtime", "attribute"])
def test_callback_primary_error_preserves_notes_state_and_healthy_recovery(
    source_root: Path, changing: str, error_kind: str
) -> None:
    error = (
        RuntimeError("ORIGINAL_CALLBACK_DATA")
        if error_kind == "runtime"
        else AttributeError("ORIGINAL_CALLBACK_DATA")
    )
    error.add_note("ORIGINAL_NOTE_DATA")
    failure = _FailureData(error)
    clock = (
        _FailureClock(failure)
        if changing == "clock"
        else ManualClock(original.START_MS * NS_PER_MS)
    )
    random_data = original.RandomData()

    def random_bytes(length: int) -> bytes:
        if changing == "random":
            failure.consume()
        return random_data(length)

    with DeviceCustody.create_owned(source_root, clock, random_bytes=random_bytes) as store:
        initial = store.issue_pairing()
        before = original._dc_files(source_root)
        failure.armed = True
        with pytest.raises((RuntimeError, AttributeError)) as raised:
            store.issue_pairing()
        assert raised.value is error
        assert original._dc_files(source_root) == before
        assert failure.calls == 1
        assert error.__notes__ == ["ORIGINAL_NOTE_DATA"]
        failure.armed = False
        store.records()
    with DeviceCustody.open_owned(source_root, clock, random_bytes=random_bytes) as healthy:
        resumed = healthy.issue_pairing()
    assert resumed.issued_ms == initial.issued_ms


def test_actual_owned_device_consumes_slotted_entropy_source(source_root: Path) -> None:
    clock = ManualClock(original.START_MS * NS_PER_MS)
    random_data = original.RandomData()
    with DeviceCustody.create_owned(source_root, clock, random_bytes=random_data) as store:
        issued = store.issue_pairing()
    assert issued.issued_ms == original.START_MS
    assert random_data.counter == 1


def test_device_sources_pins_its_subject_constants() -> None:
    assert NS_PER_MS == 1000000
