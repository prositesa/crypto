from pathlib import Path
p = Path("src/trader_domain/risk_sizing.py")
t = p.read_text(encoding="utf-8")
def rep(old, new):
    global t
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)
rep("""def stop_sanity(
    *,
    entry_price: Decimal,
    stop_price: Decimal,
    atr: AtrEstimate,
    round_trip_cost: Decimal,
    method: RiskMethod,
) -> RiskCode | None:
    \"\"\"``RISK.STOP_TOO_TIGHT`` when the stop distance ``|P_e - S| / P_e`` is below ``max(k_atr x
    ATR14 / P_e, k_cost x round_trip_cost)``; ``RISK.STATS_UNAVAILABLE`` when the ATR is not OK;
    None when the stop is sane.

    Raises:
        ValueError: a price not above zero, the stop at the entry, a negative cost.
    \"\"\"
    entry = _positive(entry_price, "the entry price")
    stop = _positive(stop_price, "the stop price")
    cost = _not_negative(round_trip_cost, "the round-trip cost")
    if stop == entry:
        raise ValueError("a stop lies away from the entry")
""", """def stop_sanity(  # noqa: PLR0913 - the order, its stop, the swing and the two noise terms
    *,
    entry_price: Decimal,
    stop_price: Decimal,
    swing_price: Decimal | None,
    atr: AtrEstimate,
    round_trip_cost: Decimal,
    method: RiskMethod,
) -> RiskCode | None:
    \"\"\"``RISK.STOP_TOO_TIGHT`` when the stop distance ``|P_e - S| / P_e`` is below ``max(k_atr x
    ATR14 / P_e, k_cost x round_trip_cost)``, or when the stop does not lie beyond the recent
    swing (plan amendment 6): a long's stop at or above ``swing_price`` (the swing low), a short's
    at or below it (the swing high). ``swing_price`` None means the plan gave no swing level: that
    term is skipped (the ATR and cost terms still apply). ``RISK.STATS_UNAVAILABLE`` when the ATR
    is not OK; None when the stop is sane. The side is the stop's: below the entry is a long.

    Raises:
        ValueError: a price not above zero, the stop at the entry, a negative cost.
    \"\"\"
    entry = _positive(entry_price, "the entry price")
    stop = _positive(stop_price, "the stop price")
    cost = _not_negative(round_trip_cost, "the round-trip cost")
    if stop == entry:
        raise ValueError("a stop lies away from the entry")
    if swing_price is not None:
        swing = _positive(swing_price, "the swing price")
        long_side = stop < entry
        if (long_side and stop >= swing) or (not long_side and stop <= swing):
            return RiskCode.STOP_TOO_TIGHT
""")
rep("""* ``stop_sanity``: ``RISK.STOP_TOO_TIGHT`` when ``d_stop < max(k_atr x ATR14 / P, k_cost x the
  round-trip cost)`` (``risk.inv.stop_min_atr_multiple``, ``risk.inv.stop_min_cost_multiple``).
""", """* ``stop_sanity``: ``RISK.STOP_TOO_TIGHT`` when ``d_stop < max(k_atr x ATR14 / P, k_cost x the
  round-trip cost)`` (``risk.inv.stop_min_atr_multiple``, ``risk.inv.stop_min_cost_multiple``), or
  when the stop is not beyond the recent swing level the plan gives (plan amendment 6: the stop is
  at least ``max(1.5 x ATR14, beyond the recent swing, 4 x round-trip cost)``; the ATR multiple's
  default is 1.5). Decision: a plan without a swing level skips that term only.
""")
p.write_bytes(t.encode("utf-8"))
