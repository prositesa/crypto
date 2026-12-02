"""Calibration window/port DATA controls; no Root or native execution is claimed."""

# ruff: noqa: INP001 -- Existing standalone IMAGE deployment test namespace.

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from deploy.router import sbox_release as release
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image


def request() -> release.CalibrationRequest:
    return release.CalibrationRequest(
        "a" * 40,
        "P6-CALIBRATION--role-" + "b" * 32,
        Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip(),
        11,
        97,
    )


def forbidden_clock() -> int:
    pytest.fail("a supplied deadline must not be renewed by another clock read")


def test_calibration_operations_share_one_original_absolute_window() -> None:
    window = request()
    owner = release.prepare(
        SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=forbidden_clock)),
        calibration=window,
    )
    assert owner._operation_deadline("start", 11) == 97
    assert owner._operation_deadline("build", 19) == 97
    assert owner._operation_deadline("export", 96) == 97
    assert owner._retire_budget_ms is None
    assert owner._job_retirement_deadline(None) == 97
    assert owner.retirement_deadline(101) == 97
    with pytest.raises(release.SboxReleaseError, match="SBOX_ACTIVATION_TIMING_UNQUALIFIED"):
        _ = owner.timing
    assert (
        release.START_CHECK_MS,
        release.BUILD_JOB_MS,
        release.EXPORT_JOB_MS,
        release.RETIRE_JOB_MS,
    ) == (None, None, None, None)


@pytest.mark.parametrize("now", [10, 97, 101])
def test_calibration_expiry_or_clock_rollback_never_becomes_a_new_window(now: int) -> None:
    window = request()
    with pytest.raises(release.SboxReleaseError, match="SBOX_CALIBRATION_WINDOW_REFUSED"):
        window.require_current(now, window.boot_id)


def test_calibration_requires_the_same_boot_clock() -> None:
    with pytest.raises(release.SboxReleaseError, match="SBOX_CALIBRATION_WINDOW_REFUSED"):
        request().require_current(19, "different-boot")


def test_calibration_cannot_be_mixed_with_production_timing() -> None:
    with pytest.raises(release.SboxReleaseError, match="SBOX_CALIBRATION_MIXED_TIMING_REFUSED"):
        release.prepare(object(), timing=release.Timing(1, 2, 3, 4), calibration=request())


def test_production_deadline_semantics_add_no_observer_clock_reads() -> None:
    owner = release.prepare(
        SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=forbidden_clock)),
        timing=release.Timing(1, 2, 3, 4),
    )
    assert owner.timing_observer is None
    assert owner._operation_deadline("start", 11) == 11 + release.NS
    assert owner._operation_deadline("build", 11) == 11 + 2 * release.NS
    assert owner._operation_deadline("export", 11) == 11 + 3 * release.NS
    assert owner.retirement_deadline(11) == 11 + 4 * release.NS


def test_calibration_requires_the_paired_internal_key_port_before_fd3_is_touched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = request()
    observer = release.TimingObserver(
        window.source_head, window.run_reference, "public-load-reference", window.boot_id, 8
    )
    keys = kernel.KeyPayload(bytearray(b"public transport DATA"))

    def forbidden_kernel() -> image.Kernel:
        pytest.fail("an incomplete calibration port must not load a kernel or consume FD3")

    monkeypatch.setattr(image, "load_kernel", forbidden_kernel)
    try:
        with pytest.raises(image.ImageError, match="IMAGE sbox calibration key port refused"):
            image._serve_sbox(calibration=window)
        with pytest.raises(image.ImageError, match="IMAGE sbox calibration key port refused"):
            image._serve_sbox(calibration_key_port=image.CalibrationKeyPort(keys, observer))
    finally:
        keys.close()
