"""Scratch mutation runner for task T5 (not part of the product): apply, test, restore."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
PY = str(ROOT / ".venv/Scripts/python.exe")
SRC = ROOT / "src/trader_domain"
TESTS = [
    "tests/unit/domain/test_contract_family.py",
    "tests/unit/domain/test_market_models.py",
    "tests/unit/domain/test_market_ports.py",
]

CF = "contract_family.py"
MM = "market_models.py"
MP = "market_ports.py"

MUTATIONS = [
    ("M1 DEFIUSDT (INDEX) classified as COIN", CF,
     "            return UnderlyingKind(text.strip())",
     '            return UnderlyingKind.COIN if text.strip() == "INDEX" else UnderlyingKind(text.strip())'),
    ("M2 PREMARKET mapped to a schedule group", CF,
     "        UnderlyingKind.FX: SessionGroup.FX,\n",
     "        UnderlyingKind.FX: SessionGroup.FX,\n        UnderlyingKind.PREMARKET: SessionGroup.EQUITY,\n"),
    ("M3 USD1/U/BTC quote dropped from the perpetual family", CF,
     "        return classify_contract(\n            self.venue, self.contract_type_raw, self.underlying_raw, self.symbol, self.pair\n        )",
     "        if self.venue is ContractVenue.USD_M and self.quote_asset not in {'USDT', 'USDC'}:\n            return ContractFamily.UNKNOWN\n        return classify_contract(\n            self.venue, self.contract_type_raw, self.underlying_raw, self.symbol, self.pair\n        )"),
    ("M4a COIN-M is_inverse False (treated as linear)", CF,
     "        return self.venue is ContractVenue.COIN_M",
     "        return False"),
    ("M4b COIN-M notional treated as linear (price x qty)", CF,
     "        if self.contract_size is not None:\n            return _ARITHMETIC.multiply(qty, self.contract_size)",
     "        if False:\n            return _ARITHMETIC.multiply(qty, self.contract_size)"),
    ("M5 unknown status accepted as TRADING", CF,
     "            return SymbolStatus(text.strip())\n        except ValueError:\n            return SymbolStatus.UNKNOWN",
     "            return SymbolStatus(text.strip())\n        except ValueError:\n            return SymbolStatus.TRADING"),
    ("M6 notional ignoring contract_size", CF,
     "            return _ARITHMETIC.multiply(qty, self.contract_size)",
     "            return qty"),
    ("M7 coin_value rounded instead of cut", CF,
     "rounding=ROUND_DOWN, context=_ARITHMETIC)",
     'rounding="ROUND_HALF_EVEN", context=_ARITHMETIC)'),
    ("M8 decimal_text keeps trailing zeros", CF,
     '    return text.rstrip("0").rstrip(".") if "." in text else text',
     "    return text"),
    ("M9 classify without the symbol/pair sanity check", CF,
     "        if is_own_pair != (family in _NAME_SAME_AS_PAIR):",
     "        if False:"),
    ("M10 a bool accepted as an int field", MM,
     "    if type(value) is not int or not 0 <= value <= MAX_INT64:",
     "    if not isinstance(value, int) or not 0 <= value <= MAX_INT64:"),
    ("M11 kline bar OHLC consistency removed", MM,
     "            not self.low <= min(self.open, self.close)\n            or not max(self.open, self.close) <= self.high",
     "            False"),
    ("M12 listing accepts a duplicate symbol", MM,
     "        if len(set(names)) != len(names):",
     "        if False:"),
    ("M13 session end inclusive", MM,
     "        return self.start_ms <= moment_ms < self.end_ms",
     "        return self.start_ms <= moment_ms <= self.end_ms"),
    ("M14 schedule guesses at an ambiguous moment", MM,
     "        return matches[0] if len(matches) == 1 else None",
     "        return matches[0] if matches else None"),
    ("M15 crossed test '>=' -> '>'", MM,
     "        return self.bid > 0 and self.ask > 0 and self.bid >= self.ask",
     "        return self.bid > 0 and self.ask > 0 and self.bid > self.ask"),
    ("M16 kline page accepts equal open times", MM,
     "        if any(later <= earlier for earlier, later in pairwise(opens)):",
     "        if any(later < earlier for earlier, later in pairwise(opens)):"),
    ("M17 COIN-M stream host ignores the key", MM,
     "    return StreamHost.FSTREAM if venue is ContractVenue.USD_M else coinm_host",
     "    return StreamHost.FSTREAM"),
    ("M18 an ERROR reply without a code accepted", MP,
     "            if type(self.error_code) is not int:",
     "            if False:"),
    ("M19 a single mark object may carry no tick", MP,
     "        if not self.is_array and (len(self.ticks) != 1 or self.rejected):",
     "        if False:"),
    ("M20 safe_sample does not shorten", MM,
     "    if len(cleaned) <= limit:",
     "    if True:"),
]


def failing_ids(output: str) -> list[str]:
    return re.findall(r"^FAILED (\S+)", output, flags=re.MULTILINE)


def run(only: set[str]) -> int:
    survivors = 0
    for label, name, old, new in MUTATIONS:
        key = label.split()[0]
        if only and key not in only:
            continue
        path = SRC / name
        original = path.read_text(encoding="utf-8")
        if original.count(old) != 1:
            print(f"{label}: ANCHOR NOT UNIQUE ({original.count(old)})")
            survivors += 1
            continue
        try:
            path.write_text(original.replace(old, new), encoding="utf-8", newline="\n")
            done = subprocess.run(
                [PY, "-m", "pytest", *TESTS, "-q", "-rf", "-p", "no:cacheprovider", "--no-header"],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=300, check=False,
            )
        finally:
            path.write_text(original, encoding="utf-8", newline="\n")
        ids = failing_ids(done.stdout)
        if done.returncode == 0:
            survivors += 1
            print(f"{label}: SURVIVED")
        else:
            short = [i.split("::", 1)[1] if "::" in i else i for i in ids]
            print(f"{label}: killed by {len(ids)} test(s); first: {short[:2]}")
    return survivors


if __name__ == "__main__":
    only_keys = set(sys.argv[1:])
    sys.exit(1 if run(only_keys) else 0)
