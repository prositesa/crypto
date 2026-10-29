"""Mutation re-check of the PR #26 fix: each mutant runs on a scratch copy of src/trader_domain.

Usage: python mutate_fix26.py <worktree> <scratch_dir> <evidence_dir>
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

PV = "portal_view.py"
GV = "guard_view.py"

MUTANTS: list[tuple[str, str, list[tuple[str, str]], str]] = [
    ("M01", PV, [("    if number < 0:\n", "    if number <= 0:\n")], "_not_negative refuses zero"),
    ("M02", PV, [
        ("    context = Context(prec=precision, rounding=ROUND_HALF_EVEN)\n    return context.divide",
         "    context = Context(prec=precision, rounding=ROUND_DOWN)\n    return context.divide"),
        ("from decimal import ROUND_HALF_EVEN, Context, Decimal",
         "from decimal import ROUND_DOWN, ROUND_HALF_EVEN, Context, Decimal")],
     "_decimal rounds ROUND_DOWN"),
    ("M03", PV, [("CALCULATION_PRECISION: Final = 80\n", "CALCULATION_PRECISION: Final = 72\n")],
     "precision 80 -> 72"),
    ("M04", PV, [('    mark_price = _positive(mark, "mark")\n    return _decimal(quantity',
                  '    mark_price = Fraction(_finite(mark, "mark"))\n    return _decimal(quantity')],
     "linear drops the mark > 0 guard"),
    ("M04e", PV, [('    entry_price = _positive(entry, "entry")\n    mark_price = _positive(mark, "mark")\n    return _decimal(quantity',
                   '    entry_price = Fraction(_finite(entry, "entry"))\n    mark_price = _positive(mark, "mark")\n    return _decimal(quantity')],
     "linear drops the entry > 0 guard"),
    ("M05", PV, [('    size = _positive(contract_size, "contract_size")\n',
                  '    size = Fraction(_finite(contract_size, "contract_size"))\n')],
     "inverse drops the contract_size > 0 guard"),
    ("M05e", PV, [('    entry_price = _positive(entry, "entry")\n    mark_price = _positive(mark, "mark")\n    return _decimal(count',
                   '    entry_price = Fraction(_finite(entry, "entry"))\n    mark_price = _positive(mark, "mark")\n    return _decimal(count')],
     "inverse drops the entry > 0 guard"),
    ("M05m", PV, [('    mark_price = _positive(mark, "mark")\n    return _decimal(count',
                   '    mark_price = Fraction(_finite(mark, "mark"))\n    return _decimal(count')],
     "inverse drops the mark > 0 guard"),
    ("M06", PV, [('        _finite(self.funding, "funding")\n', "")], "NetPnl drops funding check"),
    ("M06g", PV, [('        _finite(self.gross, "gross")\n', "")], "NetPnl drops gross check"),
    ("M07", PV, [("            + Fraction(self.funding)\n", "            - Fraction(self.funding)\n")],
     "funding sign flip"),
    ("M08", PV, [("    if age_ms < 0:\n", "    if age_ms <= 0:\n")], "age 0 is FUTURE"),
    ("M09", PV, [("    if age_ms >= stale_ms:\n", "    if age_ms > stale_ms:\n")], "stale after"),
    ("M10", PV, [("            or not self.text.isprintable()\n", "")], "drops printable check"),
    ("M11", PV, [
        ("    rounded = Context(prec=precision, rounding=ROUND_HALF_EVEN).quantize",
         "    rounded = Context(prec=precision, rounding=ROUND_HALF_UP).quantize"),
        ("from decimal import ROUND_HALF_EVEN, Context, Decimal",
         "from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal")],
     "fmt_signed HALF_UP"),
    ("M12", PV, [("    precision = max(CALCULATION_PRECISION, len(digits.digits) + decimals + abs(exponent))\n",
                  "    precision = CALCULATION_PRECISION\n")], "fmt_signed no widening"),
    ("U01", PV, [('            coins = Fraction(_finite(qty, "qty")) * _positive(contract_value, "contract_value")\n',
                  '            coins = Fraction(_finite(qty, "qty"))\n')],
     "CONTRACT_LINEAR ignores contract_value"),
    ("U02", PV, [('            if contract_value is None:\n                raise ValueError("a CONTRACT_LINEAR quantity requires contract_value")\n', "")],
     "CONTRACT_LINEAR missing value not refused"),
    ("U03", PV, [('            if contract_size is None:\n                raise ValueError("a CONTRACT_INVERSE quantity requires contract_size")\n', "")],
     "CONTRACT_INVERSE missing size not refused"),
    ("U04", PV, [('            _no_size(contract_value, "contract_value", unit)\n            return UnrealizedPnl(upnl_linear',
                  '            return UnrealizedPnl(upnl_linear')],
     "BASE accepts a stray contract_value"),
    ("U05", PV, [('            return UnrealizedPnl(amount, PnlDenomination.COIN)\n',
                  '            return UnrealizedPnl(amount, PnlDenomination.QUOTE)\n')],
     "inverse PnL labelled QUOTE"),
    ("U06", PV, [('    if type(value) is not QuantityUnit:\n        raise TypeError("a native QuantityUnit is required")\n', "")],
     "unit type check dropped"),
    ("U07", PV, [('            _no_size(contract_size, "contract_size", unit)\n            if contract_value is None:',
                  '            if contract_value is None:')],
     "CONTRACT_LINEAR accepts a stray contract_size"),
    ("U08", PV, [('            _no_size(contract_value, "contract_value", unit)\n            if contract_size is None:',
                  '            if contract_size is None:')],
     "CONTRACT_INVERSE accepts a stray contract_value"),
    ("U09", PV, [('        if type(self.denomination) is not PnlDenomination:\n            raise TypeError("a native PnlDenomination is required")\n', "")],
     "UnrealizedPnl denomination type check dropped"),
    ("G13", GV, [("if self.state is ProtectionState.VERIFIED and not (has_stop and all_verified):",
                  "if self.state is ProtectionState.VERIFIED and not all_verified:")],
     "VERIFIED no longer needs a stop"),
    ("G14", GV, [("if self.state is ProtectionState.VERIFIED and not (has_stop and all_verified):",
                  "if self.state is ProtectionState.VERIFIED and not has_stop:")],
     "VERIFIED no longer needs every order verified"),
    ("G14b", GV, [('        _text(self.exchange_order_id, "exchange_order_id", required=True)\n', "")],
     "a leg no longer needs an order id"),
    ("G15", GV, [("(self.reason is None or has_stop)", "(self.reason is None)")],
     "MISSING may hold a stop"),
    ("G15b", GV, [("(self.reason is None or has_stop)", "(has_stop)")],
     "MISSING needs no reason"),
    ("G16", GV, [("        return min(ns for row in self.rows if (ns := row.protection_verified_ns) is not None)\n",
                  "        return max(ns for row in self.rows if (ns := row.protection_verified_ns) is not None)\n")],
     "view headline is the NEWEST verification"),
    ("G16r", GV, [("        return min(ns for leg in self.legs if (ns := leg.verified_at_utc_ns) is not None)\n",
                   "        return max(ns for leg in self.legs if (ns := leg.verified_at_utc_ns) is not None)\n")],
     "row verification is the NEWEST leg"),
    ("G16u", GV, [("        if not self.rows or self.unprotected_count:\n", "        if not self.rows:\n")],
     "view headline ignores unverified rows"),
    ("G17", GV, [('        if type(self.state) is not ProtectionState:\n            raise TypeError("a native protection state is required")\n', "")],
     "state type check dropped"),
    ("G17i", GV, [('        if type(self.instrument) is not InstrumentKey:\n            raise TypeError("a native instrument key is required")\n', "")],
     "instrument type check dropped"),
    ("G17r", GV, [('        if any(type(row) is not ProtectionView for row in self.rows):\n            raise TypeError("every router-down row must be a ProtectionView")\n', "")],
     "row type check dropped"),
    ("G17l", GV, [('        if any(type(leg) is not ProtectiveLeg for leg in self.legs):\n            raise TypeError("every protective order must be a ProtectiveLeg")\n', "")],
     "leg type check dropped"),
    ("G17k", GV, [('        if type(self.kind) is not ProtectiveKind:\n            raise TypeError("a native protective order kind is required")\n', "")],
     "kind type check dropped"),
    ("G17m", GV, [('        if type(self.mode) is not RiskBook:\n            raise TypeError("a native risk book is required")\n', "")],
     "mode type check dropped"),
    ("G18", GV, [("            if verified_at is not None and verified_at // _NS_PER_MS > self.as_of_ms:\n",
                  "            if verified_at is not None and verified_at // _NS_PER_MS >= self.as_of_ms:\n")],
     "same-ms verification refused"),
    ("G18b", GV, [("            if verified_at is not None and verified_at // _NS_PER_MS > self.as_of_ms:\n                raise ValueError(\"a protection verification is later than its fact\")\n", "")],
     "verification after the fact accepted"),
    ("G19", GV, [("        if any(row.as_of_ms > self.as_of_ms for row in self.rows):\n",
                  "        if any(row.as_of_ms >= self.as_of_ms for row in self.rows):\n")],
     "row at the view's ms refused"),
    ("G20", GV, [('            _positive_decimal(self.price, "protective order price")\n', "            pass\n")],
     "leg prices not validated"),
    ("G21", GV, [('        if self.mode is not RiskBook.LIVE:\n            raise ValueError("the router-down view holds LIVE positions only")\n', "")],
     "PAPER rows accepted"),
    ("G22", GV, [("        return AgeState.of(self.oldest_as_of_ms, now_ms, stale_ms)\n",
                  "        return AgeState.of(self.as_of_ms, now_ms, stale_ms)\n")],
     "view freshness uses its own read time"),
    ("G22b", GV, [("        return min((row.as_of_ms for row in self.rows), default=self.as_of_ms)\n",
                   "        return max((row.as_of_ms for row in self.rows), default=self.as_of_ms)\n")],
     "view freshness follows the NEWEST row"),
    ("G23", GV, [("            self.reason is None or any(leg.verified for leg in self.legs)\n",
                  "            self.reason is None\n")],
     "UNKNOWN may claim a verification"),
    ("G24", GV, [("if self.state is ProtectionState.PENDING and not (has_stop and not all_verified):",
                  "if self.state is ProtectionState.PENDING and not has_stop:")],
     "PENDING may be fully verified"),
    ("G24b", GV, [("if self.state is ProtectionState.PENDING and not (has_stop and not all_verified):",
                   "if self.state is ProtectionState.PENDING and all_verified:")],
     "PENDING needs no stop"),
    ("G25", GV, [('        if len(set(ids)) != len(ids):\n            raise ValueError("duplicate protective order ids")\n', "")],
     "duplicate order ids accepted"),
    ("G26", GV, [("        if type(size) is not Decimal or not size.is_finite() or size.is_zero():\n",
                  "        if type(size) is not Decimal or not size.is_finite():\n")],
     "zero size accepted"),
    ("G27", GV, [('            if self.liquidation_reason is None:\n                raise ValueError("a missing liquidation price needs its reason")\n', "")],
     "missing liquidation price needs no reason"),
    ("G27b", GV, [('            if self.liquidation_reason is not None:\n                raise ValueError("a liquidation price carries no missing reason")\n', "")],
     "liquidation price with a stray reason"),
    ("G28", GV, [('        elif self.kind is not ProtectiveKind.TRAILING:\n            raise ValueError("a stop or take-profit order requires its price")\n', "")],
     "stop without a price accepted"),
    ("G29", GV, [('        _positive_decimal(self.mark_price, "mark_price")\n', "")],
     "mark price not validated"),
    ("G30", GV, [('        return len(self.rows) - self.verified_count\n', '        return 0\n')],
     "unprotected_count is always 0"),
]

TESTS = ["tests/unit/domain/test_portal_view.py", "tests/unit/domain/test_guard_view.py"]


def main() -> int:
    worktree = Path(sys.argv[1])
    scratch_root = Path(sys.argv[2])
    evidence = Path(sys.argv[3])
    evidence.mkdir(parents=True, exist_ok=True)
    package = scratch_root / "src" / "trader_domain"
    if package.exists():
        shutil.rmtree(package)
    shutil.copytree(worktree / "src" / "trader_domain", package)
    pristine = {name: (package / name).read_bytes() for name in (PV, GV)}
    python = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
    results = []
    only = set(sys.argv[4:])
    for ident, name, edits, what in MUTANTS:
        if only and ident not in only:
            continue
        text = pristine[name].decode("utf-8")
        for old, new in edits:
            count = text.count(old)
            assert count == 1, f"{ident}: pattern occurs {count} times"
            text = text.replace(old, new)
        target = package / name
        target.write_bytes(text.encode("utf-8"))
        proc = subprocess.run(
            [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
             "-o", f"pythonpath={(scratch_root / 'src').as_posix()} .", *TESTS],
            cwd=worktree, capture_output=True, text=True, check=False,
        )
        target.write_bytes(pristine[name])
        tail = (proc.stdout + proc.stderr).strip().splitlines()
        last = tail[-1] if tail else ""
        killed = proc.returncode == 1 and "failed" in last and "error" not in last
        (evidence / f"{ident}.log").write_text(
            f"{ident} {name}: {what}\nedits: {json.dumps(edits)}\nexit={proc.returncode}\n\n"
            + proc.stdout + proc.stderr, encoding="utf-8")
        results.append({"id": ident, "file": name, "what": what, "killed": killed,
                        "exit": proc.returncode, "summary": tail[-1] if tail else ""})
        print(f"{ident} {'KILLED ' if killed else 'SURVIVED'} exit={proc.returncode} {what} | {tail[-1] if tail else ''}")
    for name, data in pristine.items():
        assert (package / name).read_bytes() == data
    # Control: the unmutated copy passes, and it is the copy the tests load.
    proc = subprocess.run(
        [python, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "-o", f"pythonpath={(scratch_root / 'src').as_posix()} .", *TESTS],
        cwd=worktree, capture_output=True, text=True, check=False,
    )
    control = (proc.stdout + proc.stderr).strip().splitlines()[-1]
    print("CONTROL", proc.returncode, control)
    (evidence / "summary.json").write_text(
        json.dumps({"control": {"exit": proc.returncode, "summary": control}, "mutants": results},
                   indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
