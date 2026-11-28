"""Temporary DIAG: original fixed seeds, complete native work, no qualification credit."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shlex
import subprocess
import time
from pathlib import Path

import pytest

from tests.conftest import DEFAULT_PROFILE, EXAMPLES_BY_PROFILE, PROJECT_ROOT
from tests.unit.scaffold import test_hypothesis as original

CALIBRATION_CEILING_S = 3600
CHILD_PREFIX = "P5_SEED_CHILD "
EXPECTED_FILES = (
    'tests/safebox/attestd/test_spawn_profile.py',
    'tests/safebox/frozen/test_gate_properties.py',
    'tests/safebox/gate/test_websock.py',
    'tests/safebox/vault/test_names.py',
    'tests/safebox/vault/test_scrub.py',
    'tests/safebox/vault/test_secret.py',
    'tests/safebox/vault/test_secret_scan.py',
    'tests/unit/binance_read/test_budget.py',
    'tests/unit/binance_read/test_parse_market.py',
    'tests/unit/binance_read/test_parser_robustness.py',
    'tests/unit/binance_read/test_warm_clock_probes.py',
    'tests/unit/boundary/test_scope_kr_rule.py',
    'tests/unit/boundary/test_scope_mv_rule.py',
    'tests/unit/brain/test_ensemble_properties.py',
    'tests/unit/brain/test_output_properties.py',
    'tests/unit/brain/test_scoring_properties.py',
    'tests/unit/bus/test_timers.py',
    'tests/unit/clock/test_offset_alarm_default.py',
    'tests/unit/clock/test_offset_estimator.py',
    'tests/unit/clock/test_offset_snapshot.py',
    'tests/unit/config/test_bootstrap.py',
    'tests/unit/config/test_export_and_scan.py',
    'tests/unit/config/test_posture_and_phase_gate.py',
    'tests/unit/config/test_properties.py',
    'tests/unit/config/test_secret_names_and_depth.py',
    'tests/unit/ctl/test_coin_m_check.py',
    'tests/unit/ctl/test_margin_type_check.py',
    'tests/unit/ctl/test_preflight_checks.py',
    'tests/unit/ctl/test_render.py',
    'tests/unit/ctl/test_trading_status_check.py',
    'tests/unit/domain/test_candles_properties.py',
    'tests/unit/domain/test_contract_segments.py',
    'tests/unit/domain/test_kraken_ws_book_properties.py',
    'tests/unit/domain/test_market_quality_properties.py',
    'tests/unit/domain/test_order_book_properties.py',
    'tests/unit/domain/test_portal_view.py',
    'tests/unit/domain/test_venues.py',
    'tests/unit/domain/test_ws_book_properties.py',
    'tests/unit/exchange_core/test_outcomes.py',
    'tests/unit/execution/test_dispatch_properties.py',
    'tests/unit/execution/test_execution_tools.py',
    'tests/unit/execution/test_oms_properties.py',
    'tests/unit/position/test_position_properties.py',
    'tests/unit/recon/test_reconcile_properties.py',
    'tests/unit/risk/test_engine_gate_properties.py',
    'tests/unit/risk/test_engine_limit_properties.py',
    'tests/unit/risk/test_risk_math_properties.py',
    'tests/unit/risk/test_settlement.py',
    'tests/unit/risk/test_slice_ledger.py',
    'tests/unit/scanner/test_scanner_properties.py',
    'tests/unit/store/test_grade.py',
    'tests/unit/store/test_store_properties.py',
    'tests/unit/store/test_volume.py',
    'tests/unit/store/test_writer_lock.py',
    'tests/unit/stream/test_kraken_dialect.py',
    'tests/unit/transport/test_encoding.py',
    'tests/unit/transport/test_ratelimit_headers.py',
    'tests/unit/transport/test_scrubber.py',
    'tests/unit/transport/test_secret.py',
    'tests/unit/trigger/test_trigger_properties.py',
    'tests/unit/vault/test_names.py',
    'tests/unit/vault/test_scrub.py',
    'tests/unit/vault/test_secret.py',
    'tests/unit/vault/test_vault_states.py',
    'tests/unit/venues/test_coin_map.py',
)


def _raw(value: str | bytes | None) -> bytes:
    if value is None:
        return b""
    return value if isinstance(value, bytes) else value.encode("utf-8", errors="backslashreplace")


def _child_state(raw: bytes) -> dict[str, object]:
    """Observed records only: a timeout cannot manufacture a session end or completion."""
    state: dict[str, object] = {"last_session": None, "last_started_node": None,
                                "last_report": None, "session_end": None}
    completed: set[str] = set()
    invalid: list[str] = []
    for line in raw.decode("utf-8", errors="replace").splitlines():
        if not line.startswith(CHILD_PREFIX):
            continue
        try:
            event = json.loads(line.removeprefix(CHILD_PREFIX))
        except json.JSONDecodeError as error:
            invalid.append(str(error))
            continue
        kind = event["kind"]
        if kind == "SESSION_START":
            state["last_session"] = event
        elif kind == "NODE_START":
            state["last_started_node"] = event
        elif kind == "NODE_REPORT":
            state["last_report"] = event
            if event["when"] == "teardown":
                completed.add(event["nodeid"])
        elif kind == "SESSION_END":
            state["session_end"] = event
    state["observed_teardown_count"] = len(completed)
    state["event_parse_errors"] = invalid
    return state


def _publish(
    capsys: pytest.CaptureFixture[str], seed: int, payloads: dict[str, bytes],
    primary: BaseException | None, failures: list[BaseException],
) -> None:
    """All bytes survive Gate's normal stdout retrieval, including successful pytest capture."""
    for name, raw in payloads.items():
        try:
            encoded = base64.b64encode(raw).decode("ascii")
            with capsys.disabled():
                print(f"\nBEGIN_P5_SEED_CALIBRATION seed={seed} name={name} "
                      f"bytes={len(raw)} sha256={hashlib.sha256(raw).hexdigest()}", flush=True)
                for offset in range(0, len(encoded), 120):
                    print(encoded[offset:offset + 120], flush=True)
                print(f"END_P5_SEED_CALIBRATION seed={seed} name={name}", flush=True)
        except BaseException as error:
            failures.append(error)
    if failures:
        errors = [primary, *failures] if primary is not None else failures
        raise BaseExceptionGroup("seed calibration primary/reporting failures", errors)


def _finish(
    capsys: pytest.CaptureFixture[str], seed_record: tuple[int, dict[str, object]],
    done: subprocess.CompletedProcess[str] | None, primary: BaseException | None,
    junit: Path,
) -> None:
    seed, metadata = seed_record
    failures: list[BaseException] = []
    if done is not None:
        stdout, stderr = _raw(done.stdout), _raw(done.stderr)
        metadata.update(command=done.args, returncode=done.returncode)
    elif isinstance(primary, subprocess.TimeoutExpired):
        stdout, stderr = _raw(primary.output), _raw(primary.stderr)
        metadata.update(command=primary.cmd, returncode=None, timed_out_after_s=primary.timeout)
    else:
        stdout, stderr = b"", b""
        metadata.update(command=None, returncode=None)
    payloads = {"stdout.bin": stdout, "stderr.bin": stderr}
    try:
        metadata["child_observations"] = _child_state(stdout)
        metadata["junit_available"] = junit.is_file()
        if junit.is_file():
            payloads["junit.xml"] = junit.read_bytes()
    except BaseException as error:
        failures.append(error)
    try:
        metadata["reporting_errors"] = [repr(error) for error in failures]
        payloads["metadata.json"] = json.dumps(metadata, ensure_ascii=True, sort_keys=True).encode()
    except BaseException as error:
        failures.append(error)
    _publish(capsys, seed, payloads, primary, failures)


@pytest.mark.parametrize("seed", (1, 2))
def test_original_fixed_seed_complete_native_work(
    seed: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Select this whole temporary file without -x; its two original seeds run serially."""
    assert original.SEEDS == (1, 2)
    assert DEFAULT_PROFILE == "dev" and EXAMPLES_BY_PROFILE["dev"] == 100
    assert original.REAP_TIMEOUT_S == 60
    files = original.property_test_files()
    assert tuple(path.relative_to(PROJECT_ROOT).as_posix() for path in files) == EXPECTED_FILES
    junit = tmp_path / "seed-results.xml"
    additions = shlex.join(["-vv", "--durations=0", f"--junitxml={junit}",
                            "-p", "tests.support.p5_seed_calibration_observer"])
    inherited = os.environ.get("PYTEST_ADDOPTS", "")
    metadata: dict[str, object] = {
        "mode": "DIAG_ONLY_COMPLETE_WORK_NOT_FINAL_TIMEOUT", "seed": seed,
        "diagnostic_ceiling_s": CALIBRATION_CEILING_S,
        "original_timeout_s": original.SEEDED_RUN_TIMEOUT_S,
        "original_reap_timeout_s": original.REAP_TIMEOUT_S,
        "profile": "dev", "profile_max_examples": 100, "module_count": len(files),
        "markers": "hypothesis and not probes and not soak", "forced_pythonutf8": "1",
        "reporting_addopts": additions,
        "inherited_addopts_sha256": hashlib.sha256(inherited.encode()).hexdigest(),
        "cwd": str(PROJECT_ROOT), "basetemp": str(tmp_path / "nested"),
        "property_sha256": {path.relative_to(PROJECT_ROOT).as_posix():
                            hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
    }
    done: subprocess.CompletedProcess[str] | None = None
    primary: BaseException | None = None
    started = time.monotonic_ns()
    try:
        with monkeypatch.context() as calibration:
            calibration.setattr(original, "SEEDED_RUN_TIMEOUT_S", CALIBRATION_CEILING_S)
            calibration.setenv("PYTEST_ADDOPTS", f"{inherited} {additions}".strip())
            done = original.run_under_seed(files, seed, cwd=PROJECT_ROOT,
                                           basetemp=tmp_path / "nested")
        assert done.returncode == 0, f"original seed {seed} failed; see retained raw sections"
        assert junit.is_file(), "completed child produced no JUnit data"
        assert _child_state(_raw(done.stdout))["session_end"] is not None
    except BaseException as error:
        primary = error
        raise
    finally:
        metadata.update(elapsed_ns=time.monotonic_ns() - started,
                        completed_process_returned=done is not None,
                        error_type=None if primary is None else type(primary).__name__)
        _finish(capsys, (seed, metadata), done, primary, junit)
