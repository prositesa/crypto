"""Build .cache/p4-impl/AMFIX/mutations.json: the A-mutation survivors (exact old/new text of the
reviewer's table) plus mutants of this fix's own code."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".cache" / "review-p4" / "A-mutation"))
from mutants import MUTANTS  # noqa: E402

R = "tests/unit/risk/"
FILES = {
    "R2": [R + "test_limit_set.py"],
    "R4": [R + "test_risk_math_golden.py", R + "test_risk_math_properties.py"],
    "R5": [R + "test_stats.py", R + "test_risk_math_properties.py"],
    "R6": [R + "test_sizing.py", R + "test_risk_math_properties.py"],
    "R7": [R + "test_book.py", R + "test_portfolio_correlation.py"],
}
SURVIVORS = [
    "R2-2", "R5-3", "R5-8", "R5-13", "R5-14", "R5-15", "R5-17", "R5-18",
    "R6-4", "R6-19", "R6-20", "R6-21", "R6-23", "R6-26", "R6-28",
    "R7-1", "R7-2", "R7-11", "R7-17", "R7-20", "R7-26", "R7-27",
]
rows = {row[0]: row for row in MUTANTS}
table = []
for mid in SURVIVORS:
    _, task, path, old, new, edit, _ = rows[mid]
    table.append({"id": mid, "edit": edit, "path": path, "old": old, "new": new,
                  "tests": [*FILES[task], "-x", "-q", "-p", "no:cacheprovider"]})

S = "src/trader_domain/risk_stats.py"
M = "src/trader_domain/risk_money.py"
Z = "src/trader_domain/risk_sizing.py"
B = "src/trader_domain/risk_book.py"
OWN = [
    ("R5-12a", "R5", S, "        z = returns[index - 1] / math.sqrt(known)\n",
     "        z = returns[index - 1] / max(math.sqrt(known), 0.005)\n",
     "FHS z: the crypto floor put back on the denominator (A-MUT-12, F4)"),
    ("R5-12b", "R5", S, "        if known <= 0:\n            raise _failure(f\"the 1d EWMA sigma of {item.coin} is zero: no z\")\n", "",
     "FHS z: a zero sigma_(t-1) not caught (raw ZeroDivisionError)"),
    ("FX-p6", "R4", M, "            index = last\n            continue\n", "            return _failure(iteration, index)\n",
     "liquidation: a root beyond the last cap fails without trying the last tier (A-MUT-00)"),
    ("FX-cv02", "R5", S, "    if (steps + 1) * step <= upper and fits((steps + 1) * step):\n        steps += 1\n", "",
     "max_add_under_cvar: no step up after the bisection (A-MUT-00)"),
    ("FX-F3", "R4", M, "    return _up(cs * abs(entry - exit_price) / entry + cs * (carry + exit_fee))",
     "    return _up(cs * (abs(entry - exit_price) + carry * entry + exit_fee * exit_price) / entry)",
     "inverse loss per unit: the exit fee at the exit price again (F3)"),
    ("FX-F1a", "R6", Z, "        if (long_side and stop >= swing) or (not long_side and stop <= swing):\n",
     "        if (long_side and stop > swing) or (not long_side and stop < swing):\n",
     "stop sanity: a stop exactly at the swing accepted (F1)"),
    ("FX-F1b", "R6", "src/trader/config/keys.py", '        "risk.inv.stop_min_atr_multiple",\n        default="1.5",',
     '        "risk.inv.stop_min_atr_multiple",\n        default="0.5",', "ATR multiple back to 0.5 (F1)"),
    ("FX-F2a", "R6", Z, " or sign * (mark - held) < 0 or", " or",
     "RK-55: a losing held position not refused (F2)"),
    ("FX-F2b", "R6", Z, " or sign * (add_price - held) < 0", "",
     "RK-55: an add below the held entry not refused (F2)"),
    ("FX-F6a", "R7", B, "            Fraction(limits.max_stress_loss_fraction) * equity,\n            candidate.unit_stress_bound,\n",
     "            Fraction(limits.max_stress_loss_fraction) * equity,\n            unit.stress,\n",
     "total stress cap at the caller's leverage again (F6)"),
    ("FX-F6b", "R7", B, "            leverage=1,\n            contract_size=spec.contract_size if inverse else None,\n",
     "            leverage=5,\n            contract_size=spec.contract_size if inverse else None,\n",
     "pool cost at leverage 5 instead of 1 (F6)"),
    ("FX-F5", "R7", B, "    fee = fee_rate * _size_usd(spec, Fraction(1), Fraction(price))\n",
     "    fee = Fraction(0) * fee_rate\n", "pool cost without the entry fee (F5)"),
]
for mid, task, path, old, new, edit in OWN:
    table.append({"id": mid, "edit": edit, "path": path, "old": old, "new": new,
                  "tests": [*FILES[task], "-x", "-q", "-p", "no:cacheprovider"]})
for row in table:
    text = (ROOT / row["path"]).read_text(encoding="utf-8")
    if text.count(row["old"]) != 1:
        print("BAD", row["id"], text.count(row["old"]))
(ROOT / ".cache/p4-impl/AMFIX/mutations.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
print(len(table), "mutations")
