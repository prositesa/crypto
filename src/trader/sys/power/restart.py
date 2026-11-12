"""FN24 restart classification: boot class and outage window from primitive heartbeat stamps.

Pure: no clock, file or settings read. ``precision_s`` is the heartbeat interval the caller
supplies. No previous record gives explicit UNKNOWN, never an invented outage.
"""

from dataclasses import dataclass
from typing import Final

from trader.sys.power.boot import valid_boot_id
from trader.sys.power.outage import checked_bounds
from trader_domain.clock import NS_PER_S
from trader_domain.outage_model import BootClass, OutageWindow, classify_boot


def _stamp(value: object, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative native integer")


@dataclass(frozen=True, slots=True)
class RestartEvidence:
    """Boot class and outage window of this start; both ``None`` means UNKNOWN."""

    boot_class: BootClass | None
    window: OutageWindow | None

    def __post_init__(self) -> None:
        if self.boot_class is None and self.window is None:
            return
        if type(self.boot_class) is not BootClass or type(self.window) is not OutageWindow:
            raise ValueError("restart evidence is a native boot class with its window, or UNKNOWN")

    @property
    def known(self) -> bool:
        return self.boot_class is not None


RESTART_UNKNOWN: Final = RestartEvidence(boot_class=None, window=None)
"""No previous heartbeat record: neither a boot class nor an outage window is claimed."""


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
    """
    if type(precision_s) is not int or precision_s <= 0:
        raise ValueError("precision_s must be a positive native integer")
    current = valid_boot_id(current_boot_id)
    _stamp(now_utc_ns, "now_utc_ns")
    _stamp(now_mono_ns, "now_mono_ns")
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
