"""Real Linux recipe inodes/descriptors/barriers, without worker or admission claims.

The original spool stages its native registration fixture. Recipe bytes below
are opaque synthetic transport DATA, not a validated strategy/finance schema.
No Core SQL, journal, RootIPC identity, launcher or worker admission is simulated.
"""

from __future__ import annotations

import errno
import fcntl
import hashlib
import os
import stat
from asyncio import CancelledError
from typing import TYPE_CHECKING

import pytest

from tests.unit.lab.test_lab_spool import make_spool, private_root, registered
from tests.unit.lab.test_lab_spool_durability import fail_first_barrier
from trader.learn.lab.process import immutable_recipe
from trader.learn.lab.spool import FileLabSpool, LabSpoolError
from trader_domain.lab_ledger import FailedTrial
from trader_domain.lab_spec import JobSpec

if TYPE_CHECKING:
    from collections.abc import Buffer
    from pathlib import Path

    from trader.store.repos.lab import RegisteredBatch

__all__ = ["private_root"]

RECIPE = b"opaque original synthetic recipe bytes\n"
EXPECTED_SHA256 = hashlib.sha256(RECIPE).hexdigest()
RECIPE_ALLOCATION = 4096


def recipe_path(root: Path, batch: RegisteredBatch) -> Path:
    return root / batch.batch_id / (batch.jobs[0].digest() + ".recipe")


def publish(spool: FileLabSpool, batch: RegisteredBatch) -> None:
    spool.publish_recipe(
        batch.batch_id,
        batch.jobs[0].digest(),
        RECIPE,
        expected_sha256=EXPECTED_SHA256,
        max_recipe_bytes=RECIPE_ALLOCATION,
    )


def private_file(path: Path, data: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)


@pytest.mark.parametrize("cancel", [False, True])
def test_published_private_inode_has_a_read_only_zero_offset_borrow_closed_on_exit(
    private_root: Path, cancel: bool
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    publish(spool, batch)
    path = recipe_path(private_root, batch)
    info = path.stat()
    assert stat.S_ISREG(info.st_mode)
    assert stat.S_IMODE(info.st_mode) == 0o600
    assert info.st_uid == os.geteuid()
    assert info.st_nlink == 1
    assert info.st_size == len(RECIPE)
    assert path.read_bytes() == RECIPE
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    captured: list[int] = []

    def borrow() -> None:
        with spool.open_recipe(
            batch.batch_id,
            batch.jobs[0].digest(),
            expected_sha256=EXPECTED_SHA256,
            max_recipe_bytes=RECIPE_ALLOCATION,
        ) as descriptor:
            captured.append(descriptor)
            assert os.lseek(descriptor, 0, os.SEEK_CUR) == 0
            assert not os.get_inheritable(descriptor)
            assert fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
            assert os.read(descriptor, RECIPE_ALLOCATION) == RECIPE
            with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as refused:
                os.write(descriptor, b"replacement")
            assert refused.value.errno == errno.EBADF
            if cancel:
                raise CancelledError("synthetic reader cancellation")

    if cancel:
        with pytest.raises(CancelledError, match="synthetic reader cancellation"):
            borrow()
    else:
        borrow()
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as closed:
        os.fstat(captured[0])
    assert closed.value.errno == errno.EBADF
    assert path.read_bytes() == RECIPE


def test_same_bytes_retry_and_reopen_feed_the_existing_immutable_recipe_transport(
    private_root: Path,
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    publish(spool, batch)
    path = recipe_path(private_root, batch)
    inode = path.stat().st_ino
    publish(spool, batch)
    restarted = make_spool(private_root, lambda _: None)
    assert restarted.batch(batch.batch_id) == batch
    with restarted.open_recipe(
        batch.batch_id,
        batch.jobs[0].digest(),
        expected_sha256=EXPECTED_SHA256,
        max_recipe_bytes=RECIPE_ALLOCATION,
    ) as descriptor:
        assert os.lseek(descriptor, 0, os.SEEK_CUR) == 0
        persisted = os.read(descriptor, RECIPE_ALLOCATION)
    assert persisted == RECIPE
    assert path.stat().st_ino == inode
    with immutable_recipe(
        persisted, expected_sha256=EXPECTED_SHA256, max_bytes=RECIPE_ALLOCATION
    ) as admitted:
        assert admitted.sha256 == EXPECTED_SHA256
        assert os.read(admitted.descriptor, RECIPE_ALLOCATION) == RECIPE
        assert fcntl.fcntl(admitted.descriptor, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
        assert fcntl.fcntl(admitted.descriptor, fcntl.F_GET_SEALS) & fcntl.F_SEAL_WRITE
        sealed_fd = admitted.descriptor
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)):
        os.fstat(sealed_fd)
    assert path.read_bytes() == RECIPE


def test_ready_registration_and_original_job_membership_are_required_before_publication(
    private_root: Path,
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    foreign_job = JobSpec.model_validate(
        batch.jobs[0].model_dump() | {"trial_ref": "another-original-unregistered-job"}
    )
    foreign = private_root / batch.batch_id / (foreign_job.digest() + ".recipe")
    private_file(foreign, RECIPE)
    before = {path.name for path in foreign.parent.iterdir()}
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_JOB_NOT_REGISTERED"):
        spool.publish_recipe(
            batch.batch_id,
            foreign_job.digest(),
            RECIPE,
            expected_sha256=EXPECTED_SHA256,
            max_recipe_bytes=RECIPE_ALLOCATION,
        )
    with (
        pytest.raises(LabSpoolError, match="LAB_SPOOL_JOB_NOT_REGISTERED"),
        spool.open_recipe(
            batch.batch_id,
            foreign_job.digest(),
            expected_sha256=EXPECTED_SHA256,
            max_recipe_bytes=RECIPE_ALLOCATION,
        ),
    ):
        pytest.fail("an unregistered job cannot borrow an existing foreign recipe")
    assert foreign.read_bytes() == RECIPE
    assert {path.name for path in foreign.parent.iterdir()} == before
    ready = foreign.parent / "batch.ready"
    ready.unlink()
    with pytest.raises(FileNotFoundError):
        publish(spool, batch)
    assert not recipe_path(private_root, batch).exists()
    assert foreign.read_bytes() == RECIPE


@pytest.mark.parametrize("maximum", [0, -1, True])
def test_recipe_allocation_is_a_strict_independent_positive_integer(
    private_root: Path, maximum: int
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    before = {path.name for path in (private_root / batch.batch_id).iterdir()}
    with pytest.raises(ValueError, match="LAB_SPOOL_RECIPE_ALLOCATION_REQUIRED"):
        spool.publish_recipe(
            batch.batch_id,
            batch.jobs[0].digest(),
            RECIPE,
            expected_sha256=EXPECTED_SHA256,
            max_recipe_bytes=maximum,
        )
    with (
        pytest.raises(ValueError, match="LAB_SPOOL_RECIPE_ALLOCATION_REQUIRED"),
        spool.open_recipe(
            batch.batch_id,
            batch.jobs[0].digest(),
            expected_sha256=EXPECTED_SHA256,
            max_recipe_bytes=maximum,
        ),
    ):
        pytest.fail("invalid allocation cannot produce a descriptor")
    assert {path.name for path in (private_root / batch.batch_id).iterdir()} == before


def test_publish_hash_and_byte_limit_refuse_before_any_recipe_name_is_created(
    private_root: Path,
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    before = {path.name for path in (private_root / batch.batch_id).iterdir()}
    different_sha256 = hashlib.sha256(b"another original producer input").hexdigest()
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_RECIPE_BINDING_REQUIRED"):
        spool.publish_recipe(
            batch.batch_id,
            batch.jobs[0].digest(),
            RECIPE,
            expected_sha256=different_sha256,
            max_recipe_bytes=RECIPE_ALLOCATION,
        )
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_RECIPE_LIMIT"):
        spool.publish_recipe(
            batch.batch_id,
            batch.jobs[0].digest(),
            RECIPE,
            expected_sha256=EXPECTED_SHA256,
            max_recipe_bytes=len(RECIPE) - 1,
        )
    assert {path.name for path in (private_root / batch.batch_id).iterdir()} == before


def test_changed_duplicate_and_open_hash_or_bound_failure_preserve_original_recipe(
    private_root: Path,
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    publish(spool, batch)
    path = recipe_path(private_root, batch)
    inode = path.stat().st_ino
    changed = b"a different immutable candidate recipe\n"
    changed_sha256 = hashlib.sha256(changed).hexdigest()
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_INPUT_CONFLICT"):
        spool.publish_recipe(
            batch.batch_id,
            batch.jobs[0].digest(),
            changed,
            expected_sha256=changed_sha256,
            max_recipe_bytes=RECIPE_ALLOCATION,
        )
    with (
        pytest.raises(LabSpoolError, match="LAB_SPOOL_RECIPE_BINDING_REQUIRED"),
        spool.open_recipe(
            batch.batch_id,
            batch.jobs[0].digest(),
            expected_sha256=changed_sha256,
            max_recipe_bytes=RECIPE_ALLOCATION,
        ),
    ):
        pytest.fail("a different independent digest cannot borrow the original bytes")
    with (
        pytest.raises(LabSpoolError, match="LAB_SPOOL_INPUT_LIMIT"),
        spool.open_recipe(
            batch.batch_id,
            batch.jobs[0].digest(),
            expected_sha256=EXPECTED_SHA256,
            max_recipe_bytes=len(RECIPE) - 1,
        ),
    ):
        pytest.fail("an undersized allocation cannot borrow the recipe")
    assert path.stat().st_ino == inode
    assert path.read_bytes() == RECIPE


def test_actual_recipe_directory_barrier_failure_is_repeated_on_identical_retry(
    private_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    path = recipe_path(private_root, batch)
    attempts = fail_first_barrier(monkeypatch, path.parent, path.exists)
    with pytest.raises(OSError, match="injected directory barrier failure"):
        publish(spool, batch)
    assert path.read_bytes() == RECIPE
    publish(spool, batch)
    assert len(attempts) >= 2
    with spool.open_recipe(
        batch.batch_id,
        batch.jobs[0].digest(),
        expected_sha256=EXPECTED_SHA256,
        max_recipe_bytes=RECIPE_ALLOCATION,
    ) as descriptor:
        assert os.read(descriptor, RECIPE_ALLOCATION) == RECIPE


def test_interrupted_anonymous_recipe_write_leaves_no_named_partial_or_recapture(
    private_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    path = recipe_path(private_root, batch)
    before = {entry.name for entry in path.parent.iterdir()}
    original_write = os.write
    anonymous: list[int] = []

    def interrupted(descriptor: int, data: Buffer) -> int:
        assert stat.S_ISREG(os.fstat(descriptor).st_mode)
        assert os.fstat(descriptor).st_nlink == 0
        if not anonymous:
            anonymous.append(descriptor)
            return original_write(descriptor, memoryview(data)[:8])
        raise OSError("injected interrupted anonymous recipe write")

    with monkeypatch.context() as patch:
        patch.setattr(os, "write", interrupted)
        with pytest.raises(OSError, match="injected interrupted anonymous recipe write"):
            publish(spool, batch)
    assert not path.exists()
    assert {entry.name for entry in path.parent.iterdir()} == before
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)):
        os.fstat(anonymous[0])
    with (
        pytest.raises(FileNotFoundError),
        spool.open_recipe(
            batch.batch_id,
            batch.jobs[0].digest(),
            expected_sha256=EXPECTED_SHA256,
            max_recipe_bytes=RECIPE_ALLOCATION,
        ),
    ):
        pytest.fail("missing persisted bytes cannot be recaptured by open_recipe")
    publish(spool, batch)
    assert path.read_bytes() == RECIPE


def test_known_large_recipe_retirement_uses_only_its_metadata_and_own_allocation_units(
    private_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    batch = registered()
    failure = FailedTrial(job=batch.jobs[0], outcome="FAILED", reason="synthetic original failure")
    job_bound = max(len(job.canonical_bytes()) for job in batch.jobs)
    failure_bound = len(failure.canonical_bytes())
    data = b"opaque large original recipe\n" + b"x" * (max(job_bound, failure_bound) + 257)
    retired: list[RegisteredBatch] = []
    path = recipe_path(private_root, batch)

    def retire_results(original: RegisteredBatch) -> None:
        assert path.exists()
        assert (path.parent / "batch.ready").exists()
        assert all((path.parent / (job.digest() + ".job")).exists() for job in original.jobs)
        retired.append(original)

    spool = FileLabSpool(
        private_root,
        max_batch_bytes=1_048_576,
        max_job_bytes=job_bound,
        max_failure_bytes=failure_bound,
        retire_results=retire_results,
    )
    spool.stage(batch)
    spool.record_failure(batch.batch_id, failure)
    spool.publish_recipe(
        batch.batch_id,
        batch.jobs[0].digest(),
        data,
        expected_sha256=hashlib.sha256(data).hexdigest(),
        max_recipe_bytes=len(data),
    )
    assert len(data) > spool.max_job_bytes
    assert len(data) > spool.max_failure_bytes
    spool.stage(batch)
    assert spool.failures(batch.batch_id) == (failure,)
    info = path.stat()
    original_read = os.read

    def no_recipe_read(descriptor: int, count: int) -> bytes:
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) == (info.st_dev, info.st_ino):
            raise AssertionError("retirement must not allocate or read recipe contents")
        return original_read(descriptor, count)

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", no_recipe_read)
        spool.retire(batch.batch_id)
    assert retired == [batch]
    assert not path.parent.exists()
    spool.retire(batch.batch_id)
    assert retired == [batch]


@pytest.mark.parametrize("kind", ["foreign", "symlink", "hardlink", "fifo", "directory", "mode"])
def test_foreign_or_unsafe_recipe_inode_is_preserved_before_callback_and_unlink(
    private_root: Path, tmp_path: Path, kind: str
) -> None:
    retired: list[RegisteredBatch] = []
    spool, batch = make_spool(private_root, retired.append), registered()
    spool.stage(batch)
    path = recipe_path(private_root, batch)
    outside = tmp_path / "foreign-original-data"
    private_file(outside, b"foreign target must survive\n")
    if kind == "foreign":
        path = path.parent / "foreign.recipe"
        private_file(path, RECIPE)
    elif kind == "symlink":
        path.symlink_to(outside)
    elif kind == "hardlink":
        os.link(outside, path)
    elif kind == "fifo":
        os.mkfifo(path, 0o600)
    elif kind == "directory":
        path.mkdir(mode=0o700)
    else:
        publish(spool, batch)
        path.chmod(0o640)
    before = path.lstat()
    names = {entry.name for entry in path.parent.iterdir()}
    error = OSError if kind == "symlink" else LabSpoolError
    reason = (
        os.strerror(errno.ELOOP)
        if kind == "symlink"
        else "LAB_SPOOL_FOREIGN_ENTRY"
        if kind == "foreign"
        else "LAB_SPOOL_PRIVATE_REGULAR_INPUT_REQUIRED"
    )
    with pytest.raises(error, match=reason):
        spool.retire(batch.batch_id)
    assert retired == []
    assert {entry.name for entry in path.parent.iterdir()} == names
    assert path.lstat().st_ino == before.st_ino
    assert path.lstat().st_mode == before.st_mode
    assert outside.read_bytes() == b"foreign target must survive\n"
    assert spool.batch(batch.batch_id) == batch
