"""Additional DC01 consumption controls; synthetic source/ordinary-uid DATA only.

No control runs as portal uid1002, calls the host clock or authenticates an
external operator. The native-source predicate is checked separately from the
actual-uid production factory, whose deployment remains unqualified.
"""

from __future__ import annotations

import inspect
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from types import FunctionType, GetSetDescriptorType, MethodType
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_devices as original
from trader_dash import _device_sources as source
from trader_dash.devices import CustodyHeldError, DeviceCustody
from trader_domain import clock as clock_module
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock

if TYPE_CHECKING:
    from types import FrameType


def _replacement_clock(_owner: ManualClock) -> int:
    return 0


def _replacement_random(_owner: original.RandomData, length: int) -> bytes:
    return b"D" * length


def _refused(store: DeviceCustody) -> CustodyHeldError | None:
    try:
        store.issue_pairing()
    except CustodyHeldError as error:
        return error
    return None


@pytest.fixture
def source_root(tmp_path: Path) -> Path:
    root = tmp_path / "during-consumption-DATA"
    root.mkdir(mode=original.PRIVATE_DIRECTORY)
    root.chmod(original.PRIVATE_DIRECTORY)
    return root


def _original_operation(
    clock: ManualClock, random_data: original.RandomData, changing: str
) -> tuple[object, FunctionType, FunctionType]:
    owner = clock if changing == "clock" else random_data
    method = clock.now_utc_ns if changing == "clock" else random_data.__call__
    assert type(method) is MethodType
    assert method.__self__ is owner
    definition = method.__func__
    assert isinstance(definition, FunctionType)
    defining = (
        ManualClock.__dict__["now_utc_ns"]
        if changing == "clock"
        else original.RandomData.__dict__["__call__"]
    )
    assert definition is defining
    filename = clock_module.__file__ if changing == "clock" else original.__file__
    assert filename is not None
    assert Path(definition.__code__.co_filename).resolve() == Path(filename).resolve()
    replacement = _replacement_clock if changing == "clock" else _replacement_random
    assert isinstance(replacement, FunctionType)
    return owner, definition, replacement


@pytest.mark.parametrize("changing", ["clock", "random"])
@pytest.mark.parametrize("mutation", ["owner", "code"])
def test_original_consumption_checks_sources_after_the_actual_call(
    source_root: Path, changing: str, mutation: str
) -> None:
    root = source_root
    clock = ManualClock(original.START_MS * NS_PER_MS)
    random_data = original.RandomData()
    replacement_clock = ManualClock(original.START_MS * NS_PER_MS)
    replacement_random = original.RandomData()
    owner, definition, replacement_definition = _original_operation(clock, random_data, changing)
    original_code = definition.__code__
    calls: list[str] = []
    previous_profile = sys.getprofile()
    with DeviceCustody.create_owned(root, clock, random_bytes=random_data) as store:
        initial = store.issue_pairing()
        before = original._dc_files(root)
        counter_before = random_data.counter

        def observe(frame: FrameType, event: str, _argument: object) -> None:
            if event != "call":
                return
            if frame.f_code is replacement_definition.__code__:
                calls.append("SUBSTITUTED_OPERATION_DATA")
            if frame.f_code is original_code and frame.f_locals.get("self") is owner:
                calls.append("ORIGINAL_OPERATION_DATA")
                if mutation == "code":
                    definition.__code__ = replacement_definition.__code__
                elif changing == "clock":
                    vars(store)["_clock"] = replacement_clock
                else:
                    vars(store)["_random_bytes"] = replacement_random

        sys.setprofile(observe)
        try:
            refusal = _refused(store)
            after = original._dc_files(root)
            counter_after = random_data.counter
            observed = tuple(calls)
        finally:
            sys.setprofile(previous_profile)
            definition.__code__ = original_code
            vars(store)["_clock"] = clock
            vars(store)["_random_bytes"] = random_data
        try:
            store.records()
        except CustodyHeldError as error:
            latched: CustodyHeldError | None = error
        else:
            latched = None
        restored = (
            sys.getprofile() is previous_profile,
            definition.__code__ is original_code,
            store._clock is clock,
            store._random_bytes is random_data,
        )
    # Reach the healthy SAME-files control before checking any failure oracle.
    healthy, healthy_before, healthy_after = original._dc_healthy_reopen(root, clock, random_data)
    assert healthy.issued_ms == initial.issued_ms
    assert healthy_after == healthy_before + 1
    assert all(restored)
    assert (type(refusal), type(latched), observed, before == after) == (
        CustodyHeldError,
        CustodyHeldError,
        ("ORIGINAL_OPERATION_DATA",),
        True,
    )
    assert counter_after == counter_before + (changing == "random")


@pytest.mark.parametrize(
    "substitution", ["manual_clock", "random_callback", "clock_namespace", "random_namespace"]
)
def test_native_source_predicate_is_current_without_reading_clock_or_claiming_uid(
    substitution: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # This source-only predicate is not the production factory/uid check.
    clock = SystemClock()
    native_random = os.urandom
    supplied_clock = ManualClock(0) if substitution == "manual_clock" else clock
    random_data = original.RandomData()
    supplied_random = random_data if substitution == "random_callback" else native_random
    original_method = SystemClock.now_utc_ns
    assert type(original_method) is FunctionType
    original_code = original_method.__code__
    calls: list[str] = []
    previous_profile = sys.getprofile()

    def observe(frame: FrameType, event: str, _argument: object) -> None:
        if event == "call" and frame.f_code is original_code:
            calls.append("HOST_CLOCK_CALLED_DATA")

    with monkeypatch.context() as changed:
        if substitution == "clock_namespace":
            changed.setattr(clock_module, "SystemClock", ManualClock)
        elif substitution == "random_namespace":
            changed.setattr(os, "urandom", random_data)
        sys.setprofile(observe)
        try:
            try:
                source._native_sources(supplied_clock, supplied_random)
            except source._SourceChangedError as error:
                refusal: source._SourceChangedError | None = error
            else:
                refusal = None
        finally:
            sys.setprofile(previous_profile)
    # Observe the restored original predicate too, without reading host time.
    sys.setprofile(observe)
    try:
        source._native_sources(clock, native_random)
    finally:
        sys.setprofile(previous_profile)
    observed = tuple(calls)
    assert sys.getprofile() is previous_profile
    assert clock_module.SystemClock is SystemClock
    assert os.urandom is native_random
    assert SystemClock.now_utc_ns is original_method
    assert type(refusal) is source._SourceChangedError
    assert observed == ()
    assert random_data.counter == 0


@dataclass
class _FailureData:
    error: RuntimeError | AttributeError
    change_source: bool
    store: DeviceCustody | None = None
    armed: bool = False
    calls: int = 0

    def consume(self, changing: str) -> None:
        if self.armed:
            self.calls += 1
            assert self.store is not None
            if self.change_source:
                name = "_clock" if changing == "clock" else "_random_bytes"
                replacement = ManualClock(0) if changing == "clock" else original.RandomData()
                vars(self.store)[name] = replacement
            raise self.error


class _FailureClock(ManualClock):
    def __init__(self, failure: _FailureData) -> None:
        super().__init__(original.START_MS * NS_PER_MS)
        self.failure = failure

    def now_utc_ns(self) -> int:
        self.failure.consume("clock")
        return super().now_utc_ns()


@pytest.mark.parametrize("changing", ["clock", "random"])
@pytest.mark.parametrize("change_source", [False, True])
@pytest.mark.parametrize("error_kind", ["runtime", "attribute"])
def test_callback_primary_error_survives_postcheck_and_only_source_change_latches_hold(
    source_root: Path, changing: str, change_source: bool, error_kind: str
) -> None:
    error = (
        RuntimeError("ORIGINAL_CALLBACK_DATA")
        if error_kind == "runtime"
        else AttributeError("ORIGINAL_CALLBACK_DATA")
    )
    error.add_note("ORIGINAL_NOTE_DATA")
    failure = _FailureData(error, change_source)
    clock = (
        _FailureClock(failure)
        if changing == "clock"
        else ManualClock(original.START_MS * NS_PER_MS)
    )
    random_data = original.RandomData()

    def random_bytes(length: int) -> bytes:
        if changing == "random":
            failure.consume("random")
        return random_data(length)

    assert isinstance(random_bytes, FunctionType)
    assert Path(random_bytes.__code__.co_filename).resolve() == Path(__file__).resolve()
    with DeviceCustody.create_owned(source_root, clock, random_bytes=random_bytes) as store:
        failure.store = store
        initial = store.issue_pairing()
        before = original._dc_files(source_root)
        failure.armed = True
        try:
            store.issue_pairing()
        except (RuntimeError, AttributeError) as caught:
            primary: RuntimeError | AttributeError | None = caught
        else:
            primary = None
        after = original._dc_files(source_root)
        notes = tuple(getattr(primary, "__notes__", ()))
        calls = failure.calls
        failure.armed = False
        vars(store)["_clock"] = clock
        vars(store)["_random_bytes"] = random_bytes
        try:
            store.records()
        except CustodyHeldError as caught_hold:
            future: CustodyHeldError | None = caught_hold
        else:
            future = None
    with DeviceCustody.open_owned(source_root, clock, random_bytes=random_bytes) as healthy:
        resumed = healthy.issue_pairing()
    assert resumed.issued_ms == initial.issued_ms
    assert primary is error
    assert before == after
    assert calls == 1
    assert notes == (
        ("ORIGINAL_NOTE_DATA", "CUSTODY_SOURCE_POSTCHECK_HOLD")
        if change_source
        else ("ORIGINAL_NOTE_DATA",)
    )
    assert (type(future) if future is not None else None) is (
        CustodyHeldError if change_source else None
    )


@pytest.mark.parametrize("changing", ["clock", "random"])
def test_deleted_defining_operation_is_typed_refusal_and_stays_held_after_restoration(
    source_root: Path, changing: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(original.START_MS * NS_PER_MS)
    random_data = original.RandomData()
    owner, definition, _replacement = _original_operation(clock, random_data, changing)
    original_code = definition.__code__
    name = "now_utc_ns" if changing == "clock" else "__call__"
    calls: list[str] = []
    previous_profile = sys.getprofile()

    def observe(frame: FrameType, event: str, _argument: object) -> None:
        if (
            event == "call"
            and frame.f_code is original_code
            and frame.f_locals.get("self") is owner
        ):
            calls.append("DELETED_OPERATION_CALLED_DATA")

    with DeviceCustody.create_owned(source_root, clock, random_bytes=random_data) as store:
        initial = store.issue_pairing()
        before = original._dc_files(source_root)
        with monkeypatch.context() as changed:
            changed.delattr(type(owner), name)
            sys.setprofile(observe)
            try:
                try:
                    store.issue_pairing()
                except (CustodyHeldError, AttributeError) as caught:
                    refusal: CustodyHeldError | AttributeError | None = caught
                else:
                    refusal = None
                after = original._dc_files(source_root)
                observed = tuple(calls)
            finally:
                sys.setprofile(previous_profile)
        restored = getattr(type(owner), name) is definition
        try:
            store.records()
        except CustodyHeldError as caught_hold:
            future: CustodyHeldError | None = caught_hold
        else:
            future = None
    healthy, healthy_before, healthy_after = original._dc_healthy_reopen(
        source_root, clock, random_data
    )
    assert healthy.issued_ms == initial.issued_ms
    assert healthy_after == healthy_before + 1
    assert restored
    assert sys.getprofile() is previous_profile
    assert (type(refusal), type(future), observed, before == after) == (
        CustodyHeldError,
        CustodyHeldError,
        (),
        True,
    )


def test_normal_callback_source_refusal_does_not_annotate_callers_handled_error(
    source_root: Path,
) -> None:
    clock = ManualClock(original.START_MS * NS_PER_MS)
    random_data = original.RandomData()
    owner, definition, _replacement = _original_operation(clock, random_data, "clock")
    original_code = definition.__code__
    ambient = RuntimeError("OUTER_HANDLER_DATA")
    calls: list[str] = []
    previous_profile = sys.getprofile()
    with DeviceCustody.create_owned(source_root, clock, random_bytes=random_data) as store:
        initial = store.issue_pairing()
        before = original._dc_files(source_root)

        def observe(frame: FrameType, event: str, _argument: object) -> None:
            if (
                event == "call"
                and frame.f_code is original_code
                and frame.f_locals.get("self") is owner
            ):
                calls.append("ORIGINAL_CLOCK_DATA")
                vars(store)["_clock"] = ManualClock(0)

        try:
            raise ambient
        except RuntimeError:
            sys.setprofile(observe)
            try:
                refusal = _refused(store)
                after = original._dc_files(source_root)
            finally:
                sys.setprofile(previous_profile)
                vars(store)["_clock"] = clock
        notes = tuple(getattr(ambient, "__notes__", ()))
        try:
            store.records()
        except CustodyHeldError as caught:
            future: CustodyHeldError | None = caught
        else:
            future = None
    healthy, healthy_before, healthy_after = original._dc_healthy_reopen(
        source_root, clock, random_data
    )
    assert healthy.issued_ms == initial.issued_ms
    assert healthy_after == healthy_before + 1
    assert sys.getprofile() is previous_profile
    assert (type(refusal), type(future), tuple(calls), before == after, notes) == (
        CustodyHeldError,
        CustodyHeldError,
        ("ORIGINAL_CLOCK_DATA",),
        True,
        (),
    )


def test_original_slotted_entropy_capture_uses_instance_storage_not_type_metadata() -> None:
    clock = ManualClock(original.START_MS * NS_PER_MS)
    random_data = original.RandomData()
    assert "__dict__" not in original.RandomData.__dict__
    metadata = inspect.getattr_static(type(random_data), "__dict__")
    assert type(metadata) is GetSetDescriptorType
    assert metadata.__objclass__ is type
    with pytest.raises(TypeError):
        metadata.__get__(random_data, type(random_data))
    absent = object()
    assert inspect.getattr_static(random_data, "__dict__", absent) is absent
    # The genuine original constructor capsule must accept this ordinary DATA
    # source. No file, host reading or production identity is supplied here.
    captured = source._Sources.capture(clock, random_data)
    captured.check(clock, random_data)
    observed_time = captured.read_clock()
    observed_random = captured.read_random(5)
    captured.check(clock, random_data)
    assert observed_time == original.START_MS * NS_PER_MS
    assert type(observed_random) is bytes
    assert len(observed_random) == 5
    assert random_data.counter == 1


def test_device_sources_pins_its_subject_constants() -> None:
    assert NS_PER_MS == 1000000
