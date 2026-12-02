"""Real Linux filesystem delivery: crash boundaries, canonical/sealed external inputs."""

from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.lab import make_job, make_report
from trader_lab.bundle import JobBundle, decode_bundle, write_bundle


def test_publish_is_complete_private_and_survives_a_second_open(tmp_path: Path) -> None:
    bundle = JobBundle.build(make_job(), (make_report(),))
    path = write_bundle(tmp_path, bundle, max_bytes=100_000)
    data = path.read_bytes()
    assert path.stat().st_mode & 0o777 == 0o600
    assert decode_bundle(data, max_bytes=100_000, max_records=1) == bundle
    assert tuple(p.name for p in tmp_path.iterdir()) == (path.name,)
    with pytest.raises(FileExistsError):
        write_bundle(tmp_path, bundle, max_bytes=100_000)
    assert path.read_bytes() == data
    assert not (tmp_path / (path.name + ".pending")).exists()


@pytest.mark.parametrize("limit", [1, 100])
def test_allocation_failure_leaves_no_delivery_or_pending_file(tmp_path: Path, limit: int) -> None:
    with pytest.raises(ValueError, match="allocation"):
        write_bundle(tmp_path, JobBundle.build(make_job(), (make_report(),)), max_bytes=limit)
    assert tuple(tmp_path.iterdir()) == ()


def test_stale_pending_is_preserved_for_its_owner(tmp_path: Path) -> None:
    bundle = JobBundle.build(make_job(), (make_report(),))
    pending = tmp_path / (bundle.job.digest() + ".bundle.pending")
    pending.write_bytes(b"interrupted producer")
    with pytest.raises(FileExistsError):
        write_bundle(tmp_path, bundle, max_bytes=100_000)
    assert pending.read_bytes() == b"interrupted producer"


@pytest.mark.parametrize("mutation", ["truncate", "whitespace", "record", "trailing", "count"])
def test_boundary_rejects_incomplete_noncanonical_or_unsealed_input(mutation: str) -> None:
    bundle = JobBundle.build(make_job(), (make_report(),))
    data = b"".join(bundle.lines())
    match mutation:
        case "truncate":
            data = data[:-1]
        case "whitespace":
            data = b" " + data
        case "record":
            data = data.replace(b'"trade_count":2', b'"trade_count":3')
        case "trailing":
            data += b"\n"
        case "count":
            pass
    with pytest.raises(ValueError, match=r"complete|canonical|seal|count"):
        decode_bundle(data, max_bytes=100_000, max_records=0 if mutation == "count" else 1)


def test_another_job_cannot_supply_rows_under_this_seal() -> None:
    bundle = JobBundle.build(make_job(), (make_report(),))
    other = make_job().model_copy(update={"trial_ref": "another-trial"})
    incoming = replace(bundle, job=other)
    with pytest.raises(ValueError, match=r"exact job|actual job|context"):
        decode_bundle(b"".join(incoming.lines()), max_bytes=100_000, max_records=1)
