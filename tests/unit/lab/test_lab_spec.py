"""BT1 pre-registration is by existing-rule hashes, not a replacement grammar."""

from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.lab import HASH_B, make_job
from trader_domain.lab_spec import ExperimentSpec, JobSpec, RunManifest, TimeWindow
from trader_domain.lab_vocab import ModelVersions, ResultContext


def test_every_spec_round_trips_and_run_manifest_binds_the_exact_job() -> None:
    job = make_job()
    assert ExperimentSpec.from_bytes(job.experiment.canonical_bytes()) == job.experiment
    assert JobSpec.from_bytes(job.canonical_bytes()) == job
    manifest = RunManifest.for_job(job)
    assert RunManifest.from_bytes(manifest.canonical_bytes()) == manifest
    manifest.require_job(job)
    assert manifest.job_sha256 == job.digest()


@pytest.mark.parametrize(
    "changes",
    [
        {"seeds": ()},
        {"seeds": (7, 7)},
        {"seeds": (8, 7)},
        {"success_keys": ()},
        {"success_keys": ("z", "a")},
        {"rule_grammar": {}},
        {"param_spec_sha256": "bad"},
    ],
)
def test_pre_registration_rejects_ambiguous_or_unreferenced_inputs(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ExperimentSpec.model_validate({**make_job().experiment.model_dump(), **changes})


def test_window_is_half_open_and_job_model_or_seed_mismatch_rejects() -> None:
    with pytest.raises(ValidationError):
        TimeWindow(start_ns=2, end_ns=2)
    job = make_job()
    for change in (
        {"seed": 8},
        {
            "models": ModelVersions(
                fill_model_version="changed",
                cost_model_version="cost-v1",
                latency_model_version="latency-v1",
            )
        },
    ):
        context = ResultContext.model_validate({**job.context.model_dump(), **change})
        with pytest.raises(ValidationError, match="pre-registration"):
            JobSpec.model_validate({**job.model_dump(), "context": context})


def test_run_manifest_does_not_accept_a_different_lock_or_data_identity() -> None:
    job = make_job()
    manifest = RunManifest.for_job(job)
    changed = RunManifest.model_validate({**manifest.model_dump(), "data_manifest_hash": HASH_B})
    with pytest.raises(ValueError, match="exact job"):
        changed.require_job(job)
