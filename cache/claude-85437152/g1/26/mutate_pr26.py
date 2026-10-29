"""Mutation run for PR #26 (portal_view.py, guard_view.py) on a scratch src copy.

Usage: python mutate_pr26.py <worktree> <evidence_dir>
Each mutant is applied to <worktree>/.tmp-mut/src/trader_domain/<file>, the PR's two test
files run with PYTHONPATH pointing at that scratch copy, and the scratch file is restored
byte-exact (sha256 checked) before the next mutant.
"""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

PV = "portal_view.py"
GV = "guard_view.py"

MUTANTS: list[tuple[str, str, list[tuple[str, str]], str]] = [
    ("M01", PV, [("    if number < 0:\n", "    if number <= 0:\n")],
     "_not_negative refuses zero (zero commission/slippage/maint margin)"),
    ("M02", PV, [("    context = Context(prec=precision, rounding=ROUND_HALF_EVEN)\n    return context.divide",
                  "    context = Context(prec=precision, rounding=ROUND_DOWN)\n    return context.divide"),
                 ("from decimal import ROUND_HALF_EVEN, Context, Decimal",
                  "from decimal import ROUND_DOWN, ROUND_HALF_EVEN, Context, Decimal")],
     "_decimal rounds ROUND_DOWN instead of ROUND_HALF_EVEN"),
    ("M03", PV, [("CALCULATION_PRECISION: Final = 80\n", "CALCULATION_PRECISION: Final = 72\n")],
     "CALCULATION_PRECISION 80 -> 72"),
    ("M04", PV, [('    mark_price = _positive(mark, "mark")\n    return _decimal(quantity',
                  '    mark_price = Fraction(_finite(mark, "mark"))\n    return _decimal(quantity')],
     "upnl_linear drops the mark > 0 guard"),
    ("M05", PV, [('    size = _positive(contract_size, "contract_size")\n',
                  '    size = Fraction(_finite(contract_size, "contract_size"))\n')],
     "upnl_inverse drops the contract_size > 0 guard"),
    ("M06", PV, [('        _finite(self.funding, "funding")\n', "")],
     "NetPnl drops the funding native-finite check"),
    ("M07", PV, [("            + Fraction(self.funding)\n", "            - Fraction(self.funding)\n")],
     "NetPnl.net subtracts funding (sign flip)"),
    ("M08", PV, [("    if age_ms < 0:\n", "    if age_ms <= 0:\n")],
     "age exactly 0 classified FUTURE (not current)"),
    ("M09", PV, [("    if age_ms >= stale_ms:\n", "    if age_ms > stale_ms:\n")],
     "staleness starts after stale_ms instead of at it"),
    ("M10", PV, [("            or not self.text.isprintable()\n", "")],
     "FormattedNumber drops the printable check"),
    ("M11", PV, [("    rounded = Context(prec=precision, rounding=ROUND_HALF_EVEN).quantize",
                  "    rounded = Context(prec=precision, rounding=ROUND_HALF_UP).quantize"),
                 ("from decimal import ROUND_HALF_EVEN, Context, Decimal",
                  "from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal")],
     "fmt_signed rounds ROUND_HALF_UP"),
    ("M12", PV, [("    precision = max(CALCULATION_PRECISION, len(digits.digits) + decimals + abs(exponent))\n",
                  "    precision = CALCULATION_PRECISION\n")],
     "fmt_signed drops the precision widening for long values"),
    ("M13", GV, [("            self.stop_price is None\n            or self.verified_at_utc_ns is None\n",
                  "            self.verified_at_utc_ns is None\n")],
     "VERIFIED no longer requires a stop price"),
    ("M14", GV, [("            or self.exchange_order_id is None\n        ):\n", "        ):\n")],
     "VERIFIED no longer requires an exchange order id"),
    ("M15", GV, [("            or self.stop_price is not None\n", "")],
     "MISSING may claim a stop price"),
    ("M16", GV, [("        expected = max(verified, default=None)\n",
                  "        expected = min(verified, default=None)\n")],
     "last_protect_verified_ns must equal the EARLIEST verification"),
    ("M17", GV, [("        if type(self.state) is not ProtectionState:\n"
                  '            raise TypeError("a native protection state is required")\n', "")],
     "ProtectionView drops the native state type check"),
    ("M18", GV, [("    if verified_at_ns // _NS_PER_MS > as_of_ms:\n",
                  "    if verified_at_ns // _NS_PER_MS >= as_of_ms:\n")],
     "verification in the same ms as the fact is refused"),
    ("M19", GV, [("        if any(row.as_of_ms > self.as_of_ms for row in self.rows):\n",
                  "        if any(row.as_of_ms >= self.as_of_ms for row in self.rows):\n")],
     "row with as_of_ms equal to the view is refused"),
    ("M20", GV, [("        for price in self.take_profit_prices:\n"
                  '            _positive_decimal(price, "take_profit_price")\n', "")],
     "take-profit prices are no longer validated"),
]

TESTS = os.environ.get(
    "MUT_TESTS", "tests/unit/domain/test_portal_view.py tests/unit/domain/test_guard_view.py"
).split()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    worktree = Path(sys.argv[1])
    evidence = Path(sys.argv[2])
    evidence.mkdir(parents=True, exist_ok=True)
    scratch = worktree / ".tmp-mut" / "src" / "trader_domain"
    pristine = {name: (worktree / "src" / "trader_domain" / name).read_bytes() for name in (PV, GV)}
    for name, data in pristine.items():
        assert (scratch / name).read_bytes() == data, f"scratch {name} differs before start"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(worktree / ".tmp-mut" / "src")
    env["HYPOTHESIS_PROFILE"] = "ci"
    python = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
    results = []
    only = set(sys.argv[3:])
    for ident, name, edits, what in MUTANTS:
        if only and ident not in only:
            continue
        text = pristine[name].decode("utf-8")
        for old, new in edits:
            count = text.count(old)
            assert count == 1, f"{ident}: pattern occurs {count} times"
            text = text.replace(old, new)
        target = scratch / name
        target.write_bytes(text.encode("utf-8"))
        proc = subprocess.run(
            [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS],
            cwd=worktree, env=env, capture_output=True, text=True, check=False,
        )
        target.write_bytes(pristine[name])
        assert sha(target.read_bytes()) == sha(pristine[name]), f"{ident}: restore failed"
        killed = proc.returncode != 0
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-25:]
        (evidence / f"{ident}.log").write_text(
            f"{ident} {name}: {what}\nedits: {json.dumps(edits)}\nexit={proc.returncode}\n\n"
            + (proc.stdout + proc.stderr),
            encoding="utf-8",
        )
        results.append({"id": ident, "file": name, "what": what, "killed": killed,
                        "exit": proc.returncode, "summary": tail[-1] if tail else ""})
        print(f"{ident} {'KILLED ' if killed else 'SURVIVED'} exit={proc.returncode} {what} | {tail[-1] if tail else ''}")
    for name, data in pristine.items():
        assert (scratch / name).read_bytes() == data
        assert (worktree / "src" / "trader_domain" / name).read_bytes() == data
    (evidence / "summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
