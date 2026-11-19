"""Linux custody with actual owned files/FDs; ordinary uid mechanics are DATA.

These controls do not authenticate an external operator, an HTTP request, the
production uid1002 service or any Root/SafeBox peer. All raw material below is
synthetic and stays inside the test's own temporary directory.
"""

from __future__ import annotations

import fcntl
import os
import stat
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import FunctionType, MethodType
from typing import TYPE_CHECKING

import pytest

from trader_dash.devices import (
    PORTAL_UID,
    CustodyBusyError,
    CustodyHeldError,
    DeviceCredentials,
    DeviceCustody,
    DeviceLimitRefusedError,
    IssuedPairing,
    PairingRefusedError,
    create_portal_devices,
    open_portal_devices,
)
from trader_domain import clock as clock_source
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.portal_devices import (
    DEFAULT_DEVICE_POLICY,
    DeviceStatus,
    PairOutcome,
    device_status,
    token_digest,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import FrameType

START_MS = 1_800_000_000_000
ONE_SECOND_MS = 1000
PRIVATE_DIRECTORY = 0o700
PRIVATE_FILE = 0o600


@dataclass(slots=True)
class RandomData:
    counter: int = 0

    def __call__(self, length: int) -> bytes:
        self.counter += 1
        return bytes((self.counter,)) * length


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(START_MS * NS_PER_MS)


@pytest.fixture
def random_data() -> RandomData:
    return RandomData()


@pytest.fixture
def custody_root(tmp_path: Path) -> Path:
    root = tmp_path / "owned-portal-device-DATA"
    root.mkdir(mode=PRIVATE_DIRECTORY)
    root.chmod(PRIVATE_DIRECTORY)
    return root


@pytest.fixture
def custody(
    custody_root: Path, clock: ManualClock, random_data: RandomData
) -> Iterator[DeviceCustody]:
    with DeviceCustody.create_owned(custody_root, clock, random_bytes=random_data) as store:
        yield store


def _paired(store: DeviceCustody) -> tuple[IssuedPairing, DeviceCredentials]:
    issued = store.issue_pairing()
    return issued, store.pair(issued.code)


def test_actual_private_hash_only_state_and_redacted_immediate_replies(
    custody_root: Path, custody: DeviceCustody
) -> None:
    issued, credentials = _paired(custody)
    raw = (custody_root / "devices.json").read_bytes()
    for private in (issued.code, credentials.token, credentials.csrf):
        assert private.encode("ascii") not in raw
        assert private not in repr(issued)
        assert private not in repr(credentials)
    for name in ("devices.json", "devices.lock"):
        info = (custody_root / name).stat()
        assert stat.S_ISREG(info.st_mode)
        assert stat.S_IMODE(info.st_mode) == PRIVATE_FILE
        assert info.st_nlink == 1
        assert info.st_uid == os.geteuid()
        assert info.st_gid == os.getegid()
    record = custody.lookup(credentials.token)
    assert record is not None
    assert record.token_digest == token_digest(credentials.token)
    assert record.paired_ms == record.last_seen_ms == START_MS
    assert custody.check_csrf(credentials.token, credentials.csrf)
    assert issued.expires_ms - issued.issued_ms == DEFAULT_DEVICE_POLICY.pair_code_ttl_ms


def test_restart_retains_device_csrf_and_consumed_original_code(
    custody_root: Path, clock: ManualClock, random_data: RandomData
) -> None:
    with DeviceCustody.create_owned(custody_root, clock, random_bytes=random_data) as first:
        issued, credentials = _paired(first)
        records, revision = first.records(), first.revision()
    with DeviceCustody.open_owned(custody_root, clock, random_bytes=random_data) as restored:
        assert restored.records() == records
        assert restored.revision() == revision
        assert restored.lookup(credentials.token) == records[0]
        assert restored.check_csrf(credentials.token, credentials.csrf)
        with pytest.raises(PairingRefusedError) as refusal:
            restored.pair(issued.code)
        assert refusal.value.outcome is PairOutcome.REPLAYED
        assert issued.code not in str(refusal.value)
        assert restored.revision() == revision


def test_real_code_expires_at_original_ten_minute_boundary(
    custody: DeviceCustody, clock: ManualClock
) -> None:
    issued = custody.issue_pairing()
    clock.advance_ns(DEFAULT_DEVICE_POLICY.pair_code_ttl_ms * NS_PER_MS)
    with pytest.raises(PairingRefusedError) as refusal:
        custody.pair(issued.code)
    assert refusal.value.outcome is PairOutcome.EXPIRED
    assert custody.records() == ()


def test_actual_global_failures_and_lockout_survive_restart_and_reissue(
    custody_root: Path, clock: ManualClock, random_data: RandomData
) -> None:
    with DeviceCustody.create_owned(custody_root, clock, random_bytes=random_data) as first:
        first.issue_pairing()
        for _ in range(DEFAULT_DEVICE_POLICY.pair_max_failures):
            with pytest.raises(PairingRefusedError) as refusal:
                first.pair("not a valid code")
            assert refusal.value.outcome is PairOutcome.WRONG
    with DeviceCustody.open_owned(custody_root, clock, random_bytes=random_data) as restored:
        reissued = restored.issue_pairing()
        with pytest.raises(PairingRefusedError) as refusal:
            restored.pair(reissued.code)
        assert refusal.value.outcome is PairOutcome.LOCKED_OUT
        assert restored.records() == ()
        clock.advance_ns(DEFAULT_DEVICE_POLICY.pair_lockout_ms * NS_PER_MS)
        # The code issued at lockout start expired before the longer lockout;
        # an honestly newly issued code is needed after the exact unlock boundary.
        fresh = restored.issue_pairing()
        credentials = restored.pair(fresh.code)
        assert restored.lookup(credentials.token) is not None


def test_retained_active_device_cap_refuses_without_eviction_and_consumes_the_code(
    custody: DeviceCustody,
) -> None:
    credentials = [_paired(custody)[1] for _ in range(DEFAULT_DEVICE_POLICY.max_devices)]
    original = custody.records()
    limited = custody.issue_pairing()
    with pytest.raises(DeviceLimitRefusedError, match="DEVICE_LIMIT"):
        custody.pair(limited.code)
    assert custody.records() == original
    with pytest.raises(PairingRefusedError) as refusal:
        custody.pair(limited.code)
    assert refusal.value.outcome is PairOutcome.REPLAYED
    assert custody.revoke(token_digest(credentials[0].token))
    added = _paired(custody)[1]
    assert custody.lookup(added.token) is not None
    assert len(custody.records()) == DEFAULT_DEVICE_POLICY.max_devices + 1


def test_each_live_owner_observes_durable_revocation_and_lifecycle_revision(
    custody_root: Path, custody: DeviceCustody, clock: ManualClock
) -> None:
    _issued, credentials = _paired(custody)
    with DeviceCustody.open_owned(custody_root, clock) as second:
        before = second.revision()
        assert second.lookup(credentials.token) is not None
        assert custody.revoke(token_digest(credentials.token))
        assert second.revision() > before
        assert second.lookup(credentials.token) is None
        assert not second.check_csrf(credentials.token, credentials.csrf)
        assert second.records()[0].revoked
        assert not second.revoke(token_digest(credentials.token))


def test_csrf_is_bound_to_current_device_and_rotation_survives_restart(
    custody_root: Path, clock: ManualClock, random_data: RandomData
) -> None:
    with DeviceCustody.create_owned(custody_root, clock, random_bytes=random_data) as store:
        first, second = _paired(store)[1], _paired(store)[1]
        assert not store.check_csrf(first.token, second.csrf)
        assert not store.check_csrf(second.token, first.csrf)
        rotated = store.rotate_csrf(first.token)
        assert rotated is not None
        assert not store.check_csrf(first.token, first.csrf)
        assert store.check_csrf(first.token, rotated)
    with DeviceCustody.open_owned(custody_root, clock) as restored:
        assert restored.check_csrf(first.token, rotated)
        assert not restored.check_csrf(first.token, first.csrf)
        assert restored.check_csrf(second.token, second.csrf)


def test_lookup_does_not_refresh_idle_but_admitted_seen_is_durable(
    custody_root: Path, custody: DeviceCustody, clock: ManualClock
) -> None:
    credentials = _paired(custody)[1]
    before = custody.revision()
    clock.advance_ns(ONE_SECOND_MS * NS_PER_MS)
    record = custody.lookup(credentials.token)
    assert record is not None
    assert record.last_seen_ms == START_MS
    assert custody.revision() == before
    changed = custody.seen(credentials.token)
    assert changed is not None
    assert changed.last_seen_ms == START_MS + ONE_SECOND_MS
    with DeviceCustody.open_owned(custody_root, clock) as restored:
        assert restored.lookup(credentials.token) == changed


@pytest.mark.parametrize("expiry", ["idle", "maximum"])
def test_real_file_lifecycle_enforces_idle_and_maximum_even_after_activity(
    custody: DeviceCustody, clock: ManualClock, expiry: str
) -> None:
    credentials = _paired(custody)[1]
    policy = DEFAULT_DEVICE_POLICY
    if expiry == "maximum":
        elapsed = 0
        while elapsed + policy.device_idle_ms - 1 < policy.device_max_ms:
            step = policy.device_idle_ms - 1
            clock.advance_ns(step * NS_PER_MS)
            elapsed += step
            assert custody.seen(credentials.token) is not None
        clock.advance_ns((policy.device_max_ms - elapsed) * NS_PER_MS)
    else:
        clock.advance_ns(policy.device_idle_ms * NS_PER_MS)
    original = custody.records()[0]
    status = DeviceStatus.MAX_EXPIRED if expiry == "maximum" else DeviceStatus.IDLE_EXPIRED
    assert device_status(original, clock.now_utc_ns() // NS_PER_MS) is status
    assert custody.lookup(credentials.token) is None
    assert not custody.check_csrf(credentials.token, credentials.csrf)
    assert custody.seen(credentials.token) is None


def test_actual_file_lock_refuses_concurrent_consumption_then_recovers_without_reset(
    custody_root: Path, custody: DeviceCustody
) -> None:
    credentials = _paired(custody)[1]
    descriptor = os.open(custody_root / "devices.lock", os.O_RDWR | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(CustodyBusyError, match="CUSTODY_BUSY"):
            custody.lookup(credentials.token)
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        assert custody.lookup(credentials.token) is not None
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("shape", ["symlink", "hardlink", "fifo"])
def test_existing_state_refuses_real_unsafe_file_shapes_without_following_or_blocking(
    custody_root: Path, tmp_path: Path, clock: ManualClock, shape: str
) -> None:
    with DeviceCustody.create_owned(custody_root, clock):
        pass
    target = custody_root / "devices.json"
    retained = tmp_path / "retained-state-DATA"
    target.rename(retained)
    original = retained.read_bytes()
    if shape == "symlink":
        target.symlink_to(retained)
    elif shape == "hardlink":
        target.hardlink_to(retained)
    else:
        os.mkfifo(target, PRIVATE_FILE)
    with pytest.raises(CustodyHeldError):
        DeviceCustody.open_owned(custody_root, clock)
    assert retained.read_bytes() == original


def test_a_symlink_directory_is_refused_before_creating_any_custody_file(
    custody_root: Path, tmp_path: Path, clock: ManualClock
) -> None:
    alias = tmp_path / "alias-DATA"
    alias.symlink_to(custody_root, target_is_directory=True)
    with pytest.raises(CustodyHeldError):
        DeviceCustody.create_owned(alias, clock)
    assert tuple(custody_root.iterdir()) == ()


@pytest.mark.parametrize("kind", ["directory_mode", "state_mode", "state_missing", "interrupted"])
def test_restart_refuses_unsafe_or_incomplete_existing_custody_without_reinitializing(
    custody_root: Path, clock: ManualClock, kind: str
) -> None:
    with DeviceCustody.create_owned(custody_root, clock):
        pass
    state = custody_root / "devices.json"
    if kind == "directory_mode":
        custody_root.chmod(0o755)
    elif kind == "state_mode":
        state.chmod(0o644)
    elif kind == "state_missing":
        state.unlink()
    else:
        (custody_root / "devices.next").write_bytes(b"retained interrupted DATA")
    before = {path.name: path.read_bytes() for path in custody_root.iterdir()}
    with pytest.raises(CustodyHeldError):
        DeviceCustody.open_owned(custody_root, clock)
    assert {path.name: path.read_bytes() for path in custody_root.iterdir()} == before
    assert stat.S_IMODE(custody_root.stat().st_mode) == (
        0o755 if kind == "directory_mode" else PRIVATE_DIRECTORY
    )


def test_renamed_root_or_replaced_lock_is_not_the_stores_original_authority(
    custody_root: Path, custody: DeviceCustody, tmp_path: Path
) -> None:
    credentials = _paired(custody)[1]
    retained = tmp_path / "original-root-DATA"
    custody_root.rename(retained)
    custody_root.mkdir(mode=PRIVATE_DIRECTORY)
    before = (retained / "devices.json").read_bytes()
    with pytest.raises(CustodyHeldError):
        custody.lookup(credentials.token)
    assert tuple(custody_root.iterdir()) == ()
    assert (retained / "devices.json").read_bytes() == before


def test_same_owner_lock_replacement_is_refused_at_later_consumption(
    custody_root: Path, custody: DeviceCustody, tmp_path: Path
) -> None:
    credentials = _paired(custody)[1]
    original = tmp_path / "original-lock-DATA"
    (custody_root / "devices.lock").rename(original)
    replacement = custody_root / "devices.lock"
    replacement.touch(mode=PRIVATE_FILE)
    with pytest.raises(CustodyHeldError):
        custody.lookup(credentials.token)
    assert original.read_bytes() == replacement.read_bytes() == b""


@pytest.mark.parametrize("stage", ["temporary", "directory"])
def test_actual_fsync_failure_returns_no_new_credentials_and_latches_hold(
    custody_root: Path,
    custody: DeviceCustody,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    issued = custody.issue_pairing()
    original_fsync = os.fsync

    def fail_selected(descriptor: int) -> None:
        info = os.fstat(descriptor)
        selected = (
            stat.S_ISREG(info.st_mode) if stage == "temporary" else stat.S_ISDIR(info.st_mode)
        )
        if selected:
            raise OSError("synthetic fsync failure DATA")
        original_fsync(descriptor)

    with monkeypatch.context() as changed:
        changed.setattr(os, "fsync", fail_selected)
        with pytest.raises(CustodyHeldError):
            custody.pair(issued.code)
    with pytest.raises(CustodyHeldError):
        custody.records()
    raw = (custody_root / "devices.json").read_bytes()
    assert issued.code.encode("ascii") not in raw


def test_clock_reversal_holds_without_refreshing_a_device(
    custody: DeviceCustody, clock: ManualClock
) -> None:
    credentials = _paired(custody)[1]
    clock.step_utc_ns(-NS_PER_MS)
    with pytest.raises(CustodyHeldError):
        custody.lookup(credentials.token)


def test_close_never_closes_a_foreign_descriptor_reused_at_its_old_number(
    custody_root: Path, tmp_path: Path, clock: ManualClock
) -> None:
    store = DeviceCustody.create_owned(custody_root, clock)
    descriptor = os.open(
        tmp_path / "foreign-descriptor-DATA", os.O_RDWR | os.O_CREAT | os.O_EXCL, PRIVATE_FILE
    )
    reused = store._lock
    try:
        assert descriptor != reused
        os.dup2(descriptor, reused, inheritable=False)
        with pytest.raises(CustodyHeldError):
            store.records()
        with pytest.raises(CustodyHeldError):
            store.close()
        assert os.write(reused, b"still owned by this test") > 0
    finally:
        os.close(reused)
        os.close(descriptor)


def test_production_factories_require_actual_portal_uid_before_real_device_path_io(
    clock: ManualClock,
) -> None:
    assert os.getresuid() != (PORTAL_UID,) * 3
    with pytest.raises(CustodyHeldError, match="PORTAL_UID_1002_REQUIRED"):
        create_portal_devices(clock)
    with pytest.raises(CustodyHeldError, match="PORTAL_UID_1002_REQUIRED"):
        open_portal_devices(clock)


def test_malformed_possession_is_refused_without_mutating_current_records(
    custody: DeviceCustody,
) -> None:
    _issued, credentials = _paired(custody)
    assert custody.lookup("not a canonical token") is None
    assert not custody.check_csrf(credentials.token, "not a canonical csrf token")
    assert not custody.check_csrf("not a canonical token", credentials.csrf)
    assert custody.lookup(credentials.token) is not None
    state = custody.records()
    assert len(state) == 1
    assert not custody.revoke("caller supplied device_id")
    assert custody.records() == state


# DC-01: original-owner/operation substitution, not a production Clock/RNG probe.


def _dc_bound_definition(
    operation: object, owner: object, defining: object, filename: str
) -> FunctionType:
    assert isinstance(operation, MethodType)
    assert operation.__self__ is owner
    definition = operation.__func__
    assert isinstance(definition, FunctionType)
    assert definition is defining
    assert Path(definition.__code__.co_filename).resolve() == Path(filename).resolve()
    return definition


def _dc_files(root: Path) -> dict[str, tuple[bytes, tuple[int, ...]]]:
    result: dict[str, tuple[bytes, tuple[int, ...]]] = {}
    for path in root.iterdir():
        info = path.lstat()
        result[path.name] = (
            path.read_bytes(),
            (
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_uid,
                info.st_gid,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            ),
        )
    return result


def _dc_try_issuance(store: DeviceCustody) -> CustodyHeldError | None:
    try:
        store.issue_pairing()
    except CustodyHeldError as error:
        return error
    return None


@contextmanager
def _dc_clock_substitution(
    store: DeviceCustody,
    clock: ManualClock,
    attack: str,
    calls: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    original = clock.now_utc_ns
    assert clock_source.__file__ is not None
    definition = _dc_bound_definition(
        original, clock, ManualClock.__dict__["now_utc_ns"], clock_source.__file__
    )
    replacement = ManualClock(original())
    previous_profile = sys.getprofile()

    def profile(frame: FrameType, event: str, _arg: object) -> None:
        if (
            event == "call"
            and frame.f_code is definition.__code__
            and frame.f_locals.get("self") is replacement
        ):
            calls.append("CLOCK_OWNER_DATA")

    def instance_operation() -> int:
        calls.append("CLOCK_INSTANCE_OPERATION_DATA")
        return original()

    def defining_operation(owner: ManualClock) -> int:
        assert owner is clock
        calls.append("CLOCK_DEFINING_OPERATION_DATA")
        return original()

    with monkeypatch.context() as changed:
        if attack == "owner":
            changed.setitem(vars(store), "_clock", replacement)
            sys.setprofile(profile)
        elif attack == "instance_operation":
            assert "now_utc_ns" not in vars(clock)
            changed.setitem(vars(clock), "now_utc_ns", instance_operation)
        else:
            assert attack == "defining_operation"
            changed.setattr(ManualClock, "now_utc_ns", defining_operation)
        try:
            yield
        finally:
            # The observer changes no return value and is removed before any
            # healthy continuation. Restore the precise prior current-thread hook.
            sys.setprofile(previous_profile)


@contextmanager
def _dc_rng_substitution(
    store: DeviceCustody,
    random_data: RandomData,
    attack: str,
    calls: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    original = random_data.__call__
    _dc_bound_definition(original, random_data, RandomData.__dict__["__call__"], __file__)

    def callback(length: int) -> bytes:
        calls.append("RNG_CALLBACK_DATA")
        return original(length)

    def defining_operation(owner: RandomData, length: int) -> bytes:
        assert owner is random_data
        calls.append("RNG_DEFINING_OPERATION_DATA")
        return original(length)

    with monkeypatch.context() as changed:
        if attack == "callback":
            changed.setitem(vars(store), "_random_bytes", callback)
        else:
            assert attack == "defining_operation"
            changed.setattr(RandomData, "__call__", defining_operation)
        yield


def _dc_healthy_reopen(
    root: Path, clock: ManualClock, random_data: RandomData
) -> tuple[IssuedPairing, int, int]:
    counter_before = random_data.counter
    with DeviceCustody.open_owned(root, clock, random_bytes=random_data) as original:
        issued = original.issue_pairing()
    return issued, counter_before, random_data.counter


@pytest.mark.parametrize("attack", ["owner", "instance_operation", "defining_operation"])
def test_clock_source_replacement_is_refused_before_call_or_state_effect(
    custody_root: Path,
    clock: ManualClock,
    random_data: RandomData,
    monkeypatch: pytest.MonkeyPatch,
    attack: str,
) -> None:
    calls: list[str] = []
    original_definition = ManualClock.__dict__["now_utc_ns"]
    profile_before = sys.getprofile()
    with DeviceCustody.create_owned(custody_root, clock, random_bytes=random_data) as store:
        initial = store.issue_pairing()
        before = _dc_files(custody_root)
        counter_before = random_data.counter
        with _dc_clock_substitution(store, clock, attack, calls, monkeypatch):
            refusal = _dc_try_issuance(store)
            after = _dc_files(custody_root)
            counter_after = random_data.counter
            called = tuple(calls)
        owner_restored = store._clock is clock
        definition_restored = ManualClock.__dict__["now_utc_ns"] is original_definition
        instance_restored = "now_utc_ns" not in vars(clock)
        profile_restored = sys.getprofile() is profile_before
    # A held original object need not become usable again: restore actual inputs,
    # close it and reopen the SAME real files for the honest positive control.
    healthy, healthy_before, healthy_after = _dc_healthy_reopen(custody_root, clock, random_data)
    assert healthy.issued_ms == initial.issued_ms == START_MS
    assert healthy_after == healthy_before + 1
    assert owner_restored
    assert definition_restored
    assert instance_restored
    assert profile_restored
    assert (type(refusal), called, before == after, counter_after == counter_before) == (
        CustodyHeldError,
        (),
        True,
        True,
    )


@pytest.mark.parametrize("attack", ["callback", "defining_operation"])
def test_rng_source_replacement_is_refused_before_call_or_state_effect(
    custody_root: Path,
    clock: ManualClock,
    random_data: RandomData,
    monkeypatch: pytest.MonkeyPatch,
    attack: str,
) -> None:
    calls: list[str] = []
    original_definition = RandomData.__dict__["__call__"]
    with DeviceCustody.create_owned(custody_root, clock, random_bytes=random_data) as store:
        initial = store.issue_pairing()
        before = _dc_files(custody_root)
        counter_before = random_data.counter
        with _dc_rng_substitution(store, random_data, attack, calls, monkeypatch):
            refusal = _dc_try_issuance(store)
            after = _dc_files(custody_root)
            counter_after = random_data.counter
            called = tuple(calls)
        owner_restored = store._random_bytes is random_data
        definition_restored = RandomData.__dict__["__call__"] is original_definition
    healthy, healthy_before, healthy_after = _dc_healthy_reopen(custody_root, clock, random_data)
    assert healthy.issued_ms == initial.issued_ms == START_MS
    assert healthy_after == healthy_before + 1
    assert owner_restored
    assert definition_restored
    assert (type(refusal), called, before == after, counter_after == counter_before) == (
        CustodyHeldError,
        (),
        True,
        True,
    )


def test_devices_pins_its_subject_constants() -> None:
    assert DeviceStatus.IDLE_EXPIRED.value == "IDLE_EXPIRED"
    assert DeviceStatus.MAX_EXPIRED.value == "MAX_EXPIRED"
