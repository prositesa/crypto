"""Proposed killer checks, one per surviving mutant. Exit 0 if check holds (original behaviour)."""

import sys
from decimal import Decimal as D

from trader_domain.outage_model import (
    BootClass,
    OutageEvent,
    OutageEventKind,
    OutageRecord,
    OutageWindow,
    PositionState,
    ProtectionState,
)

W = OutageWindow(start_ms=1_000, end_ms=2_000)


def pos(protection=ProtectionState.VERIFIED, at=1_500, **kw):
    base = dict(symbol="BTCUSDT", quantity=D("0.5"), entry_price=D("40000"), mark_price=D("41000"),
                protection=protection, verified_at_ms=at if protection is ProtectionState.VERIFIED else None)
    base.update(kw)
    return PositionState(**base)


def refused(fn) -> bool:
    try:
        fn()
    except ValueError:
        return True
    return False


CHECKS = {
    "M01": lambda: refused(lambda: OutageWindow(start_ms=-1, end_ms=2_000)),
    "M02": lambda: refused(lambda: OutageWindow(start_ms=True, end_ms=2_000)),
    "M03": lambda: refused(lambda: pos(entry_price=D(0))),
    "M04": lambda: refused(lambda: pos(symbol="btc usdt")),
    "M05": lambda: refused(lambda: OutageWindow(start_ms=1_000, end_ms=1_000)),
    "M06": lambda: refused(lambda: OutageWindow(start_ms=1_000, end_ms=2_000, precision_s=1.5)),
    "M07": lambda: refused(lambda: pos(mark_price=D("-1"))),
    "M08": lambda: refused(lambda: pos(protection="VERIFIED", verified_at_ms=None)),
    "M09": lambda: refused(lambda: OutageRecord(boot_class=BootClass.HOST_REBOOT, window=W, recovered_ms=2_001)),
    "M10": lambda: refused(lambda: OutageRecord(boot_class=BootClass.HOST_REBOOT, window=W,
                                                container_start_ms=1_500, recovered_ms=1_400)),
    "M11": lambda: refused(lambda: OutageRecord(boot_class=BootClass.HOST_REBOOT, window=W, nvme_wait_ms=-1)),
    "M12": lambda: refused(lambda: OutageRecord(boot_class="HOST_REBOOT", window=W)),
    "M13": lambda: refused(lambda: OutageRecord(boot_class=BootClass.HOST_REBOOT, window=(1_000, 2_000))),
    "M14": lambda: refused(lambda: OutageRecord(boot_class=BootClass.HOST_REBOOT, window=W, gap_events=("FILL",))),
    "M15": lambda: not refused(lambda: OutageRecord(
        boot_class=BootClass.HOST_REBOOT, window=W,
        gap_events=(OutageEvent(kind=OutageEventKind.FILL, at_ms=1_500),
                    OutageEvent(kind=OutageEventKind.FUNDING, at_ms=1_500)))),
    "M16": lambda: refused(lambda: OutageRecord(boot_class=BootClass.HOST_REBOOT, window=W,
                                                positions_before=({"symbol": "BTCUSDT"},))),
    "M17": lambda: refused(lambda: OutageRecord(boot_class=BootClass.HOST_REBOOT, window=W,
                                                positions_after=(pos(ProtectionState.UNKNOWN), pos(at=999)))),
    "M18": lambda: not OutageRecord(boot_class=BootClass.HOST_REBOOT, window=W,
                                    positions_after=(pos(), pos(ProtectionState.MISSING))).all_protected,
    "M19": lambda: all(not OutageRecord(boot_class=BootClass.HOST_REBOOT, window=W,
                                        positions_after=(pos(), pos(state))).all_protected
                       for state in (ProtectionState.PENDING, ProtectionState.UNKNOWN, ProtectionState.MISSING)),
    "M20": lambda: refused(lambda: OutageEvent(kind="FILL", at_ms=1_500)),
}

if __name__ == "__main__":
    wanted = sys.argv[1:] or sorted(CHECKS)
    bad = []
    for key in wanted:
        try:
            ok = CHECKS[key]()
        except Exception as exc:  # a crash other than ValueError counts as not-holding
            ok = False
            print(f"{key} raised {type(exc).__name__}: {exc}")
        print(f"{key} {'HOLDS' if ok else 'BROKEN'}")
        if not ok:
            bad.append(key)
    sys.exit(1 if bad else 0)
