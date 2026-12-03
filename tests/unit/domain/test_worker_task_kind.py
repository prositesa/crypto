"""The study purpose extends the original worker request without minting a trial."""

import json
from typing import Literal

import pytest
from pydantic import ValidationError

from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_worker import BacktestMode, ResourceAdmission, WorkerRequest

LEGACY_WIRE = (
    '{"bar_capacity":1,"deadline_mono_ns":1000,"deadline_utc_ns":1000,'
    '"delivery_deadline_mono_ns":2000,"job_fd":9,"job_sha256":"'
    + "a"
    * 64
    + '","max_cases":0,"max_events":0,"max_job_bytes":1024,"max_output_bytes":4096,'
    '"max_recipe_bytes":2048,"mode":"R","output_fd":11,"recipe_fd":10,'
    '"recipe_sha256":"'
    + "b"
    * 64
    + '","reference_risk_fraction":null,"resources":{"address_space_bytes":1048576,'
    '"cpu_seconds":1,"file_size_bytes":0,"gid":1006,"open_files":32,'
    '"processes":1,"uid":1006}}'
)


def request(task_kind: Literal["STUDY_MEASUREMENTS"] | None = None) -> WorkerRequest:
    return WorkerRequest(
        job_fd=9,
        recipe_fd=10,
        output_fd=11,
        job_sha256="a" * 64,
        recipe_sha256="b" * 64,
        deadline_utc_ns=1000,
        deadline_mono_ns=1000,
        delivery_deadline_mono_ns=2000,
        max_job_bytes=1024,
        max_recipe_bytes=2048,
        max_output_bytes=4096,
        max_events=0,
        max_cases=0,
        bar_capacity=1,
        mode=BacktestMode.REFERENCE,
        reference_risk_fraction=None,
        resources=ResourceAdmission(
            uid=1006,
            gid=1006,
            address_space_bytes=1048576,
            cpu_seconds=1,
            open_files=32,
            file_size_bytes=0,
            processes=1,
        ),
        task_kind=task_kind,
    )


def test_legacy_request_keeps_exact_wire_and_ordinary_trial_purpose() -> None:
    original = request()
    assert original.task_kind is None
    assert original.canonical_bytes() == LEGACY_WIRE.encode("ascii")
    assert WorkerRequest.from_bytes(LEGACY_WIRE.encode("ascii")) == original


def test_study_task_adds_only_its_closed_purpose_to_the_original_request() -> None:
    study = request("STUDY_MEASUREMENTS")
    expected = LEGACY_WIRE[:-1] + ',"task_kind":"STUDY_MEASUREMENTS"}'
    assert study.canonical_bytes() == expected.encode("ascii")
    assert WorkerRequest.from_bytes(expected.encode("ascii")) == study
    body = json.loads(expected)
    del body["task_kind"]
    assert canonical_bytes(body) == request().canonical_bytes()


@pytest.mark.parametrize("value", ["TRIAL", "BACKTEST_JOB", "MODEL_INFERENCE", "", False, 1, []])
def test_external_task_purpose_is_closed(value: object) -> None:
    body = json.loads(LEGACY_WIRE)
    body["task_kind"] = value
    with pytest.raises(ValidationError):
        WorkerRequest.from_bytes(canonical_bytes(body))
