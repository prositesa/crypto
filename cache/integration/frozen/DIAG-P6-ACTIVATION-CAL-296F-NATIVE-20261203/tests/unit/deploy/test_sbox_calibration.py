"""Calibration window/port DATA controls; no Root or native execution is claimed."""

# ruff: noqa: INP001 -- Existing standalone IMAGE deployment test namespace.

from __future__ import annotations

import os
import signal
from pathlib import Path
from threading import Event, Thread
from types import SimpleNamespace

import pytest
from deploy.router import sbox_release as release
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from scripts import linux_si9_root_control as control
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS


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


@pytest.mark.parametrize(
    ("cycle", "result", "label"), [("COLD", 0, "INIT"), ("WARM", 78, "FINALIZED_WARM")]
)
def test_calibration_classifies_the_original_init_result(
    cycle: str, result: int, label: str
) -> None:
    assert control._activation_init_outcome(cycle, result) == label


@pytest.mark.parametrize(
    ("cycle", "result"), [("COLD", 78), ("WARM", 0), ("WARM", 77), ("WARM", 79), ("OTHER", 78)]
)
def test_calibration_never_relabels_a_different_init_outcome(cycle: str, result: int) -> None:
    with pytest.raises(control.ControlError, match="CALIBRATION_INIT_OUTCOME_REFUSED"):
        control._activation_init_outcome(cycle, result)


def test_calibration_waits_for_explicit_actions_before_stopping_native_owner() -> None:
    window = request()
    owner = release.prepare(
        SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=forbidden_clock)),
        calibration=window,
    )
    changed, setup_completed = Event(), Event()
    lifetime = release.CalibrationLifetime(owner, changed, setup_completed)
    owner.confirmed = True
    owner.charter_state = "READY"
    owner.exported = True
    assert lifetime.started_ns == window.started_ns
    assert lifetime.deadline_ns == window.deadline_ns
    assert not lifetime.completed()  # Warm export alone cannot skip explicit TLS/approval.
    assert changed.is_set()
    assert not owner.cancelled
    setup_completed.set()
    assert lifetime.completed()
    assert not owner.cancelled  # Only the original native loop owns request_stop/retirement.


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


@pytest.mark.parametrize("fault", ["clock", "join", "interrupt"])
def test_calibration_retains_borrowed_keys_and_lease_when_controller_join_fails(  # noqa: PLR0915 -- One actual Thread/key/Role borrower is always released and joined in this same finally.
    fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    release_controller, entered = Event(), Event()

    def borrow() -> None:
        entered.set()
        release_controller.wait()

    controller = Thread(target=borrow, name="calibration-borrower-control")
    join = controller.join
    window = request()
    observer = release.TimingObserver(
        window.source_head, window.run_reference, "public-load-reference", window.boot_id, 8
    )
    keys = kernel.KeyPayload(bytearray(b"public KAT transport DATA"))
    port = image.CalibrationKeyPort(keys, observer, controller=controller)
    keys.retain_until_retired(port)
    functional = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    clock_reads: list[None] = []
    injected = OSError("public controller fault")
    signals = control._RoleSignals()

    def clock() -> int:
        clock_reads.append(None)
        if fault == "clock":
            raise injected
        return window.deadline_ns

    def failed_join(_timeout: float | None = None) -> None:
        if fault == "interrupt":
            signals.interrupt(signal.SIGTERM, None)
        raise injected

    try:
        port.controller_start_attempted = True
        controller.start()
        assert entered.wait(functional)
        with monkeypatch.context() as scoped:
            if fault != "clock":
                scoped.setattr(controller, "join", failed_join)
            errors = control._activation_controller_retire(
                controller, window.deadline_ns, clock, attempted=True
            )
        assert len(clock_reads) == 1
        assert controller.is_alive()
        assert any(
            isinstance(error, control.ControlError)
            and str(error) == "CALIBRATION_CONTROLLER_NOT_RETIRED"
            for error in errors
        )
        if fault == "interrupt":
            assert signals.interrupted
            assert any(str(error) == "SBOX_ROLE_CONTROL_INTERRUPTED" for error in errors)
        else:
            assert any(error is injected for error in errors)
        with pytest.raises(image.ImageError, match="borrower retirement unconfirmed"):
            keys.close()

        def forbidden_role_io() -> None:
            pytest.fail("a borrowed Role must not enter the revocation transaction")

        monkeypatch.setattr(image, "_role_transaction", forbidden_role_io)
        lease = image._RoleLease(b"public Role DATA", (), port)
        with pytest.raises(image.ImageError, match="borrower retirement unconfirmed"):
            lease.close()
        # Opaque original transport still exists: the failed close did not wipe it.
        reader = keys.pipe(uid=os.getuid())
        retained = kernel.KeyPayload.take_fifo(reader)
        try:
            assert b"public KAT transport DATA" in retained.byte_patterns()
        finally:
            retained.close()
    finally:
        release_controller.set()
        try:
            join(functional)
            assert not controller.is_alive()
        finally:
            try:
                signals.close()
            finally:
                keys.close()
