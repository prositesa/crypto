"""Independent re-check of the PR #26 review findings at 85fcd55fc (verifier, read-only).

Usage: python verify_fix26.py <worktree> <evidence_dir> [MUTANT_ID ...]
<worktree> is checked out (detached) at 85fcd55fccd6efb1079d028547eb7fa0bafd9718 and holds a
byte-identical scratch copy of src/ at <worktree>/.tmp-x/src. Each mutant edits only the scratch
copy; the PR's two test files run with PYTHONPATH on the scratch src; the scratch file is restored
byte-exact (sha256 checked) before the next mutant. Mutants are re-derived for the NEW code (the
review's patterns no longer apply after the redesign) and named after the finding they re-check.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PV = "portal_view.py"
GV = "guard_view.py"

Mutant = tuple[str, str, str, list[tuple[str, str]], str]

MUTANTS: list[Mutant] = [
    # sanity: must be killed, proves the scratch copy is what the tests import
    ("S00", "sanity", PV, [("    return context.divide(Decimal(value.numerator), Decimal(value.denominator))\n",
                            "    return Decimal(0)\n")], "_decimal always returns 0"),
    # --- finding 1: unit-aware PnL ----------------------------------------------------------
    ("U1", "F1-unit", PV, [('    coins = Fraction(_finite(qty, "qty")) * _positive(contract_value, "contract_value")\n',
                            '    coins = Fraction(_finite(qty, "qty")) * (_positive(contract_value, "contract_value") ** 0)\n')],
     "CONTRACT_LINEAR validates but ignores contract_value (the 100x bug)"),
    ("U2", "F1-unit", PV, [('            if contract_value is None:\n                raise ValueError("a CONTRACT_LINEAR quantity requires contract_value")\n', "")],
     "CONTRACT_LINEAR no longer refuses a missing contract_value explicitly"),
    ("U3", "F1-unit", PV, [('            _no_size(contract_size, "contract_size", unit)\n            _no_size(contract_value, "contract_value", unit)\n            return',
                            '            _no_size(contract_size, "contract_size", unit)\n            return')],
     "BASE accepts a stray contract_value"),
    ("U4", "F1-unit", PV, [('            _no_size(contract_size, "contract_size", unit)\n            _no_size(contract_value, "contract_value", unit)\n            return',
                            '            _no_size(contract_value, "contract_value", unit)\n            return')],
     "BASE accepts a stray contract_size"),
    ("U5", "F1-unit", PV, [('            _no_size(contract_size, "contract_size", unit)\n            if contract_value is None:',
                            '            if contract_value is None:')],
     "CONTRACT_LINEAR accepts a stray contract_size"),
    ("U6", "F1-unit", PV, [('            _no_size(contract_value, "contract_value", unit)\n            if contract_size is None:',
                            '            if contract_size is None:')],
     "CONTRACT_INVERSE accepts a stray contract_value"),
    ("U7", "F1-unit", PV, [('            if contract_size is None:\n                raise ValueError("a CONTRACT_INVERSE quantity requires contract_size")\n', "")],
     "CONTRACT_INVERSE no longer refuses a missing contract_size explicitly"),
    ("U8", "F1-unit", PV, [("            return UnrealizedPnl(amount, PnlDenomination.COIN)\n",
                            "            return UnrealizedPnl(amount, PnlDenomination.QUOTE)\n")],
     "CONTRACT_INVERSE PnL labelled QUOTE instead of COIN"),
    ("U9", "F1-unit", PV, [('    if type(value) is not QuantityUnit:\n        raise TypeError("a native QuantityUnit is required")\n', "")],
     "upnl drops the native QuantityUnit check (plain 'BASE' str would match by ==)"),
    ("U10", "F1-unit", PV, [("            return UnrealizedPnl(_linear(coins, entry, mark), PnlDenomination.QUOTE)\n",
                             "            return UnrealizedPnl(upnl_linear(qty, entry, mark), PnlDenomination.QUOTE)\n")],
     "CONTRACT_LINEAR uses the raw contract count as base coin"),
    # --- finding 2: router-down columns, mode, per-leg ids ----------------------------------
    ("C1", "F2-columns", GV, [("        if self.mode is not RiskBook.LIVE:\n            raise ValueError(\"the router-down view holds LIVE positions only\")\n", "")],
     "a PAPER/SIMULATION/BACKTEST row is accepted"),
    ("C2", "F2-columns", GV, [("        if type(self.mode) is not RiskBook:\n            raise TypeError(\"a native risk book is required\")\n", "")],
     "mode type check dropped"),
    ("C3", "F2-columns", GV, [("            if self.liquidation_reason is None:\n                raise ValueError(\"a missing liquidation price needs its reason\")\n", "")],
     "a missing liquidation price needs no reason"),
    ("C4", "F2-columns", GV, [("        if len(set(ids)) != len(ids):\n            raise ValueError(\"duplicate protective order ids\")\n", "")],
     "duplicate per-leg order ids accepted"),
    ("C5", "F2-columns", GV, [("        if any(type(leg) is not ProtectiveLeg for leg in self.legs):\n            raise TypeError(\"every protective order must be a ProtectiveLeg\")\n", "")],
     "leg type check dropped"),
    ("C6", "F2-columns", GV, [("        if type(size) is not Decimal or not size.is_finite() or size.is_zero():\n",
                               "        if type(size) is not Decimal or not size.is_finite():\n")],
     "zero size accepted"),
    ("C7", "F2-columns", GV, [("        elif self.kind is not ProtectiveKind.TRAILING:\n", "        elif False:\n")],
     "a STOP or TAKE_PROFIT leg without a price is accepted"),
    ("C8", "F2-columns", GV, [("        if type(self.kind) is not ProtectiveKind:\n            raise TypeError(\"a native protective order kind is required\")\n", "")],
     "leg kind type check dropped"),
    ("C9", "F2-columns", GV, [('        _positive_decimal(self.entry_price, "entry_price")\n', "")],
     "entry price not validated"),
    ("C10", "F2-columns", GV, [("            if self.liquidation_reason is not None:\n                raise ValueError(\"a liquidation price carries no missing reason\")\n", "")],
     "a liquidation price may also carry a missing reason"),
    # --- finding 3: worst-case ages -----------------------------------------------------------
    ("W1", "F3-worst-case", GV, [("        return AgeState.of(self.oldest_as_of_ms, now_ms, stale_ms)\n",
                                  "        return AgeState.of(self.as_of_ms, now_ms, stale_ms)\n")],
     "view freshness uses the view's own as_of_ms (the best case)"),
    ("W2", "F3-worst-case", GV, [("        return min((row.as_of_ms for row in self.rows), default=self.as_of_ms)\n",
                                  "        return max((row.as_of_ms for row in self.rows), default=self.as_of_ms)\n")],
     "oldest_as_of_ms is the newest row"),
    ("W3", "F3/M16", GV, [("        return min(ns for row in self.rows if (ns := row.protection_verified_ns) is not None)\n",
                           "        return max(ns for row in self.rows if (ns := row.protection_verified_ns) is not None)\n")],
     "view headline is the NEWEST verification"),
    ("W4", "F3/M16", GV, [("        return min(ns for leg in self.legs if (ns := leg.verified_at_utc_ns) is not None)\n",
                           "        return max(ns for leg in self.legs if (ns := leg.verified_at_utc_ns) is not None)\n")],
     "row verification is its NEWEST leg"),
    ("W5", "F3-worst-case", GV, [("        if not self.rows or self.unprotected_count:\n", "        if not self.rows:\n")],
     "view headline exists while some position is not VERIFIED"),
    ("W6", "F3-worst-case", GV, [("            self.reason is None or any(leg.verified for leg in self.legs)\n",
                                  "            self.reason is None\n")],
     "UNKNOWN row may claim a verified leg"),
    ("W7", "F3-worst-case", GV, [("        return sum(row.state is ProtectionState.VERIFIED for row in self.rows)\n",
                                  "        return sum(row.state is not ProtectionState.MISSING for row in self.rows)\n")],
     "verified_count also counts PENDING and UNKNOWN rows"),
    ("W8", "F3-worst-case", GV, [("        if self.state is not ProtectionState.VERIFIED:\n            return None\n        return min(ns for leg",
                                  "        return min(ns for leg")],
     "a non-VERIFIED row still reports a verification time"),
    # --- M13 / M14 / M15 / M17 / M20 re-derived ------------------------------------------------
    ("M13a", "M13", GV, [("        if self.state is ProtectionState.VERIFIED and not (has_stop and all_verified):\n",
                          "        if self.state is ProtectionState.VERIFIED and not (all_verified):\n")],
     "VERIFIED no longer needs a STOP leg"),
    ("M13b", "M13", GV, [("        has_stop = any(leg.kind is ProtectiveKind.STOP for leg in self.legs)\n",
                          "        has_stop = bool(self.legs)\n")],
     "any leg (take-profit, trailing) counts as a stop"),
    ("M14a", "M14", GV, [('        _text(self.exchange_order_id, "exchange_order_id", required=True)\n',
                          '        _text(self.exchange_order_id, "exchange_order_id")\n')],
     "a protective leg (the stop of a VERIFIED row) may have no order id"),
    ("M14b", "M14", GV, [("        if self.state is ProtectionState.VERIFIED and not (has_stop and all_verified):\n",
                          "        if self.state is ProtectionState.VERIFIED and not (has_stop):\n")],
     "VERIFIED no longer needs every leg verified (the verified_at clause)"),
    ("M14c", "M14", GV, [("        all_verified = all(leg.verified for leg in self.legs)\n",
                          "        all_verified = any(leg.verified for leg in self.legs)\n")],
     "VERIFIED needs only one verified leg"),
    ("M15a", "M15", GV, [("        if self.state is ProtectionState.MISSING and (self.reason is None or has_stop):\n",
                          "        if self.state is ProtectionState.MISSING and (self.reason is None):\n")],
     "MISSING may carry a stop leg"),
    ("M15b", "M15", GV, [("        if self.state is ProtectionState.MISSING and (self.reason is None or has_stop):\n",
                          "        if self.state is ProtectionState.MISSING and (has_stop):\n")],
     "MISSING needs no reason"),
    ("M17a", "M17", GV, [("        if type(self.state) is not ProtectionState:\n            raise TypeError(\"a native protection state is required\")\n", "")],
     "ProtectionView drops the native state type check"),
    ("M17b", "M17", GV, [("        if type(self.instrument) is not InstrumentKey:\n            raise TypeError(\"a native instrument key is required\")\n", "")],
     "ProtectionView drops the InstrumentKey type check"),
    ("M17c", "M17", GV, [("        if any(type(row) is not ProtectionView for row in self.rows):\n            raise TypeError(\"every router-down row must be a ProtectionView\")\n", "")],
     "RouterDownView drops the row type check"),
    ("M20a", "M20", GV, [('            _positive_decimal(self.price, "protective order price")\n',
                          "            pass\n")],
     "take-profit (and every leg) price no longer validated"),
    # --- portal_view findings -------------------------------------------------------------------
    ("M01", "M01", PV, [("    if number < 0:\n", "    if number <= 0:\n")],
     "_not_negative refuses zero"),
    ("M04", "M04", PV, [('    mark_price = _positive(mark, "mark")\n    return _decimal(quantity',
                         '    mark_price = Fraction(_finite(mark, "mark"))\n    return _decimal(quantity')],
     "linear PnL drops the mark > 0 guard"),
    ("M04e", "M04", PV, [('    entry_price = _positive(entry, "entry")\n    mark_price = _positive(mark, "mark")\n    return _decimal(quantity',
                          '    entry_price = Fraction(_finite(entry, "entry"))\n    mark_price = _positive(mark, "mark")\n    return _decimal(quantity')],
     "linear PnL drops the entry > 0 guard"),
    ("M04ie", "M04", PV, [('    entry_price = _positive(entry, "entry")\n    mark_price = _positive(mark, "mark")\n    return _decimal(count',
                           '    entry_price = Fraction(_finite(entry, "entry"))\n    mark_price = _positive(mark, "mark")\n    return _decimal(count')],
     "inverse PnL drops the entry > 0 guard"),
    ("M04im", "M04", PV, [('    mark_price = _positive(mark, "mark")\n    return _decimal(count',
                           '    mark_price = Fraction(_finite(mark, "mark"))\n    return _decimal(count')],
     "inverse PnL drops the mark > 0 guard"),
    ("M05", "M04", PV, [('    size = _positive(contract_size, "contract_size")\n',
                         '    size = Fraction(_finite(contract_size, "contract_size"))\n')],
     "inverse PnL drops the contract_size > 0 guard"),
    ("M06", "M06", PV, [('        _finite(self.funding, "funding")\n', "")],
     "NetPnl drops the funding native-finite check"),
    ("M08", "M08", PV, [("    if age_ms < 0:\n", "    if age_ms <= 0:\n")],
     "age exactly 0 classified FUTURE"),
]

TESTS = ["tests/unit/domain/test_portal_view.py", "tests/unit/domain/test_guard_view.py"]
PYTHON = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    worktree = Path(sys.argv[1])
    evidence = Path(sys.argv[2])
    evidence.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path(__file__), evidence / Path(__file__).name)
    scratch = worktree / ".tmp-x" / "src" / "trader_domain"
    pristine = {n: (worktree / "src" / "trader_domain" / n).read_bytes() for n in (PV, GV)}
    for n, data in pristine.items():
        assert (scratch / n).read_bytes() == data, f"scratch {n} differs before start"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(worktree / ".tmp-x" / "src")
    env["HYPOTHESIS_PROFILE"] = "ci"
    only = set(sys.argv[3:])
    results = []
    for ident, finding, name, edits, what in MUTANTS:
        if only and ident not in only:
            continue
        text = pristine[name].decode("utf-8")
        for old, new in edits:
            count = text.count(old)
            assert count == 1, f"{ident}: pattern occurs {count} times"
            text = text.replace(old, new)
        target = scratch / name
        target.write_bytes(text.encode("utf-8"))
        try:
            proc = subprocess.run(
                [PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf", *TESTS],
                cwd=worktree, env=env, capture_output=True, text=True, check=False,
            )
        finally:
            target.write_bytes(pristine[name])
        assert sha(target.read_bytes()) == sha(pristine[name]), f"{ident}: restore failed"
        out = proc.stdout + proc.stderr
        failed = sorted({line.split(" ", 1)[1].split(" - ")[0]
                         for line in out.splitlines() if line.startswith("FAILED ")})
        killed = proc.returncode != 0
        lines = out.strip().splitlines()
        (evidence / f"{ident}.log").write_text(
            f"{ident} [{finding}] {name}: {what}\nedits: {json.dumps(edits)}\n"
            f"exit={proc.returncode}\n\n{out}", encoding="utf-8")
        results.append({"id": ident, "finding": finding, "file": name, "what": what,
                        "killed": killed, "exit": proc.returncode,
                        "summary": lines[-1] if lines else "", "failed_tests": failed})
        print(f"{ident:6} {finding:14} {'KILLED  ' if killed else 'SURVIVED'} "
              f"{lines[-1] if lines else ''} | {what}", flush=True)
    for n, data in pristine.items():
        assert (scratch / n).read_bytes() == data
        assert (worktree / "src" / "trader_domain" / n).read_bytes() == data
    (evidence / "summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
