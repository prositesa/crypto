"""P5 E16 AuthorityState: audit first for grants, effect first for voids, C12, AMENDMENT 3/5."""

import dataclasses
import inspect

import pytest

from tests.unit.control.support import (
    ACCOUNT_SHA,
    BASELINE_SHA,
    CEILING_SHA,
    EARLY_PHASES,
    KEY_SHA,
    OTHER_SHA,
    RecordingAudit,
    RecordingFallback,
    authority,
    consent,
    inputs,
    package,
    venue_figures,
)
from trader.sys.control.authority import (
    VENUE_VOID_REASONS,
    AuthorityError,
    AuthorityRefusedError,
    AuthorityState,
    ControlAction,
    LiveAuthorization,
    VenueIdentity,
    VoidReason,
)
from trader.sys.control.golive_package import PermissionRead, ReconFact, build_golive_package
from trader_domain.venues import VenueId


def _live(state: AuthorityState) -> bool:
    return state.live_authorized


def _authorized(
    audit: RecordingAudit | None = None, fallback: RecordingFallback | None = None
) -> tuple[AuthorityState, LiveAuthorization]:
    state = authority(audit, fallback)
    built = package()
    record = state.go_live(consent=consent(built), package=built, actor="HUMAN")
    return state, record


def test_a_new_state_is_never_authorized_and_takes_no_store() -> None:
    state = authority()
    assert (state.live_authorized, state.lva, state.stop_live_active) == (False, None, False)
    assert set(inspect.signature(AuthorityState.__init__).parameters) == {
        "self",
        "audit",
        "fallback",
        "clock",
    }


def test_go_live_writes_the_audit_row_first_then_grants() -> None:
    audit = RecordingAudit()
    state, record = _authorized(audit)
    assert state.live_authorized is True
    assert state.lva == record
    assert audit.actions() == [ControlAction.GO_LIVE.value]
    assert audit.rows[0][1]["lva_id"] == record.lva_id
    assert record.lva_id.startswith("lva_")
    assert audit.rows[0][2] == "HUMAN"


def test_an_unwritable_audit_grants_nothing() -> None:
    audit = RecordingAudit(down=True)
    state = authority(audit)
    built = package()
    with pytest.raises(AuthorityRefusedError) as refused:
        state.go_live(consent=consent(built), package=built, actor="HUMAN")
    assert refused.value.reason == "AUDIT_FAILED"
    assert state.live_authorized is False


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (lambda: build_golive_package(inputs(phases=EARLY_PHASES)), "LIVE_LOCKED"),
        (lambda: package(recon=ReconFact.NOT_MATCH), "RECON_NOT_MATCH"),
        (lambda: package(profile="REHEARSAL"), "POLICY_NOT_PRODUCTION"),
        (
            lambda: package(venues=(venue_figures(permission=PermissionRead.ON),)),
            "WITHDRAWAL_PERMISSION_NOT_OFF",
        ),
    ],
)
def test_go_live_refusals_leave_the_state_unchanged(make: object, reason: str) -> None:
    audit = RecordingAudit()
    state = authority(audit)
    built = make()  # type: ignore[operator]
    press = consent(package())
    with pytest.raises(AuthorityRefusedError) as refused:
        state.go_live(consent=press, package=built, actor="HUMAN")
    assert refused.value.reason == reason
    assert (state.live_authorized, audit.rows) == (False, [])


def test_a_press_needs_the_fresh_package_hash_and_the_bound_ceilings() -> None:
    state = authority()
    built = package()
    stale = consent(package(ceiling_sha=OTHER_SHA))
    with pytest.raises(AuthorityRefusedError, match="PACKAGE_NOT_FRESH"):
        state.go_live(consent=stale, package=built, actor="HUMAN")
    with pytest.raises(AuthorityRefusedError, match="CEILING_SET_MISMATCH"):
        state.go_live(consent=consent(built, ceiling_sha=OTHER_SHA), package=built, actor="HUMAN")
    assert state.live_authorized is False


@pytest.mark.parametrize(
    "reason", sorted(set(VoidReason) - VENUE_VOID_REASONS, key=str)
)
def test_every_global_reason_voids_the_lva(reason: VoidReason) -> None:
    audit = RecordingAudit()
    state, record = _authorized(audit)
    receipt = state.void(reason, actor="SYSTEM")
    assert state.live_authorized is False
    assert receipt.lva_id == record.lva_id
    assert receipt.outcome.audited is True
    assert audit.actions()[-1] == ControlAction.LVA_VOID.value
    assert state.restore(record, recovery_passed=True) is False  # a voided lva_ stays void


@pytest.mark.parametrize("reason", sorted(VENUE_VOID_REASONS, key=str))
def test_c12_an_account_or_key_change_voids_only_that_venue(reason: VoidReason) -> None:
    state, _record = _authorized()
    identity = VenueIdentity(
        venue=VenueId.BYBIT,
        account_fingerprint=ACCOUNT_SHA,
        key_fingerprint=KEY_SHA,
        baseline_sha256=BASELINE_SHA,
    )
    vau = state.mint_venue(identity)
    assert vau.vau_id.startswith("vau_")
    assert state.venue_authorized(VenueId.BYBIT)
    receipt = state.void(reason, actor="SYSTEM", venue=VenueId.BYBIT)
    assert receipt.vau_id == vau.vau_id
    assert not state.venue_authorized(VenueId.BYBIT)
    assert state.live_authorized is True
    with pytest.raises(AuthorityError, match="venue"):
        state.void(reason, actor="SYSTEM")


def test_stop_live_works_with_core_db_unwritable_through_the_fallback() -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    state, record = _authorized(audit, fallback)
    audit.down = True
    receipt = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert state.live_authorized is False
    assert state.stop_live_active is True
    assert (receipt.outcome.audited, receipt.outcome.fallback_noted) == (False, True)
    assert fallback.rows[0][1] == {"reason": "STOP_LIVE", "lva_id": record.lva_id}


def test_stop_live_stands_even_when_both_sinks_fail() -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    state, _record = _authorized(audit, fallback)
    audit.down = fallback.down = True
    receipt = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert state.live_authorized is False
    assert (receipt.outcome.audited, receipt.outcome.fallback_noted) == (False, False)


def test_a_failed_audit_of_any_reducing_step_voids_the_lva() -> None:
    audit = RecordingAudit()
    state, _record = _authorized(audit)
    audit.down = True
    outcome = state.record_reducing(ControlAction.EMERGENCY_CANCEL_ENTRIES, {"x": 1}, "HUMAN")
    assert outcome.audited is False
    assert state.live_authorized is False


def test_amendment3_restore_only_after_the_start_recovery_passed() -> None:
    _first, record = _authorized()
    audit = RecordingAudit()
    restarted = authority(audit)
    assert restarted.live_authorized is False
    assert restarted.restore(record, recovery_passed=False) is False
    assert _live(restarted) is False
    assert restarted.restore(record, recovery_passed=True) is True
    assert _live(restarted) is True
    assert audit.actions() == [ControlAction.LIVE_RESUME.value]


def test_restore_is_refused_after_stop_live_or_an_audit_failure() -> None:
    _first, record = _authorized()
    stopped = authority()
    stopped.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert stopped.restore(record, recovery_passed=True) is False
    failing = authority(RecordingAudit(down=True))
    with pytest.raises(AuthorityRefusedError, match="AUDIT_FAILED"):
        failing.restore(record, recovery_passed=True)
    assert failing.live_authorized is False


@pytest.mark.parametrize(
    "change",
    [
        {"consent_id": "con_OTHER"},
        {"package_sha256": OTHER_SHA},
        {"minted_utc_ns": 1},
        {"record_sha256": OTHER_SHA},
        {"lva_id": "lva_00000000000000000000000000"},
    ],
)
def test_a_forged_or_edited_lva_record_fails_its_hash(change: dict[str, object]) -> None:
    _state, record = _authorized()
    with pytest.raises(AuthorityError):
        dataclasses.replace(record, **change)  # type: ignore[arg-type]


def test_an_unattested_ceiling_change_voids_and_an_attested_one_does_not() -> None:
    state, _record = _authorized()
    assert state.check_ceilings(
        ceiling_view_sha256=CEILING_SHA,
        guard_ceiling_set_sha256=CEILING_SHA,
        consent_ceiling_set_sha256=CEILING_SHA,
    )
    assert state.live_authorized is True
    assert not state.check_ceilings(
        ceiling_view_sha256=OTHER_SHA,
        guard_ceiling_set_sha256=CEILING_SHA,
        consent_ceiling_set_sha256=CEILING_SHA,
    )
    assert state.live_authorized is False


def test_go_live_clears_stop_live_and_emergency() -> None:
    state = authority()
    state.void(VoidReason.EMERGENCY_STOP, actor="HUMAN")
    assert (state.stop_live_active, state.emergency_active) == (True, True)
    built = package()
    state.go_live(consent=consent(built), package=built, actor="HUMAN")
    assert (state.stop_live_active, state.emergency_active, state.live_authorized) == (
        False,
        False,
        True,
    )


def test_malformed_authority_input_is_refused() -> None:
    state = authority()
    with pytest.raises(AuthorityError):
        state.void("STOP_LIVE", actor="HUMAN")  # type: ignore[arg-type]
    with pytest.raises(AuthorityError):
        state.void(VoidReason.STOP_LIVE, actor="bad actor")
    with pytest.raises(AuthorityError):
        VenueIdentity(
            venue="BYBIT",  # type: ignore[arg-type]
            account_fingerprint=ACCOUNT_SHA,
            key_fingerprint=KEY_SHA,
            baseline_sha256=BASELINE_SHA,
        )
    with pytest.raises(AuthorityError):
        AuthorityState(audit=None, fallback=RecordingFallback(), clock=None)  # type: ignore[arg-type]
