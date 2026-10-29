"""Read-only re-run of the PR #29 review probes against 3c14888b9 (new API), on the scratch copy.

argv[1] = the scratch src directory. Constructors are written here, independent of the PR tests.
"""

import sys
from decimal import Decimal as D
from typing import Any

sys.path.insert(0, sys.argv[1])

import trader_domain.outage_model as om  # noqa: E402
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of  # noqa: E402
from trader_domain.exec_ids import Ownership  # noqa: E402
from trader_domain.outage_model import (  # noqa: E402
    BootClass,
    OutageEvent,
    OutageEventKind,
    OutageRecord,
    OutageWindow,
    PositionState,
    ProtectionState,
)
from trader_domain.risk_intent import RiskBook  # noqa: E402
from trader_domain.venue_models import (  # noqa: E402
    MarginType,
    OrderSide,
    VenueFill,
    VenueIncome,
    VenuePosition,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, venue_of  # noqa: E402

print("module", om.__file__)

ALIVE = 1_000_000  # alive.ts
CONTAINER = 1_500_000  # container start
NOW = 1_510_000  # FN24 "now": this process start
PROTECTED = 1_530_000  # S7
RECOVERED = 1_560_000  # S11
win = OutageWindow(start_ms=ALIVE, end_ms=NOW, precision_s=10)
USD_M = ContractVenue.USD_M
BYBIT = ContractVenue.BYBIT_LINEAR


def probe(name: str, fn: Any) -> None:
    try:
        print(f"{name}: ACCEPTED -> {fn()}")
    except (ValueError, TypeError) as exc:
        first = str(exc).splitlines()[0]
        print(f"{name}: REFUSED ({type(exc).__name__}) -> {first}")


def scope(seg: ContractVenue = USD_M, book: RiskBook = RiskBook.LIVE) -> VenueScope:
    return VenueScope(book=book, venue_id=venue_of(seg), segment=seg)


def vpos(seg: ContractVenue = USD_M, sym: str = "BTCUSDT", book: RiskBook = RiskBook.LIVE,
         **ch: Any) -> VenuePosition:
    values: dict[str, Any] = dict(
        scope=scope(seg, book), key=InstrumentKey(seg, sym), family=ContractFamily.CRYPTO_PERPETUAL,
        signed_quantity=D("0.5"), qty_unit=quantity_unit_of(seg), entry_price=D("40000"),
        mark_price=D("41000"), liquidation_price=D("20000"), leverage=5,
        margin_type=MarginType.ISOLATED, margin_asset="USDT", unrealized_pnl=D("1"),
        update_time_ms=ALIVE,
    )
    values.update(ch)
    return VenuePosition.model_validate(values)


def pos(prot: ProtectionState = ProtectionState.VERIFIED, at: int | None = PROTECTED,
        **kw: Any) -> PositionState:
    return PositionState(position=vpos(**kw), protection=prot,
                         verified_at_ms=at if prot is ProtectionState.VERIFIED else None)


def fill(tid: str = "1", at: int = NOW, own: Ownership = Ownership.OWN,
         seg: ContractVenue = USD_M, book: RiskBook = RiskBook.LIVE) -> VenueFill:
    return VenueFill(
        scope=scope(seg, book), key=InstrumentKey(seg, "BTCUSDT"), trade_id=tid, order_id="9",
        client_id=None, side=OrderSide.SELL, quantity=D("0.5"), price=D("39000"),
        commission=None, commission_asset=None, realized_pnl=D("-5"), event_time_ms=at,
        ownership=own,
    )


def income(tid: str = "5", at: int = NOW, typ: str = "FUNDING_FEE") -> VenueIncome:
    return VenueIncome(scope=scope(), key=InstrumentKey(USD_M, "BTCUSDT"), transaction_id=tid,
                       income_type=typ, asset="USDT", amount=D("-1.25"), event_time_ms=at)


def rec(**kw: Any) -> OutageRecord:
    values: dict[str, Any] = {"boot_class": BootClass.HOST_REBOOT, "window": win}
    values.update(kw)
    return OutageRecord(**values)


# Finding 1 (blocker): identity, book, unit, duplicates.
probe("F1/P7 Binance + Bybit BTCUSDT after-rows",
      lambda: [r.identity for r in rec(positions_after=(pos(), pos(seg=BYBIT))).positions_after])
probe("F1 LIVE + PAPER BTCUSDT on Binance after-rows",
      lambda: rec(positions_after=(pos(), pos(book=RiskBook.PAPER))).protected_in(RiskBook.LIVE))
probe("F1 duplicate (scope,key) in positions_after", lambda: rec(positions_after=(pos(), pos())))
probe("F1 duplicate (scope,key) in positions_before",
      lambda: rec(positions_before=(pos(at=ALIVE - 1), pos(ProtectionState.UNKNOWN))))
probe("F1 qty_unit carried", lambda: pos(seg=ContractVenue.COIN_M, sym="BTCUSD_PERP").position.qty_unit)
probe("F1 PAPER MISSING does not block LIVE predicate; all_protected",
      lambda: (lambda r: (r.protected_in(RiskBook.LIVE), r.all_protected))(
          rec(positions_after=(pos(), pos(ProtectionState.MISSING, book=RiskBook.PAPER)))))

# Finding 2: non-ASCII symbol; ':' separator.
probe("F2/P8 non-ASCII Binance symbol",
      lambda: pos(sym="币安人生USDT").position.key.symbol.encode("unicode_escape"))
probe("F2 symbol containing ':'", lambda: pos(sym="BTC:USDT").position.key.symbol)

# Finding 3: stale evidence on a PROCESS_RESTART.
probe("F3/P4 PROCESS_RESTART, no container_start, after-row verified at alive+5s",
      lambda: rec(boot_class=BootClass.PROCESS_RESTART, recovered_ms=RECOVERED,
                  positions_after=(pos(at=ALIVE + 5_000),)).all_protected)
probe("F3 PROCESS_RESTART, after-row verified at now-1",
      lambda: rec(boot_class=BootClass.PROCESS_RESTART, positions_after=(pos(at=NOW - 1),)))
probe("F3 PROCESS_RESTART, after-row verified at now (this process)",
      lambda: rec(boot_class=BootClass.PROCESS_RESTART, recovered_ms=RECOVERED,
                  positions_after=(pos(at=NOW),)).all_protected)

# Finding 4: plan order of events.
probe("F4/P1 window [alive,now] + container + later protected/recovered",
      lambda: rec(container_start_ms=CONTAINER, protected_ms=PROTECTED,
                  recovered_ms=RECOVERED).window.duration_ms)
probe("F4/P2 after-row verified at S7 (after now)",
      lambda: rec(container_start_ms=CONTAINER, protected_ms=PROTECTED, recovered_ms=RECOVERED,
                  positions_after=(pos(at=PROTECTED),)).all_protected)
probe("F4 protected before now", lambda: rec(protected_ms=NOW - 1))
probe("F4 container after now", lambda: rec(container_start_ms=NOW + 1))
probe("F4 recovered before protected", lambda: rec(protected_ms=PROTECTED, recovered_ms=PROTECTED - 1))

# Finding 5: exchange-clock events.
probe("F5/P3 FILL 3 s before alive.ts",
      lambda: rec(gap_events=(OutageEvent(kind=OutageEventKind.FILL,
                                          fact=fill(at=ALIVE - 3_000)),)).backlog_events)
probe("F5 FILL 60 s before alive.ts (backlog)",
      lambda: len(rec(gap_events=(OutageEvent(kind=OutageEventKind.FILL,
                                              fact=fill(at=ALIVE - 60_000)),)).backlog_events or ()))
probe("F5 FILL at recovered + 500 ms skew",
      lambda: rec(recovered_ms=RECOVERED, gap_events=(OutageEvent(
          kind=OutageEventKind.FILL, fact=fill(at=RECOVERED + 500)),)).is_recovered)
probe("F5 FILL at recovered + 501 ms",
      lambda: rec(recovered_ms=RECOVERED, gap_events=(OutageEvent(
          kind=OutageEventKind.FILL, fact=fill(at=RECOVERED + 501)),)))
probe("F5 out of order events",
      lambda: rec(gap_events=(OutageEvent(kind=OutageEventKind.FILL, fact=fill("2", at=NOW)),
                              OutageEvent(kind=OutageEventKind.FILL, fact=fill("3", at=NOW - 1)))))
probe("F5 field name at_exch_ms",
      lambda: OutageEvent(kind=OutageEventKind.FILL, fact=fill(at=123)).at_exch_ms)

# Finding 6: closure kinds.
for kind, own in ((OutageEventKind.ADL, Ownership.EXCHANGE_ADL),
                  (OutageEventKind.DELIVERY_SETTLEMENT, Ownership.EXCHANGE_SETTLEMENT),
                  (OutageEventKind.EXTERNAL_CLOSE, Ownership.FOREIGN)):
    probe(f"F6 {kind} with {own} fill",
          lambda kind=kind, own=own: OutageEvent(kind=kind, fact=fill(own=own)).kind)
probe("F6 DELIVERY_SETTLEMENT income row",
      lambda: OutageEvent(kind=OutageEventKind.DELIVERY_SETTLEMENT,
                          fact=income(typ="DELIVERED_SETTELMENT")).kind)
probe("F6 EXTERNAL_CLOSE carrying a liquidation fill",
      lambda: OutageEvent(kind=OutageEventKind.EXTERNAL_CLOSE,
                          fact=fill(own=Ownership.EXCHANGE_LIQUIDATION)))
probe("F6 LIQUIDATION carrying an ADL fill",
      lambda: OutageEvent(kind=OutageEventKind.LIQUIDATION, fact=fill(own=Ownership.EXCHANGE_ADL)))
probe("F6 ADL carrying an OWN fill",
      lambda: OutageEvent(kind=OutageEventKind.ADL, fact=fill(own=Ownership.OWN)))

# Finding 7: event content and de-duplication.
ev = OutageEvent(kind=OutageEventKind.STOP_HIT, fact=fill(tid="77"))
probe("F7 event carries scope/key/ids/qty/price",
      lambda: (ev.scope.venue_id, ev.key, ev.fact.trade_id, ev.fact.order_id,  # type: ignore[union-attr]
               ev.fact.quantity, ev.fact.price, ev.identity))  # type: ignore[union-attr]
probe("F7 same trade from two endpoints (FILL and STOP_HIT)",
      lambda: rec(gap_events=(OutageEvent(kind=OutageEventKind.FILL, fact=fill(tid="77")), ev)))
probe("F7 same trade id on Binance and Bybit",
      lambda: len(rec(gap_events=(OutageEvent(kind=OutageEventKind.FILL, fact=fill(tid="77")),
                                  OutageEvent(kind=OutageEventKind.FILL,
                                              fact=fill(tid="77", seg=BYBIT)))).gap_events or ()))
probe("F7 duplicate funding income",
      lambda: rec(gap_events=(OutageEvent(kind=OutageEventKind.FUNDING, fact=income()),
                              OutageEvent(kind=OutageEventKind.FUNDING, fact=income()))))
probe("F7 funding amount kept",
      lambda: OutageEvent(kind=OutageEventKind.FUNDING, fact=income()).fact.amount)  # type: ignore[union-attr]

# Mutant killers named in the findings (new API).
probe("M17 killer: UNKNOWN row then stale VERIFIED row",
      lambda: rec(positions_after=(pos(ProtectionState.UNKNOWN),
                                   pos(seg=BYBIT, at=ALIVE - 1))))
for state in (ProtectionState.PENDING, ProtectionState.UNKNOWN, ProtectionState.MISSING):
    probe(f"M18/M19 VERIFIED + {state}: (all_protected, protected_in LIVE)",
          lambda state=state: (lambda r: (r.all_protected, r.protected_in(RiskBook.LIVE)))(
              rec(positions_after=(pos(), pos(state, seg=BYBIT)))))
for field in ("protected_ms", "recovered_ms"):
    probe(f"M09 {field} before window end", lambda field=field: rec(**{field: NOW - 1}))
    probe(f"M09 {field} = alive-1", lambda field=field: rec(**{field: ALIVE - 1}))
probe("M09 container_start = alive-1", lambda: rec(container_start_ms=ALIVE - 1))
probe("M09 container_start = now+1", lambda: rec(container_start_ms=NOW + 1))
probe("M10 killer: container 1_500_000, recovered 1_400_000",
      lambda: rec(container_start_ms=CONTAINER, recovered_ms=CONTAINER - 100_000))
probe("M10 killer: container 1_500_000, protected 1_400_000",
      lambda: rec(container_start_ms=CONTAINER, protected_ms=CONTAINER - 100_000))
probe("M05 zero-length window", lambda: OutageWindow(start_ms=1_000, end_ms=1_000))
probe("M01 negative window start", lambda: OutageWindow(start_ms=-1, end_ms=2_000))
probe("M01 negative verified_at_ms", lambda: pos(at=-1))
probe("M01 negative recovered_ms", lambda: rec(recovered_ms=-1))
probe("M01 negative event time (VenueFill)", lambda: fill(at=-1))
probe("M03 entry_price 0", lambda: pos(entry_price=D(0)))
probe("M07 mark_price 0", lambda: pos(mark_price=D(0)))
probe("M07 mark_price -1", lambda: pos(mark_price=D("-1")))
forged = VenuePosition.model_construct(**{**{n: getattr(vpos(), n) for n in VenuePosition.model_fields},
                                          "mark_price": D("-1")})
probe("M07 forged (model_construct) mark_price -1 into PositionState",
      lambda: PositionState(position=forged, protection=ProtectionState.UNKNOWN))
probe("M08 protection='VERIFIED' str, verified_at_ms None",
      lambda: PositionState(position=vpos(), protection="VERIFIED", verified_at_ms=None))  # type: ignore[arg-type]
probe("M08 protection='VERIFIED' str, verified_at_ms set",
      lambda: PositionState(position=vpos(), protection="VERIFIED", verified_at_ms=PROTECTED))  # type: ignore[arg-type]
