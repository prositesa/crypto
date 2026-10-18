"""Reviewer mutation driver (A-math). Mutates ONLY the review copy under work/, one edit at a time,
runs the named risk tests through linux_gate pytest leg B, restores the file and checks its hash."""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
SRC = WORK / "src" / "trader_domain"
PY = "C:/Python314/python.exe"
TESTS = [
    "tests/unit/risk/test_risk_math_golden.py",
    "--deselect=tests/unit/risk/test_risk_math_properties.py::test_p6_the_estimate_is_the_one_consistent_root_of_a_multi_tier_table", "--deselect=tests/unit/risk/test_risk_math_properties.py::test_cv02_the_cvar_bisection_is_maximal_within_one_step", "tests/unit/risk/test_risk_math_properties.py",
    "tests/unit/risk/test_stats.py",
    "tests/unit/risk/test_sizing.py",
    "tests/unit/risk/test_book.py",
    "tests/unit/risk/test_portfolio_correlation.py",
    "tests/integration/risk",
]
M = [
    # risk_money
    ("risk_money.py", "denominator = quantity * (1 - sign * mmr)", "denominator = quantity * (1 + sign * mmr)"),
    ("risk_money.py", "if Fraction(tier.floor) <= size < Fraction(tier.cap):", "if Fraction(tier.floor) <= size <= Fraction(tier.cap):"),
    ("risk_money.py", "_snap(root, tick, ROUND_CEILING if sign > 0 else ROUND_FLOOR)", "_snap(root, tick, ROUND_FLOOR if sign > 0 else ROUND_CEILING)"),
    ("risk_money.py", 'MARKET_PRICE_FACTOR: Final = Decimal("1.0015")', 'MARKET_PRICE_FACTOR: Final = Decimal("1.0005")'),
    ("risk_money.py", "return _exact_decimal(limit if sign > 0 else max(market_guess, mark, limit))", "return _exact_decimal(limit if sign > 0 else max(mark, limit))"),
    ("risk_money.py", "margin = size * cs / (lever * min(assumed, mark))", "margin = size * cs / (lever * max(assumed, mark))"),
    ("risk_money.py", "adverse_funding = max(_ZERO, sign * Fraction(costs.funding_rate))", "adverse_funding = max(_ZERO, -sign * Fraction(costs.funding_rate))"),
    ("risk_money.py", "exit_price = stop - sign * Fraction(costs.slippage_k) * slippage", "exit_price = stop + sign * Fraction(costs.slippage_k) * slippage"),
    ("risk_money.py", "return (end - following) // interval + 1", "return (end - following) // interval"),
    ("risk_money.py", "return _up(notional * _any_sign(rate, \"the fee rate\"))", "return _snap(notional * _any_sign(rate, \"the fee rate\"), MONEY_QUANTUM, ROUND_FLOOR)"),
    ("risk_money.py", "return _snap(usd / _positive(price, \"the price\"), MONEY_QUANTUM, ROUND_FLOOR)", "return _snap(usd / _positive(price, \"the price\"), MONEY_QUANTUM, ROUND_CEILING)"),
    ("risk_money.py", "return _significant(mean, ROUND_CEILING if sign > 0 else ROUND_FLOOR)", "return _significant(mean, ROUND_FLOOR if sign > 0 else ROUND_CEILING)"),
    ("risk_money.py", "found = 0 if _moves_with_price(table.basis, inverse=inverse) else index", "found = index"),
    ("risk_money.py", "+ max(_ZERO, Fraction(costs.exit_fee_rate)) * exit_price", "+ max(_ZERO, Fraction(costs.exit_fee_rate)) * entry"),
    # risk_stats
    ("risk_stats.py", "return math.ceil(window * (1 - Fraction(alpha)))", "return math.floor(window * (1 - Fraction(alpha)))"),
    ("risk_stats.py", "key=lambda t: (-losses[t], scenarios.days[t]))[:k]", "key=lambda t: (losses[t], scenarios.days[t]))[:k]"),
    ("risk_stats.py", "moves[item.bars_1d[index].open_time_ms] = max(SCENARIO_FLOOR, quantize_ratio(z * scale))", "moves[item.bars_1d[index].open_time_ms] = quantize_ratio(z * scale)"),
    ("risk_stats.py", "move = 1 - Fraction(later.low) / previous", "move = 1 - Fraction(later.close) / previous"),
    ("risk_stats.py", "return _money_up(min(notional * move, notional / leverage) + fees)", "return _money_up(max(notional * move, notional / leverage) + fees)"),
    ("risk_stats.py", "measured.append(quantize_ratio(abs(rho)))", "measured.append(quantize_ratio(max(rho, 0.0)))"),
    ("risk_stats.py", "    if missing:\n        measured.append(fallback)", "    if missing and not measured:\n        measured.append(fallback)"),
    ("risk_stats.py", "scaled = {c: abs(v) * Fraction(scenarios.sigmas[c]) for c, v in exposures.items() if v}", "scaled = {c: v * Fraction(scenarios.sigmas[c]) for c, v in exposures.items() if v}"),
    ("risk_stats.py", 'BISECTION_STEPS: Final = 40', 'BISECTION_STEPS: Final = 12'),
    ("risk_stats.py", "sigma_now=max(measured, floor),", "sigma_now=measured if measured > 0 else floor,"),
    ("risk_stats.py", "raw.append((len(own) * ratio + shrinkage) / (len(own) + shrinkage))", "raw.append(ratio)"),
    ("risk_stats.py", "z = returns[index - 1] / max(math.sqrt(known), lowest)", "z = returns[index - 1] / math.sqrt(known)"),
    # risk_sizing
    ("risk_sizing.py", "return z + (z**3 + z) / (4 * (count - 1))", "return z + (z**3 + z) / (4 * count)"),
    ("risk_sizing.py", "return Fraction(_SQRT_CONTEXT.next_plus(_SQRT_CONTEXT.sqrt(ratio)))", "return Fraction(_SQRT_CONTEXT.next_minus(_SQRT_CONTEXT.sqrt(ratio)))"),
    ("risk_sizing.py", "        and at_closed_equity_high is True\n", ""),
    ("risk_sizing.py", "        for window in (results, recent)\n", "        for window in (results,)\n"),
    ("risk_sizing.py", "    if depth <= start:\n        return Decimal(1)", "    if depth < start:\n        return Decimal(1)"),
    ("risk_sizing.py", "if loss >= Fraction(method.brake_day_trigger_share) * limit:", "if loss > Fraction(method.brake_day_trigger_share) * limit:"),
    ("risk_sizing.py", "if count >= method.brake_streak_losses:", "if count > method.brake_streak_losses:"),
    ("risk_sizing.py", "(Fraction(limits.min_liq_buffer_ratio) + 1) * distance,", "Fraction(limits.min_liq_buffer_ratio) * distance,"),
    ("risk_sizing.py", "lowest = max(lowest, math.ceil(notional / stress_room))", "lowest = max(lowest, math.floor(notional / stress_room))"),
    ("risk_sizing.py", "share = min(move, Fraction(1, lever)) if case.margin_type is MarginType.ISOLATED else move", "share = move"),
    ("risk_sizing.py", "return distance is not None and distance >= Fraction(case.requirement)", "return distance is not None and distance > Fraction(case.requirement)"),
    ("risk_sizing.py", "    return _on_grid(margin / lever, MONEY_QUANTUM)", "    return _exact_or_up(margin / lever)"),
    ("risk_sizing.py", "if abs(entry - stop) / entry < max(noise, costs):", "if abs(entry - stop) / entry <= max(noise, costs):"),
    ("risk_sizing.py", "elif now - outcome.closed_utc_ns < window:", "elif now - outcome.closed_utc_ns <= window:"),
    ("risk_sizing.py", "return sign * (mark - entry) < 0", "return sign * (mark - entry) <= 0"),
    ("risk_sizing.py", "return max(_ratio_down(ratio), _exact(lowest))", "return _ratio_down(ratio)"),
    ("risk_sizing.py", "top = min([*caps, tier.max_leverage, MAX_LEVERAGE_REQUEST])", "top = min([*caps, MAX_LEVERAGE_REQUEST])"),
    ("risk_sizing.py", "    if lowest is not None and held is not None:\n        lowest = max(lowest, held)", "    pass"),
    # risk_book
    ("risk_book.py", "return min(pool.wallet_balance, pool.margin_balance)", "return pool.margin_balance"),
    ("risk_book.py", "coins += _sign(position.direction) * size / Fraction(position.entry_price)", "coins -= _sign(position.direction) * size / Fraction(position.entry_price)"),
    ("risk_book.py", "if entry.quantity > item.quantity:", "if entry.quantity < item.quantity:"),
    ("risk_book.py", "room = limit + abs(Fraction(net)) if against else limit - abs(Fraction(net))", "room = limit - abs(Fraction(net)) if against else limit + abs(Fraction(net))"),
    ("risk_book.py", "after = count if key in metrics.counted else count + 1", "after = count"),
    ("risk_book.py", "return coins * move + taker * coins * level", "return coins * move + taker * coins * reference"),
    ("risk_book.py", "    if move <= 0:\n        return None", "    if move < 0:\n        return None"),
    ("risk_book.py", "return min(value, _down(cap))", "return value"),
    ("risk_book.py", "        delta = size * _coin_price(inputs, spec.margin_asset, terms) / price\n", "        delta = size\n"),
    ("risk_book.py", "or (price.as_of_utc_ns == held.as_of_utc_ns and price.index_price < held.index_price)", "or (price.as_of_utc_ns == held.as_of_utc_ns and price.index_price > held.index_price)"),
    ("risk_book.py", "return account.reconciled and 0 <= now_utc_ns - account.as_of_utc_ns <= max_age_ns", "return account.reconciled and 0 <= now_utc_ns - account.as_of_utc_ns < max_age_ns"),
    ("risk_book.py", "        if row.family is not None:\n            by_family", "        if True:\n            by_family"),
    ("risk_book.py", "open_risk=_total(row.risk for row in book),", "open_risk=_total(row.risk for row in rows),"),
    ("risk_book.py", "count = math.floor(room / Fraction(unit_use) / Fraction(step)) if room > 0 else 0", "count = math.ceil(room / Fraction(unit_use) / Fraction(step)) if room > 0 else 0"),
    ("risk_book.py", "+ Fraction(candidate.entry_fee_rate) * abs(Fraction(unit.notional))", "+ 0"),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(label: str) -> tuple[bool, list[str]]:
    cmd = [PY, "-I", str(WORK / "scripts" / "linux_gate.py"), "pytest", "--leg", "B", "--label", label, "--", *TESTS, "-q", "-x", "-p", "no:cacheprovider"]
    done = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = done.stdout + done.stderr
    failed = re.findall(r"  - failed: (\S+)", out)
    green = "GREEN " in out
    return green, failed


def main() -> None:
    only = {int(a) for a in sys.argv[1:]}
    results = []
    for index, (name, old, new) in enumerate(M, start=1):
        if only and index not in only:
            continue
        path = SRC / name
        original = path.read_bytes()
        before = sha(path)
        text = original.decode("utf-8")
        hits = text.count(old)
        if hits != 1:
            results.append({"id": index, "file": name, "edit": old[:80], "status": f"NOT-APPLIED ({hits} hits)"})
            print(results[-1], flush=True)
            continue
        try:
            path.write_bytes(text.replace(old, new).encode("utf-8"))
            green, failed = run(f"A-math-m{index}")
        finally:
            path.write_bytes(original)
            assert sha(path) == before
        status = "SURVIVED" if green else "KILLED"
        results.append({"id": index, "file": name, "edit": old.strip()[:90] + " -> " + new.strip()[:90], "status": status, "killer": failed[:1]})
        print(json.dumps(results[-1]), flush=True)
    (HERE / "mutations3.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
