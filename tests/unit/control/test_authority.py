"""P5 E16 AuthorityState: audit first for grants, effect first for voids, C12, AMENDMENT 3/5."""

import dataclasses
import inspect
from collections.abc import Mapping
from typing import cast

import pytest

from tests.unit.control.support import (
    ACCOUNT_SHA,
    BASELINE_SHA,
    CEILING_SHA,
    EARLY_PHASES,
    KEY_SHA,
    OTHER_SHA,
    START_NS,
    RecordingAudit,
    RecordingFallback,
    authority,
    clock,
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
from trader_domain.clock import ManualClock
from trader_domain.venues import VenueId

CONSENT = "con_01TEST"


def _future_history_state(
    source: str, *, now: object = START_NS + 100, action: str = "control.emergency_mode"
) -> tuple[AuthorityState, RecordingAudit, RecordingFallback, LiveAuthorization]:
    """Restart chronology DATA; neither a native clock nor a HUMAN approval producer."""
    audit, fallback = RecordingAudit(), RecordingFallback()
    first = authority(audit, fallback, at=ManualClock(START_NS + 300))
    built = package()
    record = first.go_live(
        consent=consent(built, pressed_ns=START_NS + 300), package=built, actor="HUMAN"
    )
    first.end_lifetime()
    sink = audit if source == "audit" else fallback
    sink.rows.append(
        (
            action,
            {"lva_id": None, "consent_id": "con_UNRELATED", "at_utc_ns": START_NS + 200},
            "ROOT",
        )
    )
    restarted = authority(audit, fallback, at=ManualClock(cast("int", now)))
    return restarted, audit, fallback, record


@pytest.mark.parametrize("operation", ["restore", "go-live"])
@pytest.mark.parametrize("source", ["audit", "fallback"])
@pytest.mark.parametrize("action", ["control.emergency_mode", "control.vau_mint"])
def test_future_history_refuses_permission_before_identity_or_since_filtering(
    operation: str, source: str, action: str
) -> None:
    state, audit, fallback, record = _future_history_state(source, action=action)
    before = (list(audit.rows), list(fallback.rows))
    if operation == "restore":
        assert not state.restore(record, recovery_passed=True, current_consent_id=CONSENT)
    else:
        built = package()
        with pytest.raises(AuthorityRefusedError, match=r"^CONSENT_VOIDED$"):
            state.go_live(
                consent=consent(built, pressed_ns=START_NS + 300), package=built, actor="HUMAN"
            )
    assert (state.live_authorized, state.lva) == (False, None)
    assert (audit.rows, fallback.rows) == before


@pytest.mark.parametrize("operation", ["restore", "go-live"])
@pytest.mark.parametrize("invalid_now", [None, True, -1])
def test_invalid_owned_history_clock_cannot_grant(operation: str, invalid_now: object) -> None:
    state, audit, fallback, record = _future_history_state("fallback", now=invalid_now)
    before = (list(audit.rows), list(fallback.rows))
    if operation == "restore":
        assert not state.restore(record, recovery_passed=True, current_consent_id=CONSENT)
    else:
        built = package()
        with pytest.raises(AuthorityRefusedError, match=r"^CONSENT_VOIDED$"):
            state.go_live(
                consent=consent(built, pressed_ns=START_NS + 300), package=built, actor="HUMAN"
            )
    assert (state.live_authorized, state.lva) == (False, None)
    assert (audit.rows, fallback.rows) == before


@pytest.mark.parametrize("operation", ["restore", "go-live"])
def test_unreadable_owned_history_clock_cannot_grant(operation: str) -> None:
    _unused, audit, fallback, record = _future_history_state("fallback")

    class UnreadableClock(ManualClock):
        def now_utc_ns(self) -> int:
            raise OSError("DATA clock observation refused")

    state = authority(audit, fallback, at=UnreadableClock(START_NS + 100))
    before = (list(audit.rows), list(fallback.rows))
    if operation == "restore":
        assert not state.restore(record, recovery_passed=True, current_consent_id=CONSENT)
    else:
        built = package()
        with pytest.raises(AuthorityRefusedError, match=r"^CONSENT_VOIDED$"):
            state.go_live(
                consent=consent(built, pressed_ns=START_NS + 300), package=built, actor="HUMAN"
            )
    assert (state.live_authorized, state.lva) == (False, None)
    assert (audit.rows, fallback.rows) == before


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


@pytest.mark.parametrize("reason", sorted(set(VoidReason) - VENUE_VOID_REASONS, key=str))
def test_every_global_reason_voids_the_lva(reason: VoidReason) -> None:
    audit = RecordingAudit()
    state, record = _authorized(audit)
    receipt = state.void(reason, actor="SYSTEM")
    assert state.live_authorized is False
    assert receipt.lva_id == record.lva_id
    assert receipt.outcome.audited is True
    assert audit.actions()[-1] == ControlAction.LVA_VOID.value
    assert audit.rows[-1][1]["consent_id"] == CONSENT
    assert audit.rows[-1][1]["at_utc_ns"] == START_NS
    # a voided lva_ stays void
    assert state.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False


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
    assert fallback.rows[0][1] == {
        "reason": "STOP_LIVE",
        "lva_id": record.lva_id,
        "consent_id": CONSENT,
        "at_utc_ns": START_NS,
    }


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
    audit, fallback = RecordingAudit(), RecordingFallback()
    _first, record = _authorized(audit, fallback)
    restarted = authority(audit, fallback)
    assert restarted.live_authorized is False
    assert restarted.restore(record, recovery_passed=False, current_consent_id=CONSENT) is False
    assert _live(restarted) is False
    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is True
    assert _live(restarted) is True
    assert audit.actions() == [ControlAction.GO_LIVE.value, ControlAction.LIVE_RESUME.value]
    assert audit.actions()[1:] == [ControlAction.LIVE_RESUME.value]


def test_restore_is_refused_after_stop_live_or_an_audit_failure() -> None:
    _first, record = _authorized()
    stopped = authority()
    stopped.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert stopped.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False
    audit, fallback = RecordingAudit(), RecordingFallback()
    _first, record = _authorized(audit, fallback)
    audit.down = True
    failing = authority(audit, fallback)
    with pytest.raises(AuthorityRefusedError, match="AUDIT_FAILED"):
        failing.restore(record, recovery_passed=True, current_consent_id=CONSENT)
    assert failing.live_authorized is False


@pytest.mark.parametrize("reason", sorted(set(VoidReason) - VENUE_VOID_REASONS, key=str))
def test_a_void_survives_a_restart_and_the_old_lva_is_never_restored(reason: VoidReason) -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    first, record = _authorized(audit, fallback)
    first.void(reason, actor="HUMAN")
    later = clock()
    later.advance_ns(60 * 10**9)
    restarted = authority(audit, fallback, at=later)  # a new process over the same durable sinks
    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False
    assert restarted.live_authorized is False
    assert ControlAction.LIVE_RESUME.value not in audit.actions()


def test_stop_live_with_core_db_unwritable_still_blocks_the_restore_after_a_restart() -> None:
    """The worst case: the void row reaches only the EmergencyJournal fallback (sbox halt down)."""
    audit, fallback = RecordingAudit(), RecordingFallback()
    first, record = _authorized(audit, fallback)
    audit.down = True
    first.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert ControlAction.LVA_VOID.value not in audit.actions()
    audit.down = False  # core.db is writable again after the restart
    restarted = authority(audit, fallback)
    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False
    assert restarted.live_authorized is False


@pytest.mark.parametrize(
    "action",
    [
        ControlAction.STOP_LIVE,
        ControlAction.EMERGENCY_STOP,
        ControlAction.EMERGENCY_MODE,
        ControlAction.LVA_VOID,
    ],
)
def test_a_stop_pressed_while_no_lva_was_held_blocks_a_later_restore(action: ControlAction) -> None:
    """A press after a restart but before the restore names no lva_; its time still voids."""
    fallback = RecordingFallback()
    _first, record = _authorized()
    fallback.rows.append((action.value, {"lva_id": None, "at_utc_ns": START_NS + 5}, "ROOT"))
    restarted = authority(RecordingAudit(), fallback)
    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False


def test_an_older_void_does_not_block_a_newer_lva() -> None:
    audit = RecordingAudit(
        rows=[(ControlAction.LVA_VOID.value, {"lva_id": None, "at_utc_ns": START_NS - 1}, "HUMAN")]
    )
    fallback = RecordingFallback()
    _first, record = _authorized(audit, fallback)
    restarted = authority(audit, fallback)
    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is True


@pytest.mark.parametrize("current", [None, "con_OTHER", ""])
def test_restore_needs_the_safe_box_current_consent(current: str | None) -> None:
    _first, record = _authorized()
    restarted = authority()
    assert restarted.restore(record, recovery_passed=True, current_consent_id=current) is False
    assert restarted.live_authorized is False


class RawFallback(RecordingFallback):
    """A fallback whose history read returns exactly the given rows (malformed ones too)."""

    raw: tuple[object, ...] = ()

    def control_rows(self) -> tuple[tuple[str, Mapping[str, object]], ...]:
        return self.raw  # type: ignore[return-value]


@pytest.mark.parametrize(
    "row",
    [
        ("control.stop_live", {"lva_id": None}),  # an undated void
        ("control.emergency_cancel_entries", {"phase": "requested"}),  # an undated fallback note
        ("control.stop_live",),
        ("control.stop_live", {"at_utc_ns": 1}, "extra"),
        (None, {}),
        ("control.stop_live", ["not", "a", "mapping"]),
        "control.stop_live",
    ],
)
def test_a_malformed_history_row_refuses_the_restore(row: object) -> None:
    fallback = RawFallback()
    fallback.raw = (row,)
    _first, record = _authorized()
    restarted = authority(RecordingAudit(), fallback)
    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False


@pytest.mark.parametrize("sink", ["audit", "fallback"])
def test_an_unreadable_history_refuses_the_restore(sink: str) -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    _first, record = _authorized()
    if sink == "audit":
        audit.unreadable = True
    else:
        fallback.unreadable = True
    restarted = authority(audit, fallback)
    before = (list(audit.rows), list(fallback.rows))
    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False
    assert restarted.live_authorized is False
    built = package()
    refusal = "CONTROL_PREFIX_UNAVAILABLE" if sink == "fallback" else "CONSENT_VOIDED"
    with pytest.raises(AuthorityRefusedError, match="^" + refusal + "$"):
        restarted.go_live(consent=consent(built), package=built, actor="HUMAN")
    assert (restarted.live_authorized, restarted.lva) == (False, None)
    assert (audit.rows, fallback.rows) == before


def test_a_later_fallback_note_means_the_audit_failed_and_blocks_the_restore() -> None:
    fallback = RecordingFallback(
        rows=[
            (
                ControlAction.EMERGENCY_CANCEL_ENTRIES.value,
                {"phase": "requested", "at_utc_ns": START_NS},
                "HUMAN",
            )
        ]
    )
    _first, record = _authorized()
    restarted = authority(RecordingAudit(), fallback)
    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False


def test_a_voided_consent_is_never_replayed_even_with_an_advancing_clock() -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    moving = clock()
    state = authority(audit, fallback, at=moving)
    built = package()
    press = consent(built)
    first = state.go_live(consent=press, package=built, actor="HUMAN")
    moving.advance_ns(1)
    state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    moving.advance_ns(1)
    with pytest.raises(AuthorityRefusedError, match="CONSENT_VOIDED"):
        state.go_live(consent=press, package=built, actor="HUMAN")
    assert state.live_authorized is False
    # durable as well: a new process over the same sinks refuses the same old consent
    moving.advance_ns(1)
    restarted = authority(audit, fallback, at=moving)
    with pytest.raises(AuthorityRefusedError, match="CONSENT_VOIDED"):
        restarted.go_live(consent=press, package=built, actor="HUMAN")
    assert restarted.restore(first, recovery_passed=True, current_consent_id=CONSENT) is False
    # only his NEW press clears the void
    moving.advance_ns(1)
    fresh = consent(built, consent_id="con_02NEWPRESS", pressed_ns=moving.now_utc_ns())
    record = restarted.go_live(consent=fresh, package=built, actor="HUMAN")
    assert restarted.live_authorized is True
    assert record.consent_id == "con_02NEWPRESS"


def test_a_consent_pressed_before_a_stop_held_by_nobody_is_refused() -> None:
    """STOP LIVE pressed between his press and core's mint (no lva_ held) cancels that press."""
    moving = clock()
    state = authority(at=moving)
    moving.advance_ns(1)
    state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    built = package()
    with pytest.raises(AuthorityRefusedError, match="CONSENT_VOIDED"):
        state.go_live(consent=consent(built), package=built, actor="HUMAN")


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


@pytest.mark.parametrize(
    ("view", "guard", "consent_hash"),
    [
        (CEILING_SHA, None, CEILING_SHA),  # a GuardFacts outage
        (None, CEILING_SHA, CEILING_SHA),  # no CeilingView read
        (CEILING_SHA, CEILING_SHA, None),  # sbox consent unreadable
        (OTHER_SHA, OTHER_SHA, CEILING_SHA),  # his Save: the guard already shows it, consent lags
        (CEILING_SHA, OTHER_SHA, CEILING_SHA),  # the guard lags behind his Save
    ],
)
def test_a_transient_or_lagging_ceiling_read_fails_condition_3_without_voiding(
    view: str | None, guard: str | None, consent_hash: str | None
) -> None:
    audit = RecordingAudit()
    state, _record = _authorized(audit)
    assert not state.check_ceilings(
        ceiling_view_sha256=view,
        guard_ceiling_set_sha256=guard,
        consent_ceiling_set_sha256=consent_hash,
    )
    assert state.live_authorized is True
    assert ControlAction.LVA_VOID.value not in audit.actions()


def test_an_unattested_view_voids_even_when_the_guard_hash_is_missing() -> None:
    state, _record = _authorized()
    assert not state.check_ceilings(
        ceiling_view_sha256=OTHER_SHA,
        guard_ceiling_set_sha256=None,
        consent_ceiling_set_sha256=CEILING_SHA,
    )
    assert state.live_authorized is False


def test_go_live_clears_stop_live_and_emergency() -> None:
    moving = clock()
    state = authority(at=moving)
    state.void(VoidReason.EMERGENCY_STOP, actor="HUMAN")
    assert (state.stop_live_active, state.emergency_active) == (True, True)
    moving.advance_ns(1)
    built = package()
    press = consent(built, consent_id="con_02AFTERSTOP", pressed_ns=moving.now_utc_ns())
    state.go_live(consent=press, package=built, actor="HUMAN")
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


@pytest.mark.parametrize(
    "damage", ["missing", "extra", "bool-seq", "foreign", "conflicting-duplicate"]
)
def test_restore_requires_exact_actual_committed_grant_prefix(damage: str) -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    first, record = _authorized(audit, fallback)
    first.end_lifetime()
    payload = audit.rows[0][1]
    prefix = cast("dict[str, object]", payload["fallback_prefix"])
    if damage == "missing":
        del payload["fallback_prefix"]
    elif damage == "extra":
        prefix["ready"] = True
    elif damage == "bool-seq":
        prefix["seq"] = True
    elif damage == "foreign":
        prefix["inode"] = -1
    else:
        audit.rows.append(
            (
                audit.rows[0][0],
                {**payload, "fallback_prefix": {**prefix, "head": "f" * 64}},
                "HUMAN",
            )
        )
    before = list(audit.rows)
    restarted = authority(audit, fallback)
    assert not restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT)
    assert (restarted.live_authorized, restarted.lva) == (False, None)
    assert audit.rows == before


@pytest.mark.parametrize("suffix", ["control.stop_live", "control.emergency_mode"])
def test_recovered_clock_cannot_hide_physical_fallback_suffix(suffix: str) -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    first, record = _authorized(audit, fallback)
    first.end_lifetime()
    fallback.note(suffix, {"at_utc_ns": START_NS - 1, "lva_id": None}, "ROOT")
    restarted = authority(audit, fallback, at=ManualClock(START_NS + 400))
    before = list(audit.rows)
    assert not restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT)
    assert (restarted.live_authorized, restarted.lva) == (False, None)
    assert audit.rows == before


def test_unknown_actual_grant_commit_never_publishes_ram_permission() -> None:
    class CommitThenFail(RecordingAudit):
        def append(self, action: str, payload: Mapping[str, object], actor: str) -> None:
            super().append(action, payload, actor)
            raise RuntimeError("declared DATA unknown commit return")

    audit = CommitThenFail()
    state = authority(audit)
    built = package()
    with pytest.raises(AuthorityRefusedError, match="AUDIT_FAILED"):
        state.go_live(consent=consent(built), package=built, actor="HUMAN")
    assert len(audit.rows) == 1
    assert (state.live_authorized, state.lva) == (False, None)


def test_retirement_during_actual_grant_readback_cannot_publish_permission() -> None:
    class RetireAfterAppend(RecordingAudit):
        state: AuthorityState | None = None

        def append(self, action: str, payload: Mapping[str, object], actor: str) -> None:
            super().append(action, payload, actor)
            assert self.state is not None
            self.state.end_lifetime()

    audit = RetireAfterAppend()
    state = authority(audit)
    audit.state = state
    built = package()
    with pytest.raises(AuthorityRefusedError):
        state.go_live(consent=consent(built), package=built, actor="HUMAN")
    assert len(audit.rows) == 1
    assert (state.live_authorized, state.lva) == (False, None)


@pytest.mark.parametrize("source", ["audit", "fallback"])
@pytest.mark.parametrize(
    "action",
    ["control.user_stop_trip", "control.emergency_close_all", "control.emergency_cancel_entries"],
)
def test_physical_global_reducing_suffix_refuses_old_grant_regardless_of_utc(
    source: str, action: str
) -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    first, record = _authorized(audit, fallback)
    first.end_lifetime()
    payload: dict[str, object] = {"at_utc_ns": START_NS - 1, "lva_id": None}
    if source == "audit":
        audit.append(action, payload, "ROOT")
    else:
        fallback.note(action, payload, "ROOT")
    restarted = authority(audit, fallback, at=ManualClock(START_NS + 400))
    before = list(audit.rows)
    assert not restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT)
    assert (restarted.live_authorized, restarted.lva) == (False, None)
    assert audit.rows == before


def test_actual_venue_only_audit_does_not_void_global_prefix_grant() -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    first, record = _authorized(audit, fallback)
    receipt = first.void(VoidReason.KEY_CHANGED, actor="HUMAN", venue=VenueId.BINANCE)
    assert receipt.outcome.audited
    assert first.live_authorized
    assert audit.actions()[-1] == "control.vau_void"
    first.end_lifetime()
    restarted = authority(audit, fallback)
    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT)
    assert (restarted.live_authorized, restarted.lva) == (True, record)


def test_ambiguous_venue_fallback_suffix_keeps_original_global_hold() -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    first, record = _authorized(audit, fallback)
    audit.down = True
    receipt = first.void(VoidReason.KEY_CHANGED, actor="HUMAN", venue=VenueId.BINANCE)
    assert not receipt.outcome.audited
    assert receipt.outcome.fallback_noted
    assert not first.live_authorized
    first.end_lifetime()
    audit.down = False
    restarted = authority(audit, fallback)
    before = list(audit.rows)
    assert not restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT)
    assert (restarted.live_authorized, restarted.lva) == (False, None)
    assert audit.rows == before


def test_original_reduction_only_port_stays_legal_but_cannot_grant() -> None:
    class ReductionOnlyFallback:
        def note(self, action: str, payload: Mapping[str, object], actor: str) -> None:
            raise RuntimeError(f"unexpected DATA fallback write: {action} {payload} {actor}")

        def control_rows(self) -> tuple[tuple[str, Mapping[str, object]], ...]:
            return ()

    audit = RecordingAudit()
    state = AuthorityState(audit=audit, fallback=ReductionOnlyFallback(), clock=clock())
    outcome = state.record_reducing(ControlAction.STOP_LIVE, {}, "HUMAN")
    assert outcome.audited
    assert not outcome.fallback_noted
    built = package()
    before = list(audit.rows)
    with pytest.raises(AuthorityRefusedError, match="CONTROL_PREFIX_UNAVAILABLE"):
        state.go_live(consent=consent(built), package=built, actor="HUMAN")
    assert audit.rows == before
    assert (state.live_authorized, state.lva) == (False, None)


@pytest.mark.parametrize(
    "action",
    [
        ControlAction.USER_STOP_TRIP,
        ControlAction.EMERGENCY_CLOSE_ALL,
        ControlAction.EMERGENCY_CANCEL_ENTRIES,
    ],
)
def test_global_reducing_effect_during_pending_grant_invalidates_publication(
    action: ControlAction,
) -> None:
    """Reentrant port schedule DATA complements the actual native STOP boundary case."""

    class ReducingAudit(RecordingAudit):
        state: AuthorityState | None = None

        def append(self, verb: str, payload: Mapping[str, object], actor: str) -> None:
            if verb == ControlAction.GO_LIVE:
                assert self.state is not None
                result = self.state.record_reducing(action, {}, "ROOT")
                assert result.audited
            super().append(verb, payload, actor)

    audit = ReducingAudit()
    state = authority(audit)
    audit.state = state
    built = package()
    with pytest.raises(AuthorityRefusedError, match="CONTROL_REDUCED_DURING_GRANT"):
        state.go_live(consent=consent(built), package=built, actor="HUMAN")
    assert audit.actions() == [action.value, ControlAction.GO_LIVE.value]
    assert (state.live_authorized, state.lva) == (False, None)


def test_successful_venue_only_reduction_during_pending_grant_is_not_a_global_gate() -> None:
    class VenueAudit(RecordingAudit):
        state: AuthorityState | None = None

        def append(self, verb: str, payload: Mapping[str, object], actor: str) -> None:
            if verb == ControlAction.GO_LIVE:
                assert self.state is not None
                result = self.state.void(
                    VoidReason.KEY_CHANGED, actor="HUMAN", venue=VenueId.BINANCE
                )
                assert result.outcome.audited
            super().append(verb, payload, actor)

    audit = VenueAudit()
    state = authority(audit)
    audit.state = state
    built = package()
    record = state.go_live(consent=consent(built), package=built, actor="HUMAN")
    assert audit.actions() == [ControlAction.VAU_VOID.value, ControlAction.GO_LIVE.value]
    assert (state.live_authorized, state.lva) == (True, record)
