"""Run the retained AnyIO preparation models on Linux, without transport effects.

The frozen untyped models are public DATA, not type-checked product modules. Only
their module-level fixture locations change. Operational helper bytes remain
original; this suite cannot qualify a real router identity or deploy operation.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from typing import Final
from unittest import TestCase as _UnitCase
from unittest import TestResult as _UnitResult

import pytest

_DATA: Final = Path(__file__).resolve().parents[2] / "data" / "anyio_native_transport_6c8"
_FILES: Final = (
    (
        "native_maintenance_DRAFT.py.txt",
        "native_maintenance_DRAFT.py",
        "c0e49f4afe71c9fd934b94be3419581da9a35eaf38dec7ff767d7e6ea1909084",
    ),
    (
        "after_file_DRAFT.py.txt",
        "after_file_DRAFT.py",
        "0dbc954d13d7adcc9ff22530e01e67af3ab347b0ce66375a43be601b5cbdbd24",
    ),
    (
        "transport_host_DRAFT.py.txt",
        "transport_host_DRAFT.py",
        "9283139c561a0264aaab680cdc1059e8161945799d25e1a6cdf4c346f64fc0fd",
    ),
    (
        "sync_state_original_c186.py.txt",
        "sync_state_original_c186.py",
        "ba251eee7f9d262899cdca42d5a8af49b377c2df12087f7989f9b1c5a957a6d9",
    ),
    (
        "check_anyio_transport_preparation.py.txt",
        "check_anyio_transport_preparation.py",
        "56262e4c21745e2e56c90c421538bddd0fa23904613aae5cc6c693c752cf331e",
    ),
    (
        "inputs/requirements.lock",
        "inputs/requirements.lock",
        "ec4bc709a410eb7d62fd3779f85a9c3cbaae0246374cb531a15d6f5f1bc7fbb9",
    ),
)
_CASE_NAMES: Final = (
    "test_exact_after_subset",
    "test_envelope_positive_and_bootstrap",
    "test_envelope_hostile_inputs",
    "test_invalid_asset_refuses_before_open",
    "test_file_check_first_id_original_id_and_mismatch",
    "test_file_check_rejects_symlink_multiple_links_and_changed_named_file",
    "test_unknown_namespace_stops_cleanup_before_unlink",
    "test_census_tmp_and_sidecars_are_not_owned",
    "test_cleanup_does_not_unlink_changed_original",
    "test_observer_original_done_failure_exception_and_wrong_argv",
    "test_frozen_context_all_other_identities_held",
    "test_first_after_ids_cannot_be_freshly_adopted_or_duplicated",
    "test_manifest_exact_original_parser_and_windows_command_bound",
    "test_root_release_refuses_wrong_action_binding_window",
    "test_bounded_drain_keeps_exact_prefix_and_never_signals_or_reaps",
    "test_retire_requires_verified_original_unreaped_session",
    "test_owned_retire_signals_only_original_group_then_reaps",
    "test_existing_runner_lock_open_is_nonblocking_and_never_created_or_written",
    "test_original_resolution_missing_eof_holds_and_refuses_cleanup",
    "test_cleanup_requires_archived_original_resolver_reaped_and_exact_bytes",
)


def _materialize_models(scratch: Path) -> Path:
    assert not tuple(scratch.iterdir()), "Model scratch must be fresh and owned by this case"
    for source_name, target_name, expected_sha in _FILES:
        raw = (_DATA / source_name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected_sha
        target = scratch / target_name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(raw)
        assert target.read_bytes() == raw
    return scratch / "check_anyio_transport_preparation.py"


def _model_class(model_path: Path) -> type[_UnitCase]:
    spec = importlib.util.spec_from_file_location("_anyio_transport_linux_models", model_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    candidate = vars(module).get("Checks")
    assert isinstance(candidate, type)
    assert issubclass(candidate, _UnitCase)
    actual_names = tuple(name for name in vars(candidate) if name.startswith("test_"))
    assert actual_names == _CASE_NAMES
    return candidate


@pytest.mark.parametrize("case_name", _CASE_NAMES, ids=_CASE_NAMES)
def test_original_transport_preparation_case(tmp_path: Path, case_name: str) -> None:
    assert sys.platform == "linux", "Preparation models run on Linux only"
    model_class = _model_class(_materialize_models(tmp_path))
    result = _UnitResult()
    model_class(case_name).run(result)
    assert result.testsRun == 1
    assert result.failures == []
    assert result.errors == []
    assert result.skipped == []
    assert result.expectedFailures == []
    assert result.unexpectedSuccesses == []
