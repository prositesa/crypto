"""Original private spool custody for the closed whole-study subject and recipe."""

from __future__ import annotations

import errno
import os
from asyncio import CancelledError
from typing import TYPE_CHECKING

import pytest

from tests.unit.lab.test_study_worker import inputs
from trader.learn.lab.spool import FileLabSpool, LabSpoolError
from trader_domain.lab_study_measurements import StudyMeasurementSpec
from trader_domain.lab_vocab import CodeVersion

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.lab_batch import RegisteredBatch


def _spool(directory: Path, retired: list[RegisteredBatch]) -> FileLabSpool:
    return FileLabSpool(
        directory,
        max_batch_bytes=1_048_576,
        max_job_bytes=1_048_576,
        max_failure_bytes=1_048_576,
        retire_results=retired.append,
        max_study_subject_bytes=1_048_576,
        max_study_recipe_bytes=8_388_608,
    )


def test_actual_subject_and_recipe_are_private_readonly_idempotent_and_retired(
    tmp_path: Path,
) -> None:
    root = tmp_path / "original-private-batch-spool"
    root.mkdir(mode=0o700)
    retired: list[RegisteredBatch] = []
    spec, packet = inputs()
    spool = _spool(root, retired)
    spool.stage(spec.batch)
    for _ in range(2):
        spool.publish_study_subject(spec)
        spool.publish_study_recipe(
            spec.batch.batch_id,
            spec.digest(),
            packet.canonical_bytes(),
            expected_sha256=packet.digest(),
            checkpoint=lambda: None,
        )
    restarted = _spool(root, retired)
    with restarted.open_study_subject(spec.batch.batch_id, spec.digest()) as (stored, fd):
        assert stored == spec
        assert os.read(fd, 1_048_576) == spec.canonical_bytes()
        assert not os.get_inheritable(fd)
        with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as refused:
            os.write(fd, b"change")
        assert refused.value.errno == errno.EBADF
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as closed:
        os.fstat(fd)
    assert closed.value.errno == errno.EBADF
    with restarted.open_study_recipe(
        spec.batch.batch_id,
        spec.digest(),
        expected_sha256=packet.digest(),
        checkpoint=lambda: None,
    ) as recipe:
        assert os.read(recipe, 8_388_608) == packet.canonical_bytes()
    assert len(tuple((root / spec.batch.batch_id).iterdir())) == 5
    assert restarted.failures(spec.batch.batch_id) == ()
    restarted.retire(spec.batch.batch_id)
    assert retired == [spec.batch]
    assert tuple(root.iterdir()) == ()


def test_selected_study_allocations_are_required_without_inventing_defaults(tmp_path: Path) -> None:
    root = tmp_path / "original-private-batch-spool"
    root.mkdir(mode=0o700)
    spec, _ = inputs()
    spool = FileLabSpool(
        root,
        max_batch_bytes=1_048_576,
        max_job_bytes=1_048_576,
        max_failure_bytes=1_048_576,
        retire_results=lambda _: None,
    )
    spool.stage(spec.batch)
    with pytest.raises(LabSpoolError, match="STUDY_ALLOCATIONS_UNAVAILABLE"):
        spool.publish_study_subject(spec)
    assert {path.name for path in (root / spec.batch.batch_id).iterdir()} == {
        "batch.ready",
        *(job.digest() + ".job" for job in spec.batch.jobs),
    }


def test_changed_duplicate_subject_cannot_replace_retained_measurement_source(
    tmp_path: Path,
) -> None:
    root = tmp_path / "original-private-batch-spool"
    root.mkdir(mode=0o700)
    retired: list[RegisteredBatch] = []
    spec, _ = inputs()
    spool = _spool(root, retired)
    spool.stage(spec.batch)
    spool.publish_study_subject(spec)
    different_code = CodeVersion.model_validate(
        {**spec.measurement_code_version.model_dump(mode="python"), "src_tree_sha256": "f" * 64},
        strict=True,
    )
    different = StudyMeasurementSpec(batch=spec.batch, measurement_code_version=different_code)
    with pytest.raises(LabSpoolError, match="INPUT_CONFLICT"):
        spool.publish_study_subject(different)
    with spool.open_study_subject(spec.batch.batch_id, spec.digest()) as (retained, _):
        assert retained == spec


def test_recipe_descriptor_closes_on_actual_reader_cancellation(tmp_path: Path) -> None:
    root = tmp_path / "original-private-batch-spool"
    root.mkdir(mode=0o700)
    retired: list[RegisteredBatch] = []
    spec, packet = inputs()
    spool = _spool(root, retired)
    spool.stage(spec.batch)
    spool.publish_study_subject(spec)
    spool.publish_study_recipe(
        spec.batch.batch_id,
        spec.digest(),
        packet.canonical_bytes(),
        expected_sha256=packet.digest(),
        checkpoint=lambda: None,
    )
    captured: list[int] = []

    def read_then_cancel() -> None:
        with spool.open_study_recipe(
            spec.batch.batch_id,
            spec.digest(),
            expected_sha256=packet.digest(),
            checkpoint=lambda: None,
        ) as descriptor:
            captured.append(descriptor)
            raise CancelledError

    with pytest.raises(CancelledError):
        read_then_cancel()
    assert len(captured) == 1
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as closed:
        os.fstat(captured[0])
    assert closed.value.errno == errno.EBADF


def test_orphan_recipe_refuses_retirement_before_result_or_any_owned_deletion(
    tmp_path: Path,
) -> None:
    root = tmp_path / "original-private-batch-spool"
    root.mkdir(mode=0o700)
    retired: list[RegisteredBatch] = []
    spec, packet = inputs()
    spool = _spool(root, retired)
    spool.stage(spec.batch)
    spool.publish_study_subject(spec)
    spool.publish_study_recipe(
        spec.batch.batch_id,
        spec.digest(),
        packet.canonical_bytes(),
        expected_sha256=packet.digest(),
        checkpoint=lambda: None,
    )
    directory = root / spec.batch.batch_id
    (directory / "study.subject").unlink()
    before = {path.name for path in directory.iterdir()}
    with pytest.raises(LabSpoolError, match="STUDY_SUBJECT_REQUIRED"):
        spool.retire(spec.batch.batch_id)
    assert {path.name for path in directory.iterdir()} == before
    assert retired == []
