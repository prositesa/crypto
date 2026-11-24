"""Clock-domain DATA negatives and actual native kernel parity.

Synthetic mount/snapshot DATA below is never proof of CONFIG_TIME_NS, a real
mount, a target UID, an installed release or approval. The native parity control
does not patch its guard and has no skip, fallback or deselection route.
"""

from __future__ import annotations

import errno
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

import pytest
from deploy.router import brain_startup_coordinator as image

from tests.unit.service.test_brain_installation import _BOOT, _NOW, _projection
from trader.sys.service import brain_installation as core
from trader_domain.canonical_json import canonical_bytes

OWNERS = [core, image]
OFFSETS = b"monotonic           0         0\nboottime            0         0\n"
MOUNTS = b"1 0 0:1 / / rw - overlay overlay rw\n2 1 0:5 / /proc rw - proc proc rw\n"


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
def test_absence_snapshot_is_data_only_and_present_child_may_differ(module: ModuleType) -> None:
    assert module._clock_feature_domain((None, None, None), (None, None, None)) == "kernel-global"
    present = ("time:[12]", "time:[34]", OFFSETS)
    assert module._clock_feature_domain(present, present) == "time:[12]"


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
@pytest.mark.parametrize(
    "snapshot",
    [
        ("time:[12]", None, None),
        (None, "time:[12]", None),
        (None, None, OFFSETS),
        ("time:[12]", "time:[12]", None),
        ("time:[12]", None, OFFSETS),
        (None, "time:[12]", OFFSETS),
    ],
)
def test_partial_feature_presence_is_never_global(
    module: ModuleType, snapshot: tuple[str | None, str | None, bytes | None]
) -> None:
    with pytest.raises(module._ClockDomainError):
        module._clock_feature_domain(snapshot, snapshot)


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
@pytest.mark.parametrize(
    "after",
    [("time:[12]", "time:[12]", OFFSETS), (None, "time:[12]", None)],
)
def test_feature_mutation_during_snapshot_is_held(
    module: ModuleType, after: tuple[str | None, str | None, bytes | None]
) -> None:
    with pytest.raises(module._ClockDomainError):
        module._clock_feature_domain((None, None, None), after)


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
@pytest.mark.parametrize(
    "value", ["kernel-global", "time:[0]", "time:[-1]", "mnt:[12]", "time:[12]\n"]
)
def test_present_namespace_link_cannot_supply_a_global_literal_or_malformed_inode(
    module: ModuleType, value: str
) -> None:
    with pytest.raises(module._ClockDomainError):
        module._clock_ns_value(value, "time")


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
@pytest.mark.parametrize(
    "value",
    [
        b"",
        b"monotonic 0 0\n",
        b"monotonic 0 1000000000\nboottime 0 0\n",
        b"monotonic 0 -1\nboottime 0 0\n",
        b"monotonic 0 0\nmonotonic 0 0\n",
    ],
)
def test_present_offset_file_requires_both_closed_kernel_rows(
    module: ModuleType, value: bytes
) -> None:
    with pytest.raises(module._ClockDomainError):
        module._clock_offsets(value)


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
def test_mount_data_accepts_native_proc_root_and_unrelated_readonly_children(
    module: ModuleType,
) -> None:
    data = MOUNTS + b"3 2 0:5 /sys /proc/sys ro - proc proc rw\n"
    row = module._clock_mounts(data, 321, os.makedev(0, 5))
    assert row == (2, 1, (0, 5), "/", "/proc", "proc")
    assert module._clock_path(r"/some\040space/and\134slash") == "/some space/and\\slash"
    assert not module._clock_under("/proc/3210/ns", "/proc/321")


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
@pytest.mark.parametrize(
    "mountpoint",
    [
        "/proc/321",
        "/proc/321/ns",
        "/proc/321/ns/time",
        "/proc/321/timens_offsets",
        "/proc/321/mountinfo",
        "/proc/321/status",
        "/proc/self",
        "/proc/self/ns",
    ],
)
def test_mount_data_refuses_each_critical_override_even_on_same_proc_device(
    module: ModuleType, mountpoint: str
) -> None:
    data = MOUNTS + ("3 2 0:5 / " + mountpoint + " rw - proc proc rw\n").encode("ascii")
    with pytest.raises(module._ClockDomainError):
        module._clock_mounts(data, 321, os.makedev(0, 5))


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
@pytest.mark.parametrize(
    "data",
    [
        b"",
        MOUNTS.rstrip(b"\n"),
        MOUNTS + b"2 1 0:5 / /else rw - proc proc rw\n",
        MOUNTS + b"3 2 0:5 / /proc rw - proc proc rw\n",
        MOUNTS.replace(b"0:5 / /proc", b"0:5 /321 /proc"),
        MOUNTS.replace(b"- proc proc", b"- tmpfs none"),
        MOUNTS.replace(b"0:5 / /proc", b"0:6 / /proc"),
        MOUNTS.replace(b"/proc", b"/pr\\157c"),
        MOUNTS.replace(b"/proc", b"/proc/../proc"),
    ],
)
def test_malformed_partial_stacked_or_foreign_mount_data_is_held(
    module: ModuleType, data: bytes
) -> None:
    with pytest.raises(module._ClockDomainError):
        module._clock_mounts(data, 321, os.makedev(0, 5))


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
@pytest.mark.parametrize(
    "error_number",
    [
        errno.EPERM,
        errno.EACCES,
        errno.ENOTDIR,
        errno.ELOOP,
        errno.EXDEV,
        errno.ENOSYS,
        errno.EINVAL,
    ],
)
def test_only_native_lookup_enoent_can_mean_absent(module: ModuleType, error_number: int) -> None:
    def refused(_directory: int, _name: str, _flags: int) -> int:
        raise OSError(error_number, "synthetic lookup refusal")

    with pytest.raises(OSError, match="synthetic lookup refusal") as caught:
        module._clock_open_feature(99, "time", 0, refused)
    assert caught.value.errno == error_number


@pytest.mark.parametrize("module", OWNERS, ids=["core", "image"])
def test_enoent_after_successful_open_is_not_feature_absence(
    module: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "owned-file"
    path.write_bytes(b"fixture")
    descriptors: list[int] = []

    def opened(_directory: int, _name: str, _flags: int) -> int:
        descriptor = os.open(path, os.O_RDONLY)
        descriptors.append(descriptor)
        return descriptor

    def no_native_bypass(_descriptor: int) -> int:
        raise AssertionError("synthetic error case must never claim real proc type")

    def failed_read(_descriptor: int, _native: object) -> str:
        raise FileNotFoundError(errno.ENOENT, "synthetic post-open failure")

    monkeypatch.setattr(module, "_clock_link_fd", failed_read)
    with pytest.raises(FileNotFoundError):
        module._clock_features(99, 100, (no_native_bypass, opened))
    assert len(descriptors) == 1
    with pytest.raises(OSError, match="Bad file descriptor") as caught:
        os.fstat(descriptors[0])
    assert caught.value.errno == errno.EBADF


def test_global_projection_is_accepted_only_for_same_measured_consumer_context() -> None:
    value = _projection()
    value["time_namespace"] = "kernel-global"
    raw = canonical_bytes(value) + b"\n"
    assert core.decode_specs(
        raw, now_mono_ns=_NOW, boot_id=_BOOT, time_namespace="kernel-global", max_age_ms=300_000
    )
    with pytest.raises(core.InstallationUnavailableError, match="TIME_NAMESPACE"):
        core.decode_specs(
            raw, now_mono_ns=_NOW, boot_id=_BOOT, time_namespace="time:[12345]", max_age_ms=300_000
        )
    value["time_namespace"] = "time:[12345]"
    with pytest.raises(core.InstallationUnavailableError, match="TIME_NAMESPACE"):
        core.decode_specs(
            canonical_bytes(value) + b"\n",
            now_mono_ns=_NOW,
            boot_id=_BOOT,
            time_namespace="kernel-global",
            max_age_ms=300_000,
        )


@pytest.mark.parametrize(
    "context", ["GLOBAL", "kernel-global\n", "kernel-global:boot", "kernel-global "]
)
def test_global_aliases_are_not_new_projection_formats(context: str) -> None:
    value = _projection()
    value["time_namespace"] = context
    with pytest.raises(core.InstallationUnavailableError):
        core.decode_specs(
            canonical_bytes(value) + b"\n",
            now_mono_ns=_NOW,
            boot_id=_BOOT,
            time_namespace=context,
            max_age_ms=300_000,
        )


def test_global_mode_keeps_existing_boot_and_freshness_guards() -> None:
    value = _projection()
    value["time_namespace"] = "kernel-global"
    raw = canonical_bytes(value) + b"\n"
    with pytest.raises(core.InstallationUnavailableError, match="BOOT"):
        core.decode_specs(
            raw,
            now_mono_ns=_NOW,
            boot_id="ffffffff-ffff-ffff-ffff-ffffffffffff",
            time_namespace="kernel-global",
            max_age_ms=300_000,
        )
    with pytest.raises(core.InstallationUnavailableError, match="STALE"):
        core.decode_specs(
            raw,
            now_mono_ns=_NOW + 300_001 * 1_000_000,
            boot_id=_BOOT,
            time_namespace="kernel-global",
            max_age_ms=300_000,
        )


def test_actual_native_kernel_context_matches_core_and_image_without_fallback_or_skips() -> None:
    assert sys.platform == "linux"
    measured = core._time_namespace()
    assert image._time_namespace() == measured
    process = Path("/proc") / str(os.getpid())
    paths = (process / "ns/time", process / "ns/time_for_children", process / "timens_offsets")
    present: list[bool] = []
    for path in paths:
        try:
            path.lstat()
        except OSError as error:
            if error.errno != errno.ENOENT:
                raise
            present.append(False)
        else:
            present.append(True)
    assert present in ([False, False, False], [True, True, True])
    if present[0]:
        assert measured == str(paths[0].readlink())
    else:
        assert measured == "kernel-global"  # Conditional inference, not CONFIG read.
    assert core._boot_id() == image._boot_id()
