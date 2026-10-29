"""Read-only probes of PR #29 outage_model at 150a1a18 (plan-conformance review)."""

import sys
from decimal import Decimal as D

sys.path.insert(0, sys.argv[1])

from trader_domain.outage_model import (  # noqa: E402
    BootClass,
    OutageEvent,
    OutageEventKind,
    OutageRecord,
    OutageWindow,
    PositionState,
    ProtectionState,
)


def probe(name, fn):
    try:
        result = fn()
        print(f"{name}: ACCEPTED -> {result}")
    except ValueError as exc:
        print(f"{name}: REFUSED -> {exc}")


def pos(sym="BTCUSDT", prot=ProtectionState.VERIFIED, at=None):
    return PositionState(
        symbol=sym,
        quantity=D("0.5"),
        entry_price=D("40000"),
        mark_price=D("41000"),
        protection=prot,
        verified_at_ms=at,
    )


ALIVE = 1_000_000  # alive.ts (last heartbeat before the cut)
CONTAINER = 1_500_000  # container start after power returns
NOW = 1_510_000  # FN24 "now": core reads boot_id and alive.json at start
PROTECTED = 1_530_000  # S7: protection verified
RECOVERED = 1_560_000  # S11: recovered
win = OutageWindow(start_ms=ALIVE, end_ms=NOW, precision_s=10)

# P1: plan window [alive.ts, now] computed at start; t_protected/t_recovered come later.
probe(
    "P1 plan-order window [alive,now] + later t_protected/t_recovered",
    lambda: OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=win,
        container_start_ms=CONTAINER,
        protected_ms=PROTECTED,
        recovered_ms=RECOVERED,
    ).is_recovered,
)
# P2: S7 evidence for an after-position, dated after 'now'.
probe(
    "P2 after-position verified at S7 (after now)",
    lambda: OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=win,
        container_start_ms=CONTAINER,
        positions_after=(pos(at=PROTECTED),),
    ).all_protected,
)
# P3: a fill 3 s before alive.ts that core never processed, found by S5/S6 reconciliation.
win2 = OutageWindow(start_ms=ALIVE, end_ms=RECOVERED)
probe(
    "P3 gap event 3 s before alive.ts (unprocessed before the crash)",
    lambda: OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=win2,
        gap_events=(OutageEvent(kind=OutageEventKind.FILL, at_ms=ALIVE - 3_000),),
    ).gap_events,
)
# P4: pre-crash evidence inside the 10 s precision band, no container_start known.
probe(
    "P4 after-position evidence 5 s after alive.ts (pre-crash), container_start unknown",
    lambda: OutageRecord(
        boot_class=BootClass.PROCESS_RESTART,
        window=win2,
        recovered_ms=RECOVERED,
        positions_after=(pos(at=ALIVE + 5_000),),
    ).all_protected,
)
# P5: protected_ms claimed while an after-position has no stop.
probe(
    "P5 protected_ms set while an after-position is MISSING",
    lambda: OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=win2,
        protected_ms=PROTECTED,
        recovered_ms=RECOVERED,
        positions_after=(pos(prot=ProtectionState.MISSING),),
    ).all_protected,
)
# P6: all_protected True but protected_ms unknown, and evidence later than protected_ms.
probe(
    "P6 verified_at_ms later than protected_ms",
    lambda: OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=win2,
        protected_ms=PROTECTED,
        recovered_ms=RECOVERED,
        positions_after=(pos(at=RECOVERED),),
    ).all_protected,
)
# P7: two venues list BTCUSDT; both rows are indistinguishable.
probe(
    "P7 two BTCUSDT positions (Binance + Bybit) in positions_after",
    lambda: OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=win2,
        positions_after=(pos(at=RECOVERED), pos(at=RECOVERED)),
    ).positions_after,
)
# P8: Binance non-ASCII symbol (BX-ENV-07).
probe("P8 non-ASCII Binance symbol", lambda: pos(sym="币安人生USDT", at=1).symbol.encode("unicode_escape"))
# P9: COIN-M and Kraken symbols.
probe("P9 BTCUSD_PERP", lambda: pos(sym="BTCUSD_PERP", at=1).symbol)
probe("P9 PF_XBTUSD", lambda: pos(sym="PF_XBTUSD", at=1).symbol)
# P10: clock-jump variant (now before alive.ts).
probe("P10 clock jumped back: now < alive.ts", lambda: OutageWindow(start_ms=ALIVE, end_ms=ALIVE - 60_000))
# P11: precision is never used by contains().
probe("P11 contains(start - 1) with precision 10 s", lambda: OutageWindow(start_ms=ALIVE, end_ms=NOW).contains(ALIVE - 1))
# P12: verified_at_ms on a MISSING row is accepted.
probe("P12 MISSING row carrying verified_at_ms", lambda: pos(prot=ProtectionState.MISSING, at=5).protection)
# P13: nvme wait longer than the whole window.
probe(
    "P13 nvme_wait_ms longer than the window",
    lambda: OutageRecord(boot_class=BootClass.HOST_REBOOT, window=OutageWindow(start_ms=0, end_ms=10), nvme_wait_ms=10**9).nvme_wait_ms,
)
# P14: PROCESS_RESTART with an nvme wait.
probe(
    "P14 PROCESS_RESTART carrying nvme_wait_ms",
    lambda: OutageRecord(boot_class=BootClass.PROCESS_RESTART, window=win2, nvme_wait_ms=5_000).nvme_wait_ms,
)
