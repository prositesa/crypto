"""SB-SI1: write .cache/si-impl/SI1/mutations.json, every plan-listed SI1 mutation as exact edits.

Each mutation is one or more (old, new) replacements on one candidate file; every ``old`` must
occur exactly once in the candidate (checked here). ``plan`` quotes the mutation of si-design
SI1 it implements; ``tests`` are the files the runner runs (they must go RED).
Run: C:/Python314/python.exe -I build_mutations.py
"""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
TREE = CANDIDATE / "tree"
OUT = CANDIDATE.parent / "mutations.json"
G = "src/trader_safebox/guard/"
TESTS = ["tests/safebox/test_guard_rules.py", "tests/safebox/frozen/test_guard_properties.py"]

M: list[tuple[str, str, str, list[tuple[str, str]]]] = [
    ("M01", "losses rounded down", "money.py", [
        ("    return LOSS_CONTEXT.divide(Decimal(value.numerator), Decimal(value.denominator))",
         "    return EQUITY_CONTEXT.divide(Decimal(value.numerator), Decimal(value.denominator))")]),
    ("M02", "B instead of B+1", "accounting.py", [
        ('k = (whole(buffer_mult, "buffer_mult", 1) + 1) * nonnegative(d, "d")',
         'k = whole(buffer_mult, "buffer_mult", 1) * nonnegative(d, "d")')]),
    ("M03", "m = 0", "accounting.py", [
        ('math.floor((1 - k) / (k + positive(m_eff, "m_eff")))',
         'math.floor((1 - k) / (k + 0 * positive(m_eff, "m_eff")))')]),
    ("M04", "m_min used instead of MMR_t", "accounting.py", [
        ('value = max(unit_share(m_min, "m_min"), unit_share(mmr, "mmr") + unit_share(c_v, "c_v"))',
         'value = max(unit_share(m_min, "m_min"), unit_share(c_v, "c_v"))')]),
    ("M05", "tier-1 MMR used when the notional reaches tier 2", "accounting.py", [
        ("        if Fraction(tier.floor) <= size:", "        if Fraction(tier.floor) <= 0:")]),
    ("M06", "c_v dropped on OKX", "accounting.py", [
        ("CLOSE_FEE_VENUES: Final = frozenset({Venue.OKX, Venue.KRAKEN})",
         "CLOSE_FEE_VENUES: Final = frozenset({Venue.KRAKEN})")]),
    ("M07", "c_v omitted on KRAKEN", "accounting.py", [
        ("CLOSE_FEE_VENUES: Final = frozenset({Venue.OKX, Venue.KRAKEN})",
         "CLOSE_FEE_VENUES: Final = frozenset({Venue.OKX})")]),
    ("M08", "Kraken tiers on the quantity basis", "accounting.py", [
        ("    usd = qty * contract_size if contract_size is not None else qty * price",
         "    usd = qty * contract_size if contract_size is not None else qty")]),
    ("M09", "the (1 - (B+1)d) numerator dropped", "accounting.py", [
        ('math.floor((1 - k) / (k + positive(m_eff, "m_eff")))',
         'math.floor(1 / (k + positive(m_eff, "m_eff")))')]),
    ("M10", "the inverse-long line replaced by the linear-long per-side line", "accounting.py", [
        ('math.floor((1 - k) / (k + positive(m_eff, "m_eff")))',
         'math.floor(1 / (k * (1 - positive(m_eff, "m_eff")) + positive(m_eff, "m_eff")))')]),
    ("M11", "side applied after max(predicted, last)", "accounting.py", [
        ('return max(ZERO, sign * rational(predicted, "predicted"), sign * rational(last, "last"))',
         'return max(ZERO, sign * max(rational(predicted, "predicted"), rational(last, "last")))')]),
    ("M12", "min and max swapped for one side", "accounting.py", [
        ('return max(ZERO, sign * rational(predicted, "predicted"), sign * rational(last, "last"))',
         'return max(ZERO, min(sign * rational(predicted, "predicted"), sign * rational(last, "last"))) if side is Side.SHORT else max(ZERO, sign * rational(predicted, "predicted"), sign * rational(last, "last"))')]),
    ("M13", "E_kr := portfolioValue", "accounting.py", [
        ('min(rational(flex.collateral_value, "collateral"), rational(flex.margin_equity, "margin"))',
         'rational(flex.portfolio_value, "portfolio")')]),
    ("M14", "E_kr := portfolioValue + unrealizedFunding", "accounting.py", [
        ('min(rational(flex.collateral_value, "collateral"), rational(flex.margin_equity, "margin"))',
         'rational(flex.portfolio_value, "p") + rational(flex.unrealized_funding, "f")')]),
    ("M15", "E_kr := balanceValue", "accounting.py", [
        ('min(rational(flex.collateral_value, "collateral"), rational(flex.margin_equity, "margin"))',
         'rational(flex.balance_value, "balance")')]),
    ("M16", "E_kr := marginEquity alone", "accounting.py", [
        ('min(rational(flex.collateral_value, "collateral"), rational(flex.margin_equity, "margin"))',
         'rational(flex.margin_equity, "margin")')]),
    ("M17", "f_v(KRAKEN) = 0.0006", "rules.py", [
        ("    f_v[Venue.KRAKEN] = kraken_f_v(kraken_document)",
         '    f_v[Venue.KRAKEN] = Decimal("0.0006")')]),
    ("M18", "HWM fed from margin balance or E_mark (the per-pool margin balance, wallet + uPnL at the mark) while H_v uses E_v", "nav.py", [
        ("    return equity, ledger.read(equity)",
         "    return equity, ledger.read(down(sum((Fraction(p.margin_balance_usd) for p in pools), Fraction(0))))")]),
    ("M19", "the reset applied at the start step whatever the loss", "steps.py", [
        ("            k = min(ceiling, self._floor(ladder, lost, ceiling))", "            k = 0")]),
    ("M20", "a RESET_PENDING ladder raised by step.request", "steps.py", [
        ("            or entry.pending\n", "            or False\n")]),
    ("M21", "k recomputed upward", "steps.py", [
        ("            ceiling = entry.index if entry.pending else (entry.before_reset or 0)",
         "            ceiling = entry.before_reset or 0")]),
    ("M22", "B3 judged at the reset steps while a pre-reset position is open", "steps.py", [
        ("            if pre_reset_open and entry.before_reset is not None:", "            if False:")]),
    ("M23", "G9g: a pending entry not counted", "accounting.py", [
        ("    for entry in pending:\n        notional = nonnegative(entry.notional_usd, \"notional\")",
         "    for entry in pending[:0]:\n        notional = nonnegative(entry.notional_usd, \"notional\")")]),
    ("M24", "G9g: isolated margin replaced by W (the q P / L_g margin term dropped)", "accounting.py", [
        ("        total += notional / leverage + TWO * unit_share(entry.f_v, \"f_v\") * notional",
         "        total += 0 * notional / leverage + TWO * unit_share(entry.f_v, \"f_v\") * notional")]),
    ("M25", "G9g: the stale-venue term dropped", "rules.py", [
        ('        return nonnegative(venue.gap_snapshot_usd, "gap snapshot") + Fraction(',
         '        return 0 * nonnegative(venue.gap_snapshot_usd, "gap snapshot") + Fraction(')]),
    ("M26", "G9g: the flag read as OFF when it is absent", "rules.py", [
        ('    if not isinstance(guard, dict) or set(guard) != {"gap_budget"}:',
         '    if not isinstance(guard, dict):'),
        ('    if type(guard["gap_budget"]) is not bool:',
         '    if type(guard.get("gap_budget", False)) is not bool:'),
        ('        gap_budget_on=guard["gap_budget"],', '        gap_budget_on=guard.get("gap_budget", False),')]),
    ("M27", "K_p dropped from A_v", "accounting.py", [
        ('        total += nonnegative(pool.k_usd, "k")', '        total += 0 * nonnegative(pool.k_usd, "k")')]),
    ("M28", "K_p counted per position instead of once per pool", "rules.py", [
        ("                low=coin_pool_low(longs),\n                a=a,\n            )",
         "                low=coin_pool_low(longs),\n                a=a,\n            ) * len(longs)")]),
    ("M29", "an UNRESTORED no-snapshot venue's R_v kept in T", "rules.py", [
        ("            reference=ZERO,", '            reference=rational(venue.reference_usd, "R_v"),')]),
    ("M30", "G6F classified categorical", "rules.py", [
        ("    return None if w <= budget else GuardCode.FUNDING_RESERVE",
         "    return None if w <= budget else GuardCode.RISK_PER_TRADE")]),
    ("M31", "the total check of G9 skipped", "rules.py", [
        ("    if increment * own.factors.loss > _total_room(ctx, terms):", "    if False:")]),
    ("M32", "the inverse formula replaced by the linear one", "accounting.py", [
        ("    if leg.contract_size is None:\n        return size * (abs(price - stop)",
         "    if True:\n        return size * (abs(price - stop)")]),
    ("M33", "the inverse W converted again at the index", "accounting.py", [
        ("    return usd * (abs(price - stop) / min(price, stop) + TWO * fee + slip)",
         "    return usd * price / stop * (abs(price - stop) / min(price, stop) + TWO * fee + slip)")]),
    ("M34", "an ADD that does not sum its legs", "rules.py", [
        ("    return (old, new)", "    return (new,)")]),
    ("M35", "two steps up within 7 days", "steps.py", [
        ("            or (entry.last_up_ns is not None and now - entry.last_up_ns < self.specs.pace_ns)",
         "            or False")]),
    ("M36", "no ladder reset on a latch (the daily latch's reset scope dropped)", "latches.py", [
        ("Fired(kind=LatchKind.DAILY, venue=venue, reset=StopScope.VENUE, flatten=False)",
         "Fired(kind=LatchKind.DAILY, venue=venue, reset=StopScope.FAST, flatten=False)")]),
    ("M37", "a venue latch resets another venue's ladder", "steps.py", [
        ("            venues = [venue]",
         "            venues = sorted({key[0] for key in self.entries if isinstance(key[0], Venue)})")]),
    ("M38", "a GLOBAL-scope stop leaves a venue ladder unreset", "steps.py", [
        ("        elif scope is StopScope.EVERYWHERE:", "        elif False:")]),
    ("M39", "a risk-reducing request refused under a latch", "rules.py", [
        ("    weight, retry = _g18(ctx)",
         "    weight, retry = (_g11_latches(ctx), None) if _g11_latches(ctx) else _g18(ctx)")]),
    ("M40", "a SYSTEM-origin risk-increasing request allowed", "rules.py", [
        ("        or envelope.origin is GateOrigin.SYSTEM\n", "        or False\n")]),
    ("M41", "a stop on the profit side accepted", "rules.py", [
        ('    if looser or not on_loss_side(side, stop, positive(price, "price")):', "    if looser:")]),
    ("M42", "MARKET accepted", "rules.py", [
        ("        or request.order_type is not OrderType.LIMIT\n", "        or request.order_type is None\n")]),
    ("M43", "the canary cap ignored", "rules.py", [
        ("    if basis.canary_cap is not None:\n        caps.append(basis.canary_cap)",
         "    if False:\n        caps.append(basis.canary_cap)")]),
    ("M44", "the fast budget counting non-ARMING positions", "accounting.py", [
        ("for item in held if item.arming", "for item in held")]),
    ("M45", "the per-venue fast check removed", "rules.py", [
        ("    if own.fast + w > fast_step * own.day_start:", "    if False:")]),
    ("M46", "gross loss used instead of net", "accounting.py", [
        ('        - nonnegative(day.fees_usd, "fees")\n', "")]),
    ("M47", "an HWM that is not net of flows (USD instead of NAV units)", "nav.py", [
        ("        return NavLedger(units=up(units), hwm_nav=self.hwm_nav)",
         '        return NavLedger(units=self.units, hwm_nav=up((Fraction(self.hwm_equity()) + rational(amount, "flow")) / Fraction(self.units)))')]),
    ("M48", "B3 closes whole positions instead of trimming", "accounting.py", [
        ("        chosen = held if cut is None else cut", "        chosen = held")]),
    ("M49", "a partial-quantity stop credited", "cover.py", [
        ("        total += Fraction(order.quantity)", "        return None")]),
    ("M50", "a STOP-limit stop counted as cover", "cover.py", [
        ("        and order.execution is StopExecution.MARKET\n", "        and True\n")]),
    ("M51", "a trailing stop counted as cover", "cover.py", [
        ("        and order.kind is StopKind.STOP\n", "        and True\n")]),
    ("M52", "a priceProtect stop counted as cover", "cover.py", [
        ("        and not order.price_protect\n", "        and True\n")]),
    ("M53", "A_v credits a stop tighter than S*_pos without whole cover", "cover.py", [
        ("        if tighter and has_whole_cover(position, down(price), stops):", "        if tighter:")]),
    ("M54", "stopLoss \"0\" on a short classed as tightening", "cover.py", [
        ("    return order.trigger is None or order.trigger == 0", "    return order.trigger is None")]),
    ("M55", "a cancel of a non-only stop classed reducing without a cover check", "rules.py", [
        ('    (G14 (3))."""\n    if holding is None or not _is_cover_order(holding, request.target):',
         '    (G14 (3))."""\n    if True:')]),
    ("M56", "unrealised profit netted against another position's stop loss", "accounting.py", [
        ("        total += max(ZERO, losses[pool.pool_id] + min(ZERO, unrealized))",
         "        total += max(ZERO, losses[pool.pool_id] + unrealized)")]),
    ("M57", "F_next dropped from A_v", "accounting.py", [
        ('            total += nonnegative(item.f_next_usd, "f_next")',
         '            total += 0 * nonnegative(item.f_next_usd, "f_next")')]),
    ("M58", "a check run against the current view used for classification", "rules.py", [
        ("    cited = _cited_basis(ctx)", "    cited = _live_basis(ctx)")]),
    ("M59", "an unknown hash classed as race", "rules.py", [
        ("        or ctx.cited is None\n    )", "    )"),
        ("    if envelope is None or cited is None or ctx.effect is GateEffect.RISK_REDUCING:\n        return False",
         "    if envelope is None or ctx.effect is GateEffect.RISK_REDUCING:\n        return False\n    if cited is None:\n        return True")]),
    ("M60", "G12 band applied two-sided", "rules.py", [
        ("        return price <= bound\n",
         "        return price <= bound and price >= _ceil_tick(mark * (1 - cap - tol), tick)\n")]),
    ("M61", "G12 the mark bound dropped", "rules.py", [
        ("            _floor_tick(mark * (1 + cap + tol + sp), tick),",
         "            _floor_tick(reference * (1 + cap + tol), tick),")]),
    ("M62", "G12 a stale best ask used", "rules.py", [
        ("    if price is None or age is None or age > BOOK_MAX_AGE_MS:", "    if price is None or age is None:")]),
    ("M63", "stale E paired with live-mark A", "rules.py", [
        ("    if venue.fresh:\n        pairs = ", "    if venue.fresh or venue.snapshot is not None:\n        pairs = ")]),
    ("M64", "one stale venue blocking another", "rules.py", [
        ("    if not venue.fresh:\n        return GuardCode.VIEW_STALE",
         "    if not all(v.fresh for v in ctx.view.venues.values()):\n        return GuardCode.VIEW_STALE")]),
    ("M65", "an estimate tripping the total latch", "latches.py", [
        ("        if every_venue_fresh and not any(c.estimated for c in conditions.values()):",
         "        if True:")]),
    ("M66", "a ladder reset that leaves the risk-per-trade ladder (VENUE scope) untouched", "steps.py", [
        ("            changes[per_trade] = _started(self._entry(*per_trade), now_ns)\n",
         "            changes[per_trade] = self._entry(*per_trade)\n")]),
    ("M67", "the protection floor (G14 (5)) not enforced", "cover.py", [
        ("    return late and not has_whole_cover(position, position.s_star)", "    return False")]),
    ("M68", "a FOREIGN leverage change treated as sbox's own (ENVELOPE_MISMATCH)", "rules.py", [
        ("    if held.source is LeverageSource.FOREIGN:\n        return GuardCode.LEVERAGE_CHANGED\n",
         "")]),
    ("M69", "B4 measured against the declared S instead of S*_pos (QR2-07)", "cover.py", [
        ("    entry, star = Fraction(position.entry), Fraction(position.s_star)\n    distance = sign",
         "    entry, star = Fraction(position.entry), Fraction(position.declared_stop)\n    distance = sign")]),
    ("M70", "B4's S' rounded away from the entry (the plan: toward the entry)", "cover.py", [
        ("    price = (math.ceil(ticks) if position.side is Side.LONG else math.floor(ticks)) * step",
         "    price = (math.floor(ticks) if position.side is Side.LONG else math.ceil(ticks)) * step")]),
    ("M71", "B4 places S' although it is not tighter than S*_pos", "cover.py", [
        ("    if price == star or not at_or_tighter(position.side, price, star):\n        return None\n",
         "")]),
    ("M72", "B4's S' at abs(entry - LP) / B instead of / (B + 1)", "cover.py", [
        ("    gap = abs(entry - positive(liquidation_price, \"liquidation_price\")) / (b + 1)",
         "    gap = abs(entry - positive(liquidation_price, \"liquidation_price\")) / b")]),
]


def main() -> int:
    rows = []
    for ident, plan, name, edits in M:
        path = TREE / G / name
        text = path.read_text(encoding="utf-8")
        for old, _new in edits:
            count = text.count(old)
            assert count == 1, f"{ident}: {count} matches of {old[:60]!r}"
        rows.append({
            "id": ident,
            "plan": plan,
            "path": f"{G}{name}",
            "preimage_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "edits": [{"old": old, "new": new} for old, new in edits],
            "tests": TESTS,
        })
    OUT.write_bytes((json.dumps({"task": "SB-SI1", "mutations": rows}, indent=1) + "\n").encode())
    print(len(rows), "mutations written to", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
