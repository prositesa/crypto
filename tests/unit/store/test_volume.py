"""Where a database may live: the mount table decides (src/trader/store/volume.py; Linux port L2).

DB-01, DB-09, DB-10: no network share, no memory or container layer, no removable media (a block
device attached through USB is refused: readme-answers "USB HDD dropped" of 2026-10-15 withdrew
decision D4 and its permanent WARN; the router's internal NVMe is the only disk). The fixtures
are mount tables in the proc(5) shape (``tests/unit/store/support.py``); the lines marked
"measured" were read in the gate's runner container on 2026-10-15. The last tests use the
kernel's real table on the pytest basetemp, which the Linux gate puts on an ext4 docker volume.

None of these needs the writer lock: ``open_reader`` takes no lock, and ``open_writer`` judges the
volume before it creates or locks anything.
"""

import os
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.store.ar_vp01_lab import make_wal_database
from tests.unit.store.support import (
    NVME_DEVICE_PATH,
    USB_DEVICE_PATH,
    VIRTUAL_DEVICE_PATH,
    FakeMounts,
    escape_mount_field,
    local_disk_mounts,
    mount_line,
)
from trader.store import (
    DatabaseSettings,
    InvariantStatus,
    Store,
    StoreError,
    StoreRefusal,
    SynchronousMode,
    VolumeAssessment,
    VolumeGrade,
    core_database_settings,
)
from trader.store.constants import LOCAL_DISK_FILE_SYSTEMS, VOLUME_DEVICE_UNKNOWN_LABEL
from trader.store.volume import (
    MountEntry,
    SystemMounts,
    mount_of,
    mount_point_problems,
    parse_mount_table,
    require_local_disk,
)
from trader_domain.clock import ManualClock

# Measured in the runner (scripts/linux_gate.py run): the ext4 docker volume of the basetemp, the
# Windows tree shared over 9p (source "C:\", escaped), and the container's overlay root.
MEASURED_SCRATCH = (
    "456 446 8:48 /data/docker/volumes/b8f1f7160b49/_data /scratch rw,relatime master:30 - ext4 "
    "/dev/sdd rw"
)
MEASURED_9P = (
    "457 446 0:67 /Users/NSDAA/CRYPTO /src ro,noatime - 9p C:\\134 rw,aname=drvfs;path=C:\\"
)
MEASURED_ROOT = "446 333 0:84 / / rw,relatime - overlay overlay rw,lowerdir=/x:/y,upperdir=/z"
MEASURED_HOSTNAME = (
    "458 446 8:48 /data/docker/containers/0c37/hostname /etc/hostname rw,relatime - ext4 "
    "/dev/sdd rw"
)


def refusal_of(path: Path, mounts: FakeMounts) -> StoreError:
    """The ``StoreError`` that ``require_local_disk`` raises for ``path``."""
    with pytest.raises(StoreError) as refused:
        require_local_disk(path, mounts)
    return refused.value


def assert_usb_refusal(refused: StoreError, device_path: str = USB_DEVICE_PATH) -> None:
    """A database on a USB-attached block device is refused, never graded (readme-answers "USB
    HDD dropped", 2026-10-15): the message names DB-10, the device path and the only disk."""
    assert refused.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK
    assert "attached through USB" in refused.message
    assert "DB-10" in refused.message
    assert device_path in refused.message
    assert "internal NVMe is the only disk" in refused.message
    assert '"USB HDD dropped"' in refused.message


# -- the mount table: proc(5) lines, decoded ------------------------------------------------------


def test_measured_lines_are_decoded() -> None:
    entries = parse_mount_table(f"{MEASURED_ROOT}\n{MEASURED_SCRATCH}\n{MEASURED_9P}\n".encode())
    assert entries == (
        MountEntry(
            device="0:84",
            root="/",
            mount_point="/",
            file_system="overlay",
            source="overlay",
            mount_options=("rw", "relatime"),
            super_options=("rw", "lowerdir=/x:/y", "upperdir=/z"),
        ),
        MountEntry(
            device="8:48",
            root="/data/docker/volumes/b8f1f7160b49/_data",
            mount_point="/scratch",
            file_system="ext4",
            source="/dev/sdd",
            mount_options=("rw", "relatime"),
            super_options=("rw",),
        ),
        MountEntry(
            device="0:67",
            root="/Users/NSDAA/CRYPTO",
            mount_point="/src",
            file_system="9p",
            source="C:\\",
            mount_options=("ro", "noatime"),
            super_options=("rw", "aname=drvfs;path=C:\\"),
        ),
    )


def test_escaped_spaces_tabs_newlines_and_backslashes_are_decoded() -> None:
    mount_point = "/mnt/my disk\twith\na\\name"
    line = mount_line(mount_point, "ext4")
    assert "\\040" in line
    assert " " not in escape_mount_field(mount_point)
    (entry,) = parse_mount_table(line.encode())
    assert entry.mount_point == mount_point


def test_a_carriage_return_inside_a_path_does_not_end_the_line() -> None:
    """The kernel escapes a newline in a path, not a carriage return."""
    line = mount_line("/mnt/odd\rname", "ext4")
    (entry,) = parse_mount_table(line.encode())
    assert entry.mount_point == "/mnt/odd\rname"


@pytest.mark.parametrize("optional", ["", "shared:1", "shared:1 master:2 propagate_from:3"])
def test_zero_one_or_more_optional_fields(optional: str) -> None:
    (entry,) = parse_mount_table(mount_line("/data", "xfs", optional=optional).encode())
    assert (entry.mount_point, entry.file_system) == ("/data", "xfs")


def test_blank_lines_are_ignored() -> None:
    assert parse_mount_table(f"\n{MEASURED_ROOT}\n\n".encode())[0].mount_point == "/"


MALFORMED = {
    "no separator": "30 1 8:1 / /data rw,relatime shared:1 ext4 /dev/sda1 rw",
    "separator too early": "30 1 8:1 / - ext4 /dev/sda1 rw",
    "nothing after the separator": "30 1 8:1 / /data rw - ",
    "empty type and source": "30 1 8:1 / /data rw -  ",
    "device not major:minor": "30 1 8-1 / /data rw - ext4 /dev/sda1 rw",
    "device not numeric": "30 1 a:b / /data rw - ext4 /dev/sda1 rw",
    "relative mount point": "30 1 8:1 / data rw - ext4 /dev/sda1 rw",
    "truncated": "30 1 8:1",
}


@pytest.mark.parametrize("line", MALFORMED.values(), ids=MALFORMED.keys())
def test_a_malformed_table_is_refused_not_guessed(line: str) -> None:
    with pytest.raises(StoreError) as refused:
        parse_mount_table(f"{MEASURED_ROOT}\n{line}\n".encode())
    assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK
    assert "line 2 is malformed" in refused.value.message


@given(
    st.text(
        alphabet=st.characters(min_codepoint=1, max_codepoint=127, exclude_characters="/"),
        min_size=1,
        max_size=40,
    )
)
def test_any_ascii_mount_point_survives_the_kernel_escapes(name: str) -> None:
    mount_point = f"/mnt/{name}"
    (entry,) = parse_mount_table(mount_line(mount_point, "ext4", source=f"/dev/{name}").encode())
    assert entry.mount_point == mount_point
    assert entry.source == f"/dev/{name}"


# -- which mount holds a path ----------------------------------------------------------------------

NESTED = parse_mount_table(
    "\n".join(
        [
            MEASURED_ROOT,
            mount_line("/data", "ext4", mount_id=31),
            mount_line("/data/state", "tmpfs", device="0:50", source="tmpfs", mount_id=32),
        ]
    ).encode()
)


@pytest.mark.parametrize(
    ("path", "file_system"),
    [
        ("/data/state/core.db", "tmpfs"),
        ("/data/state", "tmpfs"),
        ("/data/statefile/core.db", "ext4"),  # a whole segment, not a string prefix
        ("/data/core.db", "ext4"),
        ("/data", "ext4"),
        ("/etc/core.db", "overlay"),
        ("/", "overlay"),
    ],
)
def test_the_longest_mount_point_prefix_holds_the_path(path: str, file_system: str) -> None:
    entry = mount_of(path, NESTED)
    assert entry is not None
    assert entry.file_system == file_system


def test_of_two_mounts_on_one_point_the_last_one_is_visible() -> None:
    entries = parse_mount_table(
        "\n".join(
            [
                MEASURED_ROOT,
                mount_line("/data", "ext4", mount_id=31),
                mount_line("/data", "tmpfs", source="tmpfs", mount_id=32),
            ]
        ).encode()
    )
    entry = mount_of("/data/core.db", entries)
    assert entry is not None
    assert entry.file_system == "tmpfs"


def test_no_mount_holds_a_path_outside_the_table() -> None:
    entries = parse_mount_table(mount_line("/data", "ext4").encode())
    assert mount_of("/srv/core.db", entries) is None
    with pytest.raises(StoreError) as refused:
        require_local_disk(Path("/srv/core.db"), FakeMounts([mount_line("/data", "ext4")]))
    assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK


# -- the grade -------------------------------------------------------------------------------------


@pytest.mark.parametrize("file_system", sorted(LOCAL_DISK_FILE_SYSTEMS))
def test_a_local_disk_on_an_internal_device_passes(tmp_path: Path, file_system: str) -> None:
    mounts = local_disk_mounts(tmp_path, file_system)
    assessment = require_local_disk(tmp_path / "core.db", mounts)
    assert assessment == VolumeAssessment(
        path=str(tmp_path / "core.db"),
        mount_point=str(tmp_path),
        file_system=file_system,
        source="/dev/nvme0n1p2",
        device="259:2",
        device_path=NVME_DEVICE_PATH,
        grade=VolumeGrade.PASS,
        label=None,
        reason=assessment.reason,
    )
    assert mounts.links_asked == ["/sys/dev/block/259:2"]


def test_an_ext4_root_holds_every_path(tmp_path: Path) -> None:
    """A machine whose root file system is ext4 (no container layer): the root mount decides."""
    mounts = FakeMounts(
        [mount_line("/", "ext4", device="259:2", source="/dev/nvme0n1p2")],
        {"/sys/dev/block/259:2": NVME_DEVICE_PATH},
    )
    assessment = require_local_disk(tmp_path / "core.db", mounts)
    assert (assessment.mount_point, assessment.file_system) == ("/", "ext4")
    assert assessment.grade is VolumeGrade.PASS


def test_the_measured_virtual_disk_of_the_runner_passes(tmp_path: Path) -> None:
    mounts = local_disk_mounts(
        tmp_path, device_path=VIRTUAL_DEVICE_PATH, device="8:48", source="/dev/sdd"
    )
    assert require_local_disk(tmp_path / "core.db", mounts).grade is VolumeGrade.PASS


REFUSED = {
    "nfs4": "a network file system",
    "cifs": "a network file system",
    "9p": "a network file system",
    "fuse.sshfs": "FUSE",
    "fuseblk": "FUSE",
    "fuse": "FUSE",
    "tmpfs": "a memory file system",
    "ramfs": "a memory file system",
    "overlay": "a union file system",
    "squashfs": "a read-only image file system",
    "vfat": "not one of the local disk file systems",
    "ext3": "not one of the local disk file systems",
}


@pytest.mark.parametrize(("file_system", "kind"), REFUSED.items(), ids=REFUSED.keys())
def test_anything_but_a_local_disk_file_system_is_refused(
    tmp_path: Path, file_system: str, kind: str
) -> None:
    refused = refusal_of(tmp_path / "core.db", local_disk_mounts(tmp_path, file_system))
    assert refused.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK
    assert kind in refused.message
    assert "DB-01" in refused.message


@pytest.mark.parametrize("file_system", sorted(LOCAL_DISK_FILE_SYSTEMS))
def test_a_usb_disk_found_through_its_device_number_is_refused(
    tmp_path: Path, file_system: str
) -> None:
    """readme-answers "USB HDD dropped" (2026-10-15): the user's old WD USB HDD (ext4) is gone and
    decision D4 is withdrawn, so a local disk file system on a USB device is refused (DB-10)."""
    mounts = local_disk_mounts(
        tmp_path, file_system, device_path=USB_DEVICE_PATH, device="8:1", source="/dev/sda1"
    )
    refused = refusal_of(tmp_path / "core.db", mounts)
    assert_usb_refusal(refused)
    assert mounts.links_asked == ["/sys/dev/block/8:1"]
    assert f"{tmp_path / 'core.db'} resolves to" in refused.message


def test_a_device_that_cannot_be_identified_is_a_warning_never_a_pass(tmp_path: Path) -> None:
    mounts = local_disk_mounts(tmp_path, device_path=None, source="/dev/disk/by-label/trader")
    assessment = require_local_disk(tmp_path / "core.db", mounts)
    assert (assessment.grade, assessment.label) == (VolumeGrade.WARN, VOLUME_DEVICE_UNKNOWN_LABEL)
    assert assessment.device_path is None
    assert mounts.links_asked == ["/sys/dev/block/259:2", "/sys/class/block/trader"]


def test_btrfs_with_an_anonymous_device_is_found_through_its_source(tmp_path: Path) -> None:
    """btrfs reports an anonymous device number (0:N); its /dev source names the disk."""
    mounts = FakeMounts(
        [
            MEASURED_ROOT,
            mount_line(str(tmp_path), "btrfs", device="0:45", source="/dev/nvme0n1p2"),
        ],
        {"/sys/class/block/nvme0n1p2": NVME_DEVICE_PATH},
    )
    assessment = require_local_disk(tmp_path / "core.db", mounts)
    assert mounts.links_asked == ["/sys/dev/block/0:45", "/sys/class/block/nvme0n1p2"]
    assert (assessment.grade, assessment.label) == (VolumeGrade.PASS, None)
    assert assessment.device_path == NVME_DEVICE_PATH


def test_btrfs_on_a_usb_disk_found_through_its_source_is_refused(tmp_path: Path) -> None:
    """The /dev source of an anonymous btrfs device leads to a USB disk: refused (DB-10)."""
    mounts = FakeMounts(
        [
            MEASURED_ROOT,
            mount_line(str(tmp_path), "btrfs", device="0:45", source="/dev/sda1"),
        ],
        {"/sys/class/block/sda1": USB_DEVICE_PATH},
    )
    refused = refusal_of(tmp_path / "core.db", mounts)
    assert mounts.links_asked == ["/sys/dev/block/0:45", "/sys/class/block/sda1"]
    assert_usb_refusal(refused)


def test_a_bind_mount_is_judged_by_the_file_system_it_shows(tmp_path: Path) -> None:
    """The root field names the directory of the source file system that is mounted (docker
    volumes, the RouterOS mounts of nvme1): the type is what decides."""
    mounts = FakeMounts(
        [
            MEASURED_ROOT,
            mount_line(
                str(tmp_path), "ext4", root="/vps/data", device="259:2", source="/dev/nvme0n1p2"
            ),
        ],
        {"/sys/dev/block/259:2": NVME_DEVICE_PATH},
    )
    assessment = require_local_disk(tmp_path / "state" / "core.db", mounts)
    assert (assessment.mount_point, assessment.file_system) == (str(tmp_path), "ext4")
    assert (assessment.grade, assessment.device_path) == (VolumeGrade.PASS, NVME_DEVICE_PATH)


def test_a_bind_mount_of_a_usb_disk_is_refused(tmp_path: Path) -> None:
    """A directory of a USB disk bind-mounted into the container is still on that disk."""
    mounts = FakeMounts(
        [
            MEASURED_ROOT,
            mount_line(str(tmp_path), "ext4", root="/vps/data", device="8:1", source="/dev/sda1"),
        ],
        {"/sys/dev/block/8:1": USB_DEVICE_PATH},
    )
    refused = refusal_of(tmp_path / "state" / "core.db", mounts)
    assert_usb_refusal(refused)
    assert f"(mounted at {tmp_path})" in refused.message


def test_a_mount_point_with_a_space_is_matched(tmp_path: Path) -> None:
    disk = tmp_path / "usb disk"
    mounts = local_disk_mounts(disk)
    assert require_local_disk(disk / "core.db", mounts).mount_point == str(disk)
    refused = refusal_of(tmp_path / "usb diskette" / "core.db", mounts)
    assert "overlay" in refused.message


def test_an_unreadable_mount_table_is_refused(tmp_path: Path) -> None:
    mounts = FakeMounts([], unreadable=PermissionError(13, "Permission denied"))
    refused = refusal_of(tmp_path / "core.db", mounts)
    assert refused.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK
    assert "cannot read the mount table" in refused.message
    assert "fail closed" in refused.message


def test_a_database_file_that_is_a_mount_point_is_a_second_name(tmp_path: Path) -> None:
    """A file bind mount (seam): the kernel lists the file itself as a mount point."""
    database = tmp_path / "core.db"
    mounts = FakeMounts(
        [
            MEASURED_ROOT,
            mount_line(str(tmp_path), "ext4", mount_id=31),
            mount_line(str(database), "ext4", root="/elsewhere/core.db", mount_id=32),
        ],
        {"/sys/dev/block/8:1": NVME_DEVICE_PATH},
    )
    refused = refusal_of(database, mounts)
    assert refused.refusal is StoreRefusal.PATH_INVALID
    assert "file bind mount" in refused.message
    assert require_local_disk(tmp_path / "market.db", mounts).grade is VolumeGrade.PASS


def test_the_volume_is_judged_by_the_resolved_path_not_the_spelled_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``os.path.realpath`` is what the mount is looked up for: a link into tmpfs is tmpfs."""
    mounts = FakeMounts(
        [
            MEASURED_ROOT,
            mount_line(str(tmp_path), "ext4", mount_id=31),
            mount_line("/run/lock", "tmpfs", device="0:97", source="tmpfs", mount_id=32),
        ],
        {"/sys/dev/block/8:1": NVME_DEVICE_PATH},
    )
    seen: list[str] = []

    def resolved(path: str | os.PathLike[str], *, strict: bool = False) -> str:
        assert not strict
        seen.append(os.fspath(path))
        return "/run/lock/core.db"

    monkeypatch.setattr(os.path, "realpath", resolved)
    refused = refusal_of(tmp_path / "core.db", mounts)
    assert "tmpfs" in refused.message
    assert seen == [str(tmp_path / "core.db")]


# -- the Store refuses before it touches anything --------------------------------------------------


@pytest.mark.parametrize(
    "file_system", ["nfs4", "fuse.sshfs", "9p", "tmpfs", "overlay", "ramfs", "squashfs", "vfat"]
)
def test_the_store_refuses_a_database_off_a_local_disk_before_any_file_is_touched(
    clock: ManualClock, data_dir: Path, file_system: str
) -> None:
    """DB-01, DB-09, DB-10 (was the drive-type test of the Windows Store): no network share, no
    memory or container layer. ``open_writer`` judges the volume before it creates or locks."""
    settings = core_database_settings(data_dir)
    with Store(clock, mounts=local_disk_mounts(data_dir, file_system)) as store:
        for open_handle in (store.open_writer, store.open_reader):
            with pytest.raises(StoreError) as refused:
                open_handle(settings)
            assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK
        assert store.volume_assessments == ()
    assert list(data_dir.iterdir()) == []


def test_the_store_refuses_a_database_file_that_is_a_mount_point(
    clock: ManualClock, data_dir: Path
) -> None:
    database = data_dir / "core.db"
    database.write_bytes(b"")
    mounts = FakeMounts(
        [MEASURED_ROOT, mount_line(str(data_dir), "ext4"), mount_line(str(database), "ext4")],
        {"/sys/dev/block/8:1": NVME_DEVICE_PATH},
    )
    with Store(clock, mounts=mounts) as store, pytest.raises(StoreError) as refused:
        store.open_writer(core_database_settings(data_dir))
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert sorted(entry.name for entry in data_dir.iterdir()) == ["core.db"]


def test_mount_points_are_named_exactly_and_an_unreadable_table_fails_closed(
    tmp_path: Path,
) -> None:
    wal = tmp_path / "core.db-wal"
    mounts = FakeMounts([MEASURED_ROOT, mount_line(str(wal), "ext4")])
    assert mount_point_problems([tmp_path / "core.db-shm", tmp_path / "core.db"], mounts) == []
    (problem,) = mount_point_problems([wal, tmp_path / "core.db-shm"], mounts)
    assert problem.startswith(f"{wal} is a mount point of its own (a file bind mount of /dev/sda1")
    unreadable = FakeMounts([], unreadable=PermissionError(13, "Permission denied"))
    assert mount_point_problems([], unreadable) == []  # nothing to judge, nothing read
    with pytest.raises(StoreError) as refused:
        mount_point_problems([wal], unreadable)
    assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK


@pytest.mark.parametrize("suffix", ["-wal", "-shm"])
def test_a_file_bind_mount_on_a_sqlite_file_name_is_refused_and_reported(
    clock: ManualClock, data_dir: Path, suffix: str
) -> None:
    """Review finding SA-2 (P4): a file bind-mounted on ``core.db-wal`` (a tmpfs file, or another
    database's WAL on the same device) puts the WAL into another file. When the devices are equal
    no ``stat`` of the name shows it; the mount table does. Refused with the writer lock held
    (the refused open gives it back), and reported VIOLATED when it appears later."""
    settings = core_database_settings(data_dir)
    mounts = local_disk_mounts(data_dir)
    clean = mounts.table
    mounted = (
        clean
        + mount_line(
            str(data_dir / f"core.db{suffix}"), "tmpfs", device="0:99", source="tmpfs", mount_id=470
        ).encode("utf-8")
        + b"\n"
    )
    mounts.table = mounted
    with Store(clock, mounts=mounts) as store:
        for open_handle in (store.open_writer, store.open_reader):
            with pytest.raises(StoreError) as refused:
                open_handle(settings)
            assert refused.value.refusal is StoreRefusal.PATH_INVALID
            assert f"core.db{suffix} is a mount point of its own" in refused.value.message
        mounts.table = clean
        store.open_writer(settings)  # the lock of the refused open was given back
        assert store.verify_handles()[0].status is InvariantStatus.VERIFIED
        mounts.table = mounted
        sw1 = store.verify_handles()[0]
        assert sw1.status is InvariantStatus.VIOLATED
        assert f"core.db{suffix} is a mount point of its own" in sw1.evidence


@pytest.fixture
def wal_database(data_dir: Path) -> Iterator[DatabaseSettings]:
    """A WAL database made with plain sqlite3, its writer kept open (the Store only reads)."""
    database, writer = make_wal_database(data_dir)
    yield DatabaseSettings(path=database, synchronous=SynchronousMode.FULL)
    writer.close()


def test_the_store_refuses_a_database_on_a_usb_disk_before_any_file_is_touched(
    clock: ManualClock, data_dir: Path
) -> None:
    """readme-answers "USB HDD dropped" (2026-10-15): no WARN path for removable media any more.
    ``open_writer`` judges the volume before it creates or locks anything (DB-10)."""
    settings = core_database_settings(data_dir)
    mounts = local_disk_mounts(
        data_dir, device_path=USB_DEVICE_PATH, device="8:1", source="/dev/sda1"
    )
    with Store(clock, mounts=mounts) as store:
        for open_handle in (store.open_writer, store.open_reader):
            with pytest.raises(StoreError) as refused:
                open_handle(settings)
            assert_usb_refusal(refused.value)
        assert store.volume_assessments == ()
    assert list(data_dir.iterdir()) == []


def test_a_reader_of_an_existing_database_on_a_usb_disk_is_refused(
    clock: ManualClock, data_dir: Path, wal_database: DatabaseSettings
) -> None:
    """A database that already lies on a USB disk is not opened even read-only."""
    mounts = local_disk_mounts(
        data_dir, device_path=USB_DEVICE_PATH, device="8:1", source="/dev/sda1"
    )
    before = sorted(entry.name for entry in data_dir.iterdir())
    with Store(clock, mounts=mounts) as store:
        with pytest.raises(StoreError) as refused:
            store.open_reader(wal_database)
        assert_usb_refusal(refused.value)
        assert store.volume_assessments == ()
    assert sorted(entry.name for entry in data_dir.iterdir()) == before


def test_the_store_reports_an_unknown_device_warning_once_per_file(
    clock: ManualClock, data_dir: Path, wal_database: DatabaseSettings
) -> None:
    """The one WARN left (``VOLUME_DEVICE_UNKNOWN``) reaches ``volume_assessments``, and a second
    reader of the same file adds no second entry (review of the D4 withdrawal, mutants R1/R2)."""
    mounts = local_disk_mounts(data_dir, device_path=None, source="/dev/disk/by-label/trader")
    with Store(clock, mounts=mounts) as store:
        store.open_reader(wal_database)
        (assessment,) = store.volume_assessments
        assert (assessment.grade, assessment.label) == (
            VolumeGrade.WARN,
            VOLUME_DEVICE_UNKNOWN_LABEL,
        )
        store.open_reader(wal_database)
        assert len(store.volume_assessments) == 1


# -- the kernel's own table (the gate's basetemp is an ext4 docker volume) -------------------------


def test_the_real_mount_table_parses_and_holds_the_root() -> None:
    entries = parse_mount_table(SystemMounts().read_mount_table())
    root = mount_of("/", entries)
    assert root is not None
    assert root.mount_point == "/"


def test_a_missing_sysfs_link_resolves_to_nothing() -> None:
    assert SystemMounts().resolve_device_link("/sys/dev/block/4095:1048575") is None


def test_the_basetemp_is_a_local_disk_end_to_end(tmp_path: Path) -> None:
    """The real path: the kernel's table, the real sysfs links, the real file system."""
    assessment = require_local_disk(tmp_path / "core.db")
    assert assessment.file_system in LOCAL_DISK_FILE_SYSTEMS
    assert assessment.label in {None, VOLUME_DEVICE_UNKNOWN_LABEL}
    assert (assessment.grade is VolumeGrade.PASS) == (assessment.label is None)
    assert str(tmp_path).startswith(assessment.mount_point)


def test_a_store_reader_on_the_basetemp_end_to_end(
    clock: ManualClock, data_dir: Path, wal_database: DatabaseSettings
) -> None:
    with Store(clock) as store:
        reader = store.open_reader(wal_database)
        assert reader.query("SELECT count(*) FROM t") == [(200,)]
        (assessment,) = store.volume_assessments
    assert assessment.file_system in LOCAL_DISK_FILE_SYSTEMS
    assert assessment.path == str(data_dir / wal_database.path.name)


def test_a_real_link_into_shared_memory_is_judged_by_tmpfs(tmp_path: Path) -> None:
    """``/dev/shm`` is a tmpfs: a database reached through a link to it is refused (nothing is
    written there; only the link in tmp_path is made)."""
    link = tmp_path / "shm"
    link.symlink_to(Path("/dev") / "shm")
    with pytest.raises(StoreError) as refused:
        require_local_disk(link / "core.db")
    assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK


def test_the_real_file_bind_mounts_of_this_container_are_refused() -> None:
    """A container runtime bind-mounts ``/etc/hostname``, ``/etc/hosts`` and ``/etc/resolv.conf``
    as single files (measured: ``MEASURED_HOSTNAME``): each is a second name of a file."""
    entries = parse_mount_table(SystemMounts().read_mount_table())
    for entry in entries:
        point = Path(entry.mount_point)
        try:
            is_file = stat.S_ISREG(point.lstat().st_mode)
        except OSError:
            continue
        if is_file:
            with pytest.raises(StoreError) as refused:
                require_local_disk(point)
            assert refused.value.refusal is StoreRefusal.PATH_INVALID
    (hostname,) = parse_mount_table(MEASURED_HOSTNAME.encode())
    assert hostname.mount_point == "/etc/hostname"


# FN23 mount options are judged before the writer may create a database or its lock.
def _option_mounts(
    directory: Path, *, mount_options: str = "rw,relatime", super_options: str = "rw"
) -> FakeMounts:
    fields = mount_line(str(directory), "ext4").split(" ")
    fields[5], fields[-1] = mount_options, super_options
    return FakeMounts([MEASURED_ROOT, " ".join(fields)], {"/sys/dev/block/8:1": NVME_DEVICE_PATH})


def test_mount_and_super_options_are_retained_and_decoded() -> None:
    mounts = _option_mounts(
        Path("/data"), mount_options="rw,noatime", super_options=r"rw,data=ordered,context=a\040b"
    )
    entry = parse_mount_table(mounts.table)[-1]
    assert entry.mount_options == ("rw", "noatime")
    assert entry.super_options == ("rw", "data=ordered", "context=a b")


@pytest.mark.parametrize("field", ["mount_options", "super_options"])
@pytest.mark.parametrize("bad", ["", "rw,,relatime", "relatime", "rw,ro"])
def test_malformed_option_fields_are_refused(field: str, bad: str) -> None:
    options = {field: bad}
    mounts = _option_mounts(Path("/data"), **options)
    with pytest.raises(StoreError) as refused:
        parse_mount_table(mounts.table)
    assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK


def test_mountinfo_without_super_options_is_refused() -> None:
    with pytest.raises(StoreError) as refused:
        parse_mount_table(b"30 1 8:1 / /data rw - ext4 /dev/sda1")
    assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK


@pytest.mark.parametrize("field", ["mount_options", "super_options"])
@pytest.mark.parametrize("option", ["ro", "nobarrier", "barrier=0", "data=writeback"])
def test_unsafe_mount_options_refuse_before_database_or_lock_creation(
    clock: ManualClock, data_dir: Path, field: str, option: str
) -> None:
    value = option if option == "ro" else f"rw,{option}"
    options = {field: value}
    with Store(clock, mounts=_option_mounts(data_dir, **options)) as store:
        with pytest.raises(StoreError) as refused:
            store.open_writer(core_database_settings(data_dir))
        expected = (
            StoreRefusal.STORE_READONLY if option == "ro" else StoreRefusal.VOLUME_NOT_LOCAL_DISK
        )
        assert refused.value.refusal is expected
        assert store.volume_assessments == ()
    assert list(data_dir.iterdir()) == []


@pytest.mark.parametrize("options", ["rw", "rw,barrier=1", "rw,data=ordered", "rw,data=journal"])
def test_safe_durability_options_keep_the_local_disk_grade(tmp_path: Path, options: str) -> None:
    mounts = _option_mounts(tmp_path, super_options=options)
    assert require_local_disk(tmp_path / "core.db", mounts).grade is VolumeGrade.PASS


@pytest.mark.parametrize("option", ["ro", "rw,nobarrier", "rw,barrier=0", "rw,data=writeback"])
def test_read_only_inspection_does_not_require_a_writable_durable_mount(
    clock: ManualClock, wal_database: DatabaseSettings, option: str
) -> None:
    mounts = _option_mounts(wal_database.path.parent, super_options=option)
    with Store(clock, mounts=mounts) as store:
        reader = store.open_reader(wal_database)
        assert reader.query("PRAGMA quick_check") == [("ok",)]
        with pytest.raises(StoreError) as refused:
            reader.query("CREATE TABLE forbidden (id INTEGER)")
        assert refused.value.refusal is StoreRefusal.READ_ONLY_VIOLATION
