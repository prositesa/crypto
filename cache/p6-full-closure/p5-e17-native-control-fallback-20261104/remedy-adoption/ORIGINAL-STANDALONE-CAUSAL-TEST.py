"""Causal DATA fault: first TEMP allocation fails; no native UID/auth claim."""

from __future__ import annotations

import errno
import os
from typing import TYPE_CHECKING

from tests.unit.control.support import RecordingAudit, consent, package
from tests.unit.service.test_control_fallback import storage as storage  # noqa: PLC0414 -- Register the exact real-storage fixture.
from trader.sys.control.authority import AuthorityState, VoidReason
from trader.sys.service.control_fallback import ControlFallback
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from os import PathLike

    import pytest

    from trader.execution.ejournal import EmergencyJournal


def test_first_temp_allocation_failure_cannot_revive_actual_voided_authority(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, fallback, audit = storage
    state = AuthorityState(audit=audit, fallback=fallback, clock=owner.clock)
    built = package()
    record = state.go_live(consent=consent(built), package=built, actor="HUMAN")
    original, attempts = os.open, 0

    def fail_first_temp(
        path: str | bytes | PathLike[str] | PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal attempts
        if path == ".control-notes.pending" and flags & os.O_EXCL and not attempts:
            attempts += 1
            raise OSError(errno.ENOSPC, "DATA first TEMP allocation failure")
        return original(path, flags, mode, dir_fd=dir_fd)

    audit.down = True
    monkeypatch.setattr(os, "open", fail_first_temp)
    receipt = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert not state.live_authorized
    assert not receipt.outcome.fallback_noted
    assert attempts == 1
    fallback.close()
    audit.down = False
    try:
        restarted_fallback = ControlFallback(owner, timeout_ms=500)
    except SinkFailureError:
        return  # Genuine startup history refusal cannot construct a restoring owner.
    try:
        restarted = AuthorityState(audit=audit, fallback=restarted_fallback, clock=owner.clock)
        assert not restarted.restore(
            record, recovery_passed=True, current_consent_id=record.consent_id
        )
        assert not restarted.live_authorized
    finally:
        restarted_fallback.close()
