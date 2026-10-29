"""Re-run of the review's guardprobe scenarios against 85fcd55fc (verifier probe, no I/O)."""

from decimal import Decimal as D

from trader_domain.contract_family import ContractVenue
from trader_domain.guard_view import (
    ProtectionState,
    ProtectionView,
    ProtectiveKind,
    ProtectiveLeg,
    RouterDownView,
)
from trader_domain.portal_view import QuantityUnit, upnl, upnl_linear
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

MS = 1_000_000
HOUR_MS = 3_600_000
BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
ETH = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")


def leg(kind: ProtectiveKind, oid: str, ns: int | None) -> ProtectiveLeg:
    return ProtectiveLeg(kind, oid, D("100"), ns)


def row(inst: InstrumentKey, as_of: int, state: ProtectionState, legs: tuple[ProtectiveLeg, ...],
        reason: str | None = None, mode: RiskBook = RiskBook.LIVE) -> ProtectionView:
    return ProtectionView(inst, mode, state, as_of, "probe", D("1"), D("100"), D("101"),
                          D("50"), None, legs, reason)


def attempt(label: str, make: object) -> None:
    try:
        result = make()  # type: ignore[operator]
        print(f"{label}: ACCEPTED {result!r}")
    except (ValueError, TypeError) as exc:
        print(f"{label}: REFUSED {type(exc).__name__}: {exc}")


now = 10 * HOUR_MS
old_as_of = now - 2 * HOUR_MS
old = row(BTC, old_as_of, ProtectionState.VERIFIED,
          (leg(ProtectiveKind.STOP, "s-btc", old_as_of * MS),))
fresh = row(ETH, now - 1_000, ProtectionState.VERIFIED,
            (leg(ProtectiveKind.STOP, "s-eth", (now - 1_000) * MS),))
view = RouterDownView((fresh, old), now, "probe")
print("view freshness (2-hour-old row inside, 60 s threshold):", view.freshness(now, 60_000).status)
print("view headline protection_verified_ns:", view.protection_verified_ns,
      "== oldest:", view.protection_verified_ns == old_as_of * MS)
age = view.verification_age(now, 60_000)
print("view verification age status:", None if age is None else age.status)
print("old row freshness:", old.freshness(now, 60_000).status,
      "| fresh row freshness:", fresh.freshness(now, 60_000).status)

attempt("UNKNOWN row with a verified stop leg",
        lambda: row(ETH, now, ProtectionState.UNKNOWN,
                    (leg(ProtectiveKind.STOP, "s", 36_000_000_000_000),), "read failed"))
unknown = row(ETH, now, ProtectionState.UNKNOWN,
              (leg(ProtectiveKind.STOP, "s", None),), "read failed")
only_unknown = RouterDownView((unknown,), now, "probe")
print("UNKNOWN-only view: headline", only_unknown.protection_verified_ns,
      "verified_count", only_unknown.verified_count, "unprotected", only_unknown.unprotected_count)
attempt("PAPER row in router-down view",
        lambda: row(BTC, now, ProtectionState.VERIFIED,
                    (leg(ProtectiveKind.STOP, "s", 1),), mode=RiskBook.PAPER))
attempt("VERIFIED row whose stop has no verification",
        lambda: row(BTC, now, ProtectionState.VERIFIED, (leg(ProtectiveKind.STOP, "s", None),)))
attempt("VERIFIED row with only a take-profit",
        lambda: row(BTC, now, ProtectionState.VERIFIED, (leg(ProtectiveKind.TAKE_PROFIT, "t", 1),)))
attempt("MISSING row with a stop leg",
        lambda: row(BTC, now, ProtectionState.MISSING, (leg(ProtectiveKind.STOP, "s", None),), "x"))
attempt("MISSING row with a verified take-profit leg (design: facts kept)",
        lambda: row(BTC, now, ProtectionState.MISSING,
                    (leg(ProtectiveKind.TAKE_PROFIT, "t", 1),), "x").legs)

okx = upnl(QuantityUnit.CONTRACT_LINEAR, D("100"), D("60000"), D("61000"), contract_value=D("0.01"))
print("OKX 100 contracts x ctVal 0.01, 60000 -> 61000:", okx,
      "| base-coin kernel on the raw count:", upnl_linear(D("100"), D("60000"), D("61000")))
attempt("CONTRACT_LINEAR without contract_value",
        lambda: upnl(QuantityUnit.CONTRACT_LINEAR, D("100"), D("60000"), D("61000")))
attempt("plain str 'BASE' as unit", lambda: upnl("BASE", D("1"), D("1"), D("2")))  # type: ignore[arg-type]
