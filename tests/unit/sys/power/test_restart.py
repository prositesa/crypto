"""FN24 restart classification goldens and the C1/C2 clock-jump refusals."""

import dataclasses

import pytest

from trader.sys.power import outage, restart
from trader.sys.power.outage import (
    OUTAGE_PRECISION_NS,
    OUTAGE_PRECISION_S,
    ClockJumpError,
    checked_bounds,
    outage_bounds,
)
from trader.sys.power.restart import RESTART_UNKNOWN, RestartEvidence, classify_restart
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.health_wire import CoreHealth
from trader_domain.outage_model import BootClass, OutageWindow

BOOT_A = "11111111-2222-3333-4444-555555555555"
BOOT_B = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
HEARTBEAT_S = 5
ALIVE_UTC_NS = 100_000 * NS_PER_S
ALIVE_MONO_NS = 40 * NS_PER_S
THREE_HOURS_NS = 3 * 3600 * NS_PER_S


def _classify(
    *,
    previous_boot_id: str | None = BOOT_A,
    previous_ts_utc_ns: int | None = ALIVE_UTC_NS,
    previous_ts_mono_ns: int | None = ALIVE_MONO_NS,
    current_boot_id: str = BOOT_A,
    now_utc_ns: int = ALIVE_UTC_NS + 30 * NS_PER_S,
    now_mono_ns: int = ALIVE_MONO_NS + 30 * NS_PER_S,
    precision_s: int = HEARTBEAT_S,
) -> RestartEvidence:
    return classify_restart(
        previous_boot_id=previous_boot_id,
        previous_ts_utc_ns=previous_ts_utc_ns,
        previous_ts_mono_ns=previous_ts_mono_ns,
        current_boot_id=current_boot_id,
        now_utc_ns=now_utc_ns,
        now_mono_ns=now_mono_ns,
        precision_s=precision_s,
    )


def _no_previous(
    *,
    current_boot_id: str = BOOT_A,
    now_utc_ns: int = ALIVE_UTC_NS,
    now_mono_ns: int = ALIVE_MONO_NS,
    precision_s: int = HEARTBEAT_S,
) -> RestartEvidence:
    return _classify(
        previous_boot_id=None,
        previous_ts_utc_ns=None,
        previous_ts_mono_ns=None,
        current_boot_id=current_boot_id,
        now_utc_ns=now_utc_ns,
        now_mono_ns=now_mono_ns,
        precision_s=precision_s,
    )


def test_same_boot_is_a_process_restart_with_the_heartbeat_window() -> None:
    evidence = _classify()
    assert evidence == RestartEvidence(
        boot_class=BootClass.PROCESS_RESTART,
        window=OutageWindow(start_ms=100_000_000, end_ms=100_030_000, precision_s=HEARTBEAT_S),
    )
    assert evidence.known
    assert evidence.window is not None
    assert evidence.window.duration_ms == 30_000
    assert evidence.window.precision_s == HEARTBEAT_S


def test_different_boot_is_a_host_reboot_without_a_monotonic_comparison() -> None:
    # The new boot's monotonic clock restarted near zero: far "behind" the stamp, and no jump.
    evidence = _classify(current_boot_id=BOOT_B, now_mono_ns=2 * NS_PER_S)
    assert evidence == RestartEvidence(
        boot_class=BootClass.HOST_REBOOT,
        window=OutageWindow(start_ms=100_000_000, end_ms=100_030_000, precision_s=HEARTBEAT_S),
    )
    # Ahead of the stamp and disagreeing with UTC by hours: still not compared across boots.
    ahead = _classify(current_boot_id=BOOT_B, now_mono_ns=ALIVE_MONO_NS + THREE_HOURS_NS)
    assert ahead == evidence


def test_same_boot_monotonic_clock_behind_the_stamp_is_refused() -> None:
    with pytest.raises(ClockJumpError, match="monotonic clock moved backwards"):
        _classify(now_mono_ns=2 * NS_PER_S)


def test_no_previous_record_is_explicit_unknown_never_an_invented_outage() -> None:
    evidence = _no_previous()
    assert evidence is RESTART_UNKNOWN
    assert evidence.boot_class is None
    assert evidence.window is None
    assert not evidence.known


@pytest.mark.parametrize(
    ("boot_id", "ts_utc_ns", "ts_mono_ns"),
    [
        (None, ALIVE_UTC_NS, ALIVE_MONO_NS),
        (BOOT_A, None, ALIVE_MONO_NS),
        (BOOT_A, ALIVE_UTC_NS, None),
        (BOOT_A, None, None),
        (None, ALIVE_UTC_NS, None),
        (None, None, ALIVE_MONO_NS),
    ],
)
def test_a_partial_previous_record_is_refused(
    boot_id: str | None, ts_utc_ns: int | None, ts_mono_ns: int | None
) -> None:
    with pytest.raises(ValueError, match="complete or wholly absent"):
        _classify(
            previous_boot_id=boot_id,
            previous_ts_utc_ns=ts_utc_ns,
            previous_ts_mono_ns=ts_mono_ns,
        )


@pytest.mark.parametrize("current_boot_id", [BOOT_A, BOOT_B])
def test_c1_host_utc_three_hours_behind_the_stamp_is_refused(current_boot_id: str) -> None:
    with pytest.raises(ClockJumpError, match="UTC clock moved backwards"):
        _classify(
            current_boot_id=current_boot_id,
            now_utc_ns=ALIVE_UTC_NS - THREE_HOURS_NS,
            now_mono_ns=ALIVE_MONO_NS + 30 * NS_PER_S,
        )


@pytest.mark.parametrize("step_ns", [HEARTBEAT_S * NS_PER_S + 1, -(HEARTBEAT_S * NS_PER_S + 1)])
def test_c2_ntp_step_within_one_boot_beyond_precision_is_refused(step_ns: int) -> None:
    with pytest.raises(ClockJumpError, match="disagree beyond precision"):
        _classify(
            now_utc_ns=ALIVE_UTC_NS + 30 * NS_PER_S + step_ns,
            now_mono_ns=ALIVE_MONO_NS + 30 * NS_PER_S,
        )


def test_c2_precision_is_the_supplied_heartbeat_interval() -> None:
    step_ns = HEARTBEAT_S * NS_PER_S
    at_precision = _classify(now_utc_ns=ALIVE_UTC_NS + 30 * NS_PER_S + step_ns)
    assert at_precision.boot_class is BootClass.PROCESS_RESTART
    assert at_precision.window == OutageWindow(
        start_ms=100_000_000, end_ms=100_035_000, precision_s=HEARTBEAT_S
    )
    # 6 s of disagreement: inside the 10 s default, outside a 5 s heartbeat.
    six_s = ALIVE_UTC_NS + 36 * NS_PER_S
    assert _classify(now_utc_ns=six_s, precision_s=OUTAGE_PRECISION_S).window == OutageWindow(
        start_ms=100_000_000, end_ms=100_036_000, precision_s=OUTAGE_PRECISION_S
    )
    with pytest.raises(ClockJumpError, match="disagree beyond precision"):
        _classify(now_utc_ns=six_s, precision_s=HEARTBEAT_S)


def test_host_reboot_window_rests_on_host_utc_alone_golden() -> None:
    """The documented HOST_REBOOT limit: across a reboot only a backwards UTC is refused."""
    new_boot_mono_ns = 2 * NS_PER_S
    # A real 30 s outage, host UTC stepped 3 h forward across the reboot: a 3 h 30 s window.
    forward = _classify(
        current_boot_id=BOOT_B,
        now_utc_ns=ALIVE_UTC_NS + 30 * NS_PER_S + THREE_HOURS_NS,
        now_mono_ns=new_boot_mono_ns,
    )
    assert forward == RestartEvidence(
        boot_class=BootClass.HOST_REBOOT,
        window=OutageWindow(start_ms=100_000_000, end_ms=110_830_000, precision_s=HEARTBEAT_S),
    )
    # A real 1 h outage, host UTC stepped 30 min back across the reboot: a 30 min window.
    backward = _classify(
        current_boot_id=BOOT_B,
        now_utc_ns=ALIVE_UTC_NS + 3600 * NS_PER_S - 1800 * NS_PER_S,
        now_mono_ns=new_boot_mono_ns,
    )
    assert backward == RestartEvidence(
        boot_class=BootClass.HOST_REBOOT,
        window=OutageWindow(start_ms=100_000_000, end_ms=101_800_000, precision_s=HEARTBEAT_S),
    )
    # The same two steps within one boot are refused: only there does the monotonic clock check.
    with pytest.raises(ClockJumpError, match="disagree beyond precision"):
        _classify(
            now_utc_ns=ALIVE_UTC_NS + 30 * NS_PER_S + THREE_HOURS_NS,
            now_mono_ns=ALIVE_MONO_NS + 30 * NS_PER_S,
        )
    with pytest.raises(ClockJumpError, match="disagree beyond precision"):
        _classify(
            now_utc_ns=ALIVE_UTC_NS + 1800 * NS_PER_S,
            now_mono_ns=ALIVE_MONO_NS + 3600 * NS_PER_S,
        )
    # Across the reboot only a UTC behind the previous stamp is refused, by one nanosecond.
    with pytest.raises(ClockJumpError, match="UTC clock moved backwards"):
        _classify(current_boot_id=BOOT_B, now_utc_ns=ALIVE_UTC_NS - 1, now_mono_ns=new_boot_mono_ns)


def test_restart_and_outage_share_one_stamp_rule() -> None:
    assert vars(restart)["valid_stamp"] is outage.valid_stamp
    assert not hasattr(restart, "_stamp")
    assert not hasattr(outage, "_timestamp")
    # The UNKNOWN path validates the current stamps with that rule and its unchanged message.
    for now_utc_ns in (True, -1):
        with pytest.raises(ValueError, match=r"^now_utc_ns must be a non-negative native integer$"):
            _no_previous(now_utc_ns=now_utc_ns)
    with pytest.raises(ValueError, match=r"^now_mono_ns must be a non-negative native integer$"):
        _no_previous(now_mono_ns=1.0)  # type: ignore[arg-type]


def test_an_empty_window_is_refused() -> None:
    with pytest.raises(ValueError, match="elapsed UTC"):
        _classify(now_utc_ns=ALIVE_UTC_NS, now_mono_ns=ALIVE_MONO_NS)
    with pytest.raises(ValueError, match="at least one millisecond"):
        _classify(now_utc_ns=ALIVE_UTC_NS + 1, now_mono_ns=ALIVE_MONO_NS + 1)
    with pytest.raises(ValueError, match="elapsed UTC"):
        _classify(current_boot_id=BOOT_B, now_utc_ns=ALIVE_UTC_NS, now_mono_ns=0)


def test_invalid_evidence_is_refused_even_without_a_previous_record() -> None:
    with pytest.raises(ValueError, match="boot id"):
        _no_previous(current_boot_id="not-a-boot-id")
    with pytest.raises(ValueError, match="now_utc_ns"):
        _no_previous(now_utc_ns=-1)
    with pytest.raises(ValueError, match="now_mono_ns"):
        _no_previous(now_mono_ns=True)
    with pytest.raises(ValueError, match="precision_s"):
        _no_previous(precision_s=0)
    with pytest.raises(ValueError, match="precision_s"):
        _classify(precision_s=5.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="previous_boot_id"):
        _classify(previous_boot_id=BOOT_B.upper())
    with pytest.raises(ValueError, match="alive_ts_utc_ns"):
        _classify(previous_ts_utc_ns=-1)
    with pytest.raises(ValueError, match="alive_ts_mono_ns"):
        _classify(current_boot_id=BOOT_B, previous_ts_mono_ns=-1)


def test_restart_evidence_is_frozen_and_never_half_known() -> None:
    window = OutageWindow(start_ms=1, end_ms=2, precision_s=HEARTBEAT_S)
    with pytest.raises(ValueError, match="or UNKNOWN"):
        RestartEvidence(boot_class=BootClass.HOST_REBOOT, window=None)
    with pytest.raises(ValueError, match="or UNKNOWN"):
        RestartEvidence(boot_class=None, window=window)
    with pytest.raises(ValueError, match="or UNKNOWN"):
        RestartEvidence(boot_class="HOST_REBOOT", window=window)  # type: ignore[arg-type]
    evidence = RestartEvidence(boot_class=BootClass.HOST_REBOOT, window=window)
    with pytest.raises(dataclasses.FrozenInstanceError):
        evidence.boot_class = None  # type: ignore[misc]
    assert RestartEvidence(boot_class=None, window=None) == RESTART_UNKNOWN


def _alive() -> CoreHealth:
    return CoreHealth(
        ts_utc_ns=ALIVE_UTC_NS + 7 * NS_PER_MS,
        ts_mono_ns=ALIVE_MONO_NS,
        service_state="RUNNING",
        store_state="PASS",
        vault_state="PASS",
        preflight_state="UNVERIFIED",
        non_flat=None,
        last_protect_verified_ns=None,
    )


@pytest.mark.parametrize(
    ("elapsed_utc_ns", "now_mono_ns", "same_boot"),
    [
        (30 * NS_PER_S, ALIVE_MONO_NS + 30 * NS_PER_S, True),
        (30 * NS_PER_S + OUTAGE_PRECISION_NS, ALIVE_MONO_NS + 30 * NS_PER_S, True),
        (40 * NS_PER_S, 2 * NS_PER_S, False),
    ],
)
def test_the_extracted_primitive_and_outage_bounds_give_identical_bounds(
    elapsed_utc_ns: int, now_mono_ns: int, same_boot: bool
) -> None:
    alive = _alive()
    now_utc_ns = alive.ts_utc_ns + elapsed_utc_ns
    primitive = checked_bounds(
        alive.ts_utc_ns,
        alive.ts_mono_ns,
        now_utc_ns,
        now_mono_ns,
        same_boot=same_boot,
        precision_ns=OUTAGE_PRECISION_NS,
    )
    assert primitive == outage_bounds(alive, now_utc_ns, now_mono_ns, same_boot=same_boot)
    assert primitive == (100_000_007, 100_000_007 + elapsed_utc_ns // NS_PER_MS)


def test_the_primitive_and_outage_bounds_refuse_the_same_step_at_the_same_precision() -> None:
    alive = _alive()
    now_utc_ns = alive.ts_utc_ns + 30 * NS_PER_S + OUTAGE_PRECISION_NS + 1
    now_mono_ns = ALIVE_MONO_NS + 30 * NS_PER_S
    with pytest.raises(ClockJumpError, match="disagree beyond precision"):
        outage_bounds(alive, now_utc_ns, now_mono_ns, same_boot=True)
    with pytest.raises(ClockJumpError, match="disagree beyond precision"):
        checked_bounds(
            alive.ts_utc_ns,
            alive.ts_mono_ns,
            now_utc_ns,
            now_mono_ns,
            same_boot=True,
            precision_ns=OUTAGE_PRECISION_NS,
        )
    with pytest.raises(ValueError, match="precision_ns"):
        checked_bounds(
            alive.ts_utc_ns,
            alive.ts_mono_ns,
            now_utc_ns,
            now_mono_ns,
            same_boot=True,
            precision_ns=0,
        )
