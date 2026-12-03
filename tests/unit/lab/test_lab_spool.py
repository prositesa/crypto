"""Core job inputs, durable terminal receipts and bounded descriptor/lifecycle ownership."""

import errno
import os
import stat
from asyncio import CancelledError
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_ledger import jobs, policy, registration
from trader.learn.lab.spool import FileLabSpool, LabSpoolError
from trader.store.repos.lab import RegisteredBatch
from trader_domain.lab_ledger import FailedTrial

ALLOCATION = 1024 * 1024
DEADLINE = 9_000_000_000_000_000_000


def registered() -> RegisteredBatch:
    return RegisteredBatch(
        registration=registration(), jobs=jobs(), policy=policy(), deadline_utc_ns=DEADLINE
    )


def make_spool(directory: Path, callback: Callable[[RegisteredBatch], None]) -> FileLabSpool:
    return FileLabSpool(
        directory,
        max_batch_bytes=ALLOCATION,
        max_job_bytes=ALLOCATION,
        max_failure_bytes=ALLOCATION,
        retire_results=callback,
    )


def job_bytes(spool: FileLabSpool, batch_id: str, job_sha256: str) -> bytes:
    with spool.open_job(batch_id, job_sha256) as descriptor:
        return os.read(descriptor, ALLOCATION)


@pytest.fixture
def private_root(tmp_path: Path) -> Path:
    path = tmp_path / "core-spool"
    path.mkdir(mode=0o700)
    return path


def test_stage_is_durable_identical_and_preserves_the_original_deadline(private_root: Path) -> None:
    retired: list[RegisteredBatch] = []
    spool, batch = make_spool(private_root, retired.append), registered()
    spool.stage(batch)
    spool.stage(batch)
    restarted = make_spool(private_root, retired.append)
    assert restarted.batch(batch.batch_id) == batch
    assert restarted.batch(batch.batch_id).deadline_utc_ns == DEADLINE
    directory = private_root / batch.batch_id
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert {path.name for path in directory.iterdir()} == {
        "batch.ready",
        *(job.digest() + ".job" for job in batch.jobs),
    }
    for path in directory.iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert retired == []


def test_concurrent_identical_stage_has_one_complete_input_set(private_root: Path) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = tuple(executor.submit(spool.stage, batch) for _ in range(2))
        for future in futures:
            future.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    assert spool.batch(batch.batch_id) == batch
    assert len(tuple((private_root / batch.batch_id).iterdir())) == len(batch.jobs) + 1


def test_open_job_is_registered_read_only_and_closed_on_cancellation(private_root: Path) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    captured: list[int] = []

    def cancel_reader() -> None:
        with spool.open_job(batch.batch_id, batch.jobs[0].digest()) as descriptor:
            captured.append(descriptor)
            assert not os.get_inheritable(descriptor)
            assert os.read(descriptor, ALLOCATION) == batch.jobs[0].canonical_bytes()
            with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as refused:
                os.write(descriptor, b"change")
            assert refused.value.errno == errno.EBADF
            raise CancelledError

    with pytest.raises(CancelledError):
        cancel_reader()
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as closed:
        os.fstat(captured[0])
    assert closed.value.errno == errno.EBADF
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_JOB_NOT_REGISTERED"):
        job_bytes(spool, batch.batch_id, "0" * 64)


def test_partial_batch_is_not_ready_and_restart_completes_it(
    private_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    real_link = os.link
    second = batch.jobs[1].digest() + ".job"

    def fail_second(
        source: str, destination: str, *, dst_dir_fd: int, follow_symlinks: bool
    ) -> None:
        if destination == second:
            raise OSError("injected failure before second job publication")
        real_link(source, destination, dst_dir_fd=dst_dir_fd, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(os, "link", fail_second)
    with pytest.raises(OSError, match="injected failure"):
        spool.stage(batch)
    directory = private_root / batch.batch_id
    assert {path.name for path in directory.iterdir()} == {batch.jobs[0].digest() + ".job"}
    with pytest.raises(FileNotFoundError):
        spool.batch(batch.batch_id)
    monkeypatch.setattr(os, "link", real_link)
    make_spool(private_root, lambda _: None).stage(batch)
    assert spool.batch(batch.batch_id) == batch


def test_failed_anonymous_write_leaves_no_named_partial_file(
    private_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    real_write = os.write

    def refuse_write(_descriptor: int, _data: object) -> int:
        raise OSError("injected write failure")

    monkeypatch.setattr(os, "write", refuse_write)
    with pytest.raises(OSError, match="injected write failure"):
        spool.stage(batch)
    assert tuple((private_root / batch.batch_id).iterdir()) == ()
    monkeypatch.setattr(os, "write", real_write)
    spool.stage(batch)
    assert spool.batch(batch.batch_id) == batch


def test_existing_foreign_input_is_not_replaced(private_root: Path) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    directory = private_root / batch.batch_id
    directory.mkdir(mode=0o700)
    foreign = directory / (batch.jobs[0].digest() + ".job")
    descriptor = os.open(foreign, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(b"pre-existing foreign input")
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_INPUT_CONFLICT"):
        spool.stage(batch)
    assert foreign.read_bytes() == b"pre-existing foreign input"
    assert not (directory / "batch.ready").exists()


def test_job_symlink_is_refused_without_following_it(private_root: Path, tmp_path: Path) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"outside input")
    path = private_root / batch.batch_id / (batch.jobs[0].digest() + ".job")
    path.unlink()
    path.symlink_to(outside)
    with pytest.raises(OSError, match=os.strerror(errno.ELOOP)):
        job_bytes(spool, batch.batch_id, batch.jobs[0].digest())
    assert outside.read_bytes() == b"outside input"


def test_ancestor_symlink_is_refused(private_root: Path, tmp_path: Path) -> None:
    link = tmp_path / "linked-parent"
    link.symlink_to(private_root.parent, target_is_directory=True)
    spool = make_spool(link / private_root.name, lambda _: None)
    with pytest.raises(NotADirectoryError):
        spool.stage(registered())
    assert tuple(private_root.iterdir()) == ()


@pytest.mark.parametrize("entry", ["foreign.txt", "nested"])
def test_unknown_entry_is_preserved_before_result_retirement(
    private_root: Path, entry: str
) -> None:
    retired: list[RegisteredBatch] = []
    spool, batch = make_spool(private_root, retired.append), registered()
    spool.stage(batch)
    foreign = private_root / batch.batch_id / entry
    if entry == "nested":
        foreign.mkdir()
    else:
        foreign.write_bytes(b"foreign")
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_FOREIGN_ENTRY"):
        spool.retire(batch.batch_id)
    assert foreign.exists()
    assert retired == []
    assert spool.batch(batch.batch_id) == batch


@pytest.mark.parametrize("exception", [OSError, CancelledError])
def test_callback_failure_retains_inputs_and_failure_receipts(
    private_root: Path, exception: type[BaseException]
) -> None:
    def refuse(_batch: RegisteredBatch) -> None:
        raise exception("injected result-retirement failure")

    spool, batch = make_spool(private_root, refuse), registered()
    failed = FailedTrial(job=batch.jobs[0], outcome="FAILED", reason="actual worker failure")
    spool.stage(batch)
    spool.record_failure(batch.batch_id, failed)
    with pytest.raises(exception, match="injected result-retirement failure"):
        spool.retire(batch.batch_id)
    assert spool.batch(batch.batch_id) == batch
    assert spool.failures(batch.batch_id) == (failed,)
    retired: list[RegisteredBatch] = []
    restarted = make_spool(private_root, retired.append)
    restarted.retire(batch.batch_id)
    restarted.retire(batch.batch_id)
    assert retired == [batch]
    assert not (private_root / batch.batch_id).exists()


def test_partial_input_retirement_restarts_from_ready_binding(
    private_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    retired: set[str] = set()

    def retire_results(batch: RegisteredBatch) -> None:
        retired.add(batch.batch_id)

    spool, batch = make_spool(private_root, retire_results), registered()
    spool.stage(batch)
    real_unlink = os.unlink
    second = sorted(job.digest() + ".job" for job in batch.jobs)[1]

    def fail_second(path: str, *, dir_fd: int) -> None:
        if path == second:
            raise OSError("injected partial input retirement")
        real_unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "unlink", fail_second)
    with pytest.raises(OSError, match="injected partial input retirement"):
        spool.retire(batch.batch_id)
    assert spool.batch(batch.batch_id) == batch
    monkeypatch.setattr(os, "unlink", real_unlink)
    make_spool(private_root, retire_results).retire(batch.batch_id)
    assert retired == {batch.batch_id}
    assert not (private_root / batch.batch_id).exists()


def test_empty_directory_after_marker_removal_is_retired_idempotently(
    private_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    retired: list[RegisteredBatch] = []
    spool, batch = make_spool(private_root, retired.append), registered()
    spool.stage(batch)
    real_rmdir = os.rmdir

    def refuse_rmdir(_path: str, *, dir_fd: int) -> None:
        assert dir_fd >= 0
        raise OSError("injected final directory retirement failure")

    monkeypatch.setattr(os, "rmdir", refuse_rmdir)
    with pytest.raises(OSError, match="injected final directory retirement failure"):
        spool.retire(batch.batch_id)
    assert tuple((private_root / batch.batch_id).iterdir()) == ()
    monkeypatch.setattr(os, "rmdir", real_rmdir)
    make_spool(private_root, retired.append).retire(batch.batch_id)
    assert retired == [batch]
    assert not (private_root / batch.batch_id).exists()


def test_failed_and_aborted_receipts_survive_restart_without_duplicate_trials(
    private_root: Path,
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    failures = (
        FailedTrial(job=batch.jobs[0], outcome="FAILED", reason="worker exited unsuccessfully"),
        FailedTrial(job=batch.jobs[1], outcome="ABORTED", reason="original job deadline expired"),
    )
    for failure in reversed(failures):
        spool.record_failure(batch.batch_id, failure)
        spool.record_failure(batch.batch_id, failure)
    restarted = make_spool(private_root, lambda _: None)
    assert restarted.failures(batch.batch_id) == failures
    assert restarted.batch(batch.batch_id).deadline_utc_ns == DEADLINE


def test_conflicting_or_unregistered_failure_cannot_replace_terminal_receipt(
    private_root: Path,
) -> None:
    spool, batch = make_spool(private_root, lambda _: None), registered()
    spool.stage(batch)
    original = FailedTrial(job=batch.jobs[0], outcome="FAILED", reason="worker exited")
    spool.record_failure(batch.batch_id, original)
    changed = FailedTrial(job=batch.jobs[0], outcome="ABORTED", reason="changed terminal result")
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_INPUT_CONFLICT"):
        spool.record_failure(batch.batch_id, changed)
    foreign = FailedTrial(
        job=batch.jobs[0].model_copy(update={"trial_ref": "not-registered"}),
        outcome="FAILED",
        reason="foreign job",
    )
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_FAILURE_BINDING_REQUIRED"):
        spool.record_failure(batch.batch_id, foreign)
    assert spool.failures(batch.batch_id) == (original,)


def test_explicit_allocations_refuse_before_publication(private_root: Path) -> None:
    batch = registered()
    too_small = FileLabSpool(
        private_root,
        max_batch_bytes=1,
        max_job_bytes=ALLOCATION,
        max_failure_bytes=ALLOCATION,
        retire_results=lambda _: None,
    )
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_BATCH_LIMIT"):
        too_small.stage(batch)
    assert tuple(private_root.iterdir()) == ()
    spool = make_spool(private_root, lambda _: None)
    spool.stage(batch)
    failure = FailedTrial(job=batch.jobs[0], outcome="FAILED", reason="worker exited")
    bounded = FileLabSpool(
        private_root,
        max_batch_bytes=ALLOCATION,
        max_job_bytes=ALLOCATION,
        max_failure_bytes=1,
        retire_results=lambda _: None,
    )
    with pytest.raises(LabSpoolError, match="LAB_SPOOL_FAILURE_LIMIT"):
        bounded.record_failure(batch.batch_id, failure)
    assert spool.failures(batch.batch_id) == ()
