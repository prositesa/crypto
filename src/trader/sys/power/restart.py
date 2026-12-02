"""FN24 restart classification: boot class and outage window from primitive heartbeat stamps.

Pure: no clock, file or settings read. ``precision_s`` is the heartbeat interval the caller
supplies. No previous record gives explicit UNKNOWN, never an invented outage.
"""

from trader.sys.power.boot import valid_boot_id
from trader.sys.power.outage import checked_bounds, valid_stamp
from trader_domain.clock import NS_PER_S
from trader_domain.outage_model import BootClass, OutageWindow, classify_boot
from trader_domain.power_evidence import (
    RESTART_UNKNOWN,
    RestartEvidence,
)

__all__ = [
    "RESTART_UNKNOWN",
    "RestartEvidence",
    "classify_restart",
]


def classify_restart(
    *,
    previous_boot_id: str | None,
    previous_ts_utc_ns: int | None,
    previous_ts_mono_ns: int | None,
    current_boot_id: str,
    now_utc_ns: int,
    now_mono_ns: int,
    precision_s: int,
) -> RestartEvidence:
    """Classify this start against the previous heartbeat record, refusing clock jumps.

    Same boot gives PROCESS_RESTART with the monotonic check; a different boot gives HOST_REBOOT
    with no monotonic comparison. Raises ``ClockJumpError`` when the clocks cannot give an honest
    window, and ``ValueError`` for a partial previous record or an empty window.

    The limit of HOST_REBOOT: the new boot restarted the monotonic clock, so its window rests on
    host UTC alone and only a UTC earlier than the previous stamp is refused. A forward UTC step
    across the reboot (a host clock that NTP corrected during the reboot, for example), or a
    backwards step smaller than the outage, cannot be detected: it lengthens or shortens the
    window, which is then accepted as given. A consumer (FN25) never reads a HOST_REBOOT window
    as clock-verified.
    """
    if type(precision_s) is not int or precision_s <= 0:
        raise ValueError("precision_s must be a positive native integer")
    current = valid_boot_id(current_boot_id)
    valid_stamp(now_utc_ns, "now_utc_ns")
    valid_stamp(now_mono_ns, "now_mono_ns")
    if previous_boot_id is None and previous_ts_utc_ns is None and previous_ts_mono_ns is None:
        return RESTART_UNKNOWN
    if previous_boot_id is None or previous_ts_utc_ns is None or previous_ts_mono_ns is None:
        raise ValueError("a previous heartbeat record is complete or wholly absent")
    boot_class = classify_boot(previous_boot_id, current)
    start_ms, end_ms = checked_bounds(
        previous_ts_utc_ns,
        previous_ts_mono_ns,
        now_utc_ns,
        now_mono_ns,
        same_boot=boot_class is BootClass.PROCESS_RESTART,
        precision_ns=precision_s * NS_PER_S,
    )
    return RestartEvidence(
        boot_class=boot_class,
        window=OutageWindow(start_ms=start_ms, end_ms=end_ms, precision_s=precision_s),
    )
