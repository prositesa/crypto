"""RAM lifecycle/concurrency DATA; no authenticated consent or native UID proof."""

from __future__ import annotations

from threading import Event, Thread
from typing import TYPE_CHECKING

import pytest

from tests.unit.control.support import (
    ACCOUNT_SHA,
    BASELINE_SHA,
    KEY_SHA,
    RecordingAudit,
    RecordingFallback,
    clock,
    consent,
    package,
)
from trader.sys.control.authority import (
    AuthorityRefusedError,
    AuthorityState,
    LiveAuthorization,
    VenueIdentity,
    VoidReason,
)
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Mapping


def identity() -> VenueIdentity:
    return VenueIdentity(
        venue=VenueId.BINANCE,
        account_fingerprint=ACCOUNT_SHA,
        key_fingerprint=KEY_SHA,
        baseline_sha256=BASELINE_SHA,
    )


def active() -> tuple[AuthorityState, RecordingAudit, RecordingFallback, LiveAuthorization]:
    audit, fallback = RecordingAudit(), RecordingFallback()
    state = AuthorityState(audit=audit, fallback=fallback, clock=clock())
    built = package()
    record = state.go_live(consent=consent(built), package=built, actor="HUMAN")
    state.mint_venue(identity())
    return state, audit, fallback, record


def attempt(state: AuthorityState, kind: str, record: LiveAuthorization) -> object:
    if kind == "restore":
        return state.restore(record, recovery_passed=True, current_consent_id=record.consent_id)
    if kind == "mint":
        return state.mint_venue(identity())
    built = package()
    return state.go_live(consent=consent(built), package=built, actor="HUMAN")


def test_idempotent_end_has_no_port_calls_or_durable_void_and_new_instance_can_restore(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state, audit, fallback, record = active()
    before = list(audit.rows)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("end_lifetime must not call either durable port")

    with monkeypatch.context() as patch:
        for port, name in [
            (audit, "append"),
            (audit, "control_rows"),
            (fallback, "note"),
            (fallback, "control_rows"),
        ]:
            patch.setattr(port, name, forbidden)
        state.end_lifetime()
        state.end_lifetime()
    assert not state.live_authorized
    assert state.lva is None
    assert all(not state.venue_authorized(v) and state.vau(v) is None for v in VenueId)
    assert not state.stop_live_active
    assert not state.emergency_active
    assert audit.rows == before
    assert fallback.rows == []
    restarted = AuthorityState(audit=audit, fallback=fallback, clock=clock())
    assert restarted.restore(record, recovery_passed=True, current_consent_id=record.consent_id)
    assert restarted.live_authorized
    assert restarted.lva == record


@pytest.mark.parametrize("kind", ["go", "restore", "mint"])
def test_ended_instance_cannot_grant_and_preserves_history(kind: str) -> None:
    state, audit, fallback, record = active()
    state.end_lifetime()
    before = list(audit.rows)
    if kind == "restore":
        assert attempt(state, kind, record) is False
    else:
        with pytest.raises(AuthorityRefusedError, match="AUTHORITY_LIFETIME_ENDED"):
            attempt(state, kind, record)
    assert not state.live_authorized
    assert state.lva is None
    assert not state.venue_authorized(VenueId.BINANCE)
    assert state.vau(VenueId.BINANCE) is None
    assert audit.rows == before
    assert fallback.rows == []


@pytest.mark.parametrize("kind", ["go", "restore", "mint"])
def test_end_waits_for_whole_inflight_grant_and_never_returns_before_ram_cleared(kind: str) -> None:
    old, initial, fallback, record = active()
    old.end_lifetime()
    entered, release, ending, ended = Event(), Event(), Event(), Event()
    action = {
        "go": "control.go_live",
        "restore": "control.live_resume",
        "mint": "control.vau_mint",
    }[kind]

    class BarrierAudit(RecordingAudit):
        def append(self, action_: str, payload: Mapping[str, object], actor: str) -> None:
            if action_ == action:
                entered.set()
                assert release.wait(2), "bounded DATA audit barrier not released"
            super().append(action_, payload, actor)

    state = AuthorityState(
        audit=BarrierAudit(rows=list(initial.rows)), fallback=fallback, clock=clock()
    )
    errors: list[BaseException] = []

    def grant() -> None:
        try:
            attempt(state, kind, record)
        except BaseException as error:  # noqa: BLE001 -- Surface every worker failure in the owning test thread.
            errors.append(error)

    def end() -> None:
        ending.set()
        state.end_lifetime()
        ended.set()

    worker, closer = Thread(target=grant, daemon=True), Thread(target=end, daemon=True)
    worker.start()
    try:
        assert entered.wait(2)
        closer.start()
        assert ending.wait(2)
        assert not ended.wait(0.05), "end returned while the audited grant was still blocked"
    finally:
        release.set()
        worker.join(2)
        if closer.ident is not None:
            closer.join(2)
    assert not worker.is_alive()
    assert not closer.is_alive()
    assert ended.is_set()
    assert not errors
    assert not state.live_authorized
    assert state.lva is None
    assert not state.venue_authorized(VenueId.BINANCE)
    assert state.vau(VenueId.BINANCE) is None


@pytest.mark.parametrize("kind", ["go", "restore", "mint"])
def test_reentrant_audit_end_cannot_be_followed_by_ram_revival(kind: str) -> None:
    old, initial, fallback, record = active()
    old.end_lifetime()
    target: AuthorityState | None = None

    class EndingAudit(RecordingAudit):
        def append(self, action: str, payload: Mapping[str, object], actor: str) -> None:
            super().append(action, payload, actor)
            assert target is not None
            target.end_lifetime()

    target = AuthorityState(
        audit=EndingAudit(rows=list(initial.rows)), fallback=fallback, clock=clock()
    )
    if kind == "restore":
        assert attempt(target, kind, record) is False
    else:
        with pytest.raises(AuthorityRefusedError, match="AUTHORITY_LIFETIME_ENDED"):
            attempt(target, kind, record)
    assert not target.live_authorized
    assert target.lva is None
    assert not target.venue_authorized(VenueId.BINANCE)
    assert target.vau(VenueId.BINANCE) is None


def test_nonblocking_status_reads_original_flags_without_ports_or_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state, audit, fallback, _record = active()
    before = list(audit.rows)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("status metadata must not call a durable or clock port")

    with monkeypatch.context() as patch:
        for port, names in (
            (audit, ("append", "control_rows")),
            (fallback, ("note", "control_rows")),
            (state._clock, ("now_utc_ns", "monotonic_ns")),
        ):
            for name in names:
                patch.setattr(port, name, forbidden)
        assert state.status_nowait() == (True, False, False)
    assert audit.rows == before
    assert fallback.rows == []
    state.end_lifetime()
    assert state.status_nowait() == (False, False, False)


def test_nonblocking_status_refuses_busy_original_lock_without_ending_owner() -> None:
    state, audit, fallback, _record = active()
    before = list(audit.rows)
    entered, release = Event(), Event()
    errors: list[BaseException] = []

    def hold() -> None:
        try:
            with state._lifetime_lock:
                entered.set()
                assert release.wait(5), "bounded DATA lock barrier not released"
        except BaseException as error:  # noqa: BLE001 -- The owning thread must observe every worker failure.
            errors.append(error)

    worker = Thread(target=hold, daemon=True)
    worker.start()
    try:
        assert entered.wait(5)
        assert state.status_nowait() is None
        assert not release.is_set()
        assert worker.is_alive()
    finally:
        release.set()
        worker.join(5)
    assert not worker.is_alive()
    assert errors == []
    assert state.status_nowait() == (True, False, False)
    assert audit.rows == before
    assert fallback.rows == []


@pytest.mark.parametrize("reason", [VoidReason.STOP_LIVE, VoidReason.EMERGENCY_STOP])
def test_nonblocking_status_preserves_original_void_and_ended_flags(reason: VoidReason) -> None:
    state, audit, fallback, _record = active()
    state.void(reason, actor="unit.DATA")
    before = list(audit.rows)
    expected = (False, True, reason is VoidReason.EMERGENCY_STOP)
    assert state.status_nowait() == expected
    state.end_lifetime()
    assert state.status_nowait() == expected
    assert audit.rows == before
    assert fallback.rows == []
