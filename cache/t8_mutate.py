"""Scratch mutation driver for T8 (not product code). Mutates a COPY of the tree under .cache/mut.

Usage: python .cache/t8_mutate.py [id ...]   (no id = all)
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
SANDBOX = ROOT / ".cache" / "mut"
PY = ROOT / ".venv" / "Scripts" / "python.exe"

TEST_DIRS = ["tests/unit/binance_market", "tests/unit/binance_read"]
BM = "src/trader/adapters/binance/market_endpoints.py"
MC = "src/trader/adapters/binance/market_client.py"
PM = "src/trader/adapters/binance/parse_market_rest.py"
EP = "src/trader/adapters/binance/endpoints.py"
CL = "src/trader/adapters/binance/client.py"
AD = "src/trader/adapters/binance/adapter.py"


@dataclass
class Mutation:
    ident: str
    description: str
    path: str
    old: str
    new: str


MUTATIONS = [
    Mutation(
        "M1",
        "klines tiers swapped at 100/500 (the LIVE table charged instead of the DOC table)",
        BM,
        "KLINES_ROWS[(_host_of(venue), kline_weight(limit))]",
        "KLINES_ROWS[(_host_of(venue), 1 if limit <= 100 else 2 if limit <= 500 else 5 if limit <= 1000 else 10)]",
    ),
    Mutation(
        "M2a",
        "dapi bookTicker row marked header-reliable",
        BM,
        "    weight_header_reliable=False,\n)\nPREMIUM_INDEX",
        "    weight_header_reliable=True,\n)\nPREMIUM_INDEX",
    ),
    Mutation(
        "M2b",
        "fapi bookTicker row marked header-reliable (endpoints.py)",
        EP,
        "    evidence=EvidenceTag.VERIFIED,\n    weight_header_reliable=False,\n)\nACCOUNT",
        "    evidence=EvidenceTag.VERIFIED,\n    weight_header_reliable=True,\n)\nACCOUNT",
    ),
    Mutation(
        "M3",
        "dapi premiumIndex charged 1",
        BM,
        "    host=HostKind.COIN_M,\n    weight=_WEIGHT_PREMIUM_ALL_SYMBOLS,",
        "    host=HostKind.COIN_M,\n    weight=1,",
    ),
    Mutation(
        "M4",
        "klines asked with pair instead of symbol",
        MC,
        "params = [(SYMBOL_PARAM, name), (INTERVAL_PARAM, frame)",
        'params = [("pair", name), (INTERVAL_PARAM, frame)',
    ),
    Mutation(
        "M5",
        "listing stamped with the serverTime of the body",
        MC,
        "        payload = await self._get(endpoint)\n        fetched_utc_ns = self._clock.now_utc_ns()\n        return self._rows(endpoint, lambda: parse_listing(",
        "        payload = await self._get(endpoint)\n        fetched_utc_ns = int(payload['serverTime']) * NS_PER_MS  # type: ignore[index, call-overload]\n        return self._rows(endpoint, lambda: parse_listing(",
    ),
    Mutation(
        "M6",
        "forming bar kept",
        MC,
        "                bars=split.closed,\n                forming_dropped=split.forming_dropped,",
        "                bars=split.closed + split.forming,\n                forming_dropped=False,",
    ),
    Mutation(
        "M7",
        "HTML 404 let through the status check of the read pipeline",
        CL,
        "        if not outcome.data_trustworthy:\n            raise ExchangeReadError(operation, outcome)",
        "        if not outcome.data_trustworthy and response.status != 404:\n            raise ExchangeReadError(operation, outcome)",
    ),
    Mutation(
        "M8",
        "failed call refunded",
        CL,
        "        if not outcome.data_trustworthy:\n            raise ExchangeReadError(operation, outcome)",
        "        if not outcome.data_trustworthy:\n            budget.refund(ticket)\n            raise ExchangeReadError(operation, outcome)",
    ),
    Mutation(
        "M9",
        "depth limit 250 accepted",
        BM,
        "{5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}",
        "{5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 250: 5, 500: 10, 1000: 20}",
    ),
    Mutation(
        "M10",
        "the wait of a refusal is not told (retry_after_ns None)",
        MC,
        "        except BudgetRefusal as refusal:\n            return refusal.retry_after_ns",
        "        except BudgetRefusal:\n            return None",
    ),
    Mutation(
        "M11",
        "exchange time read after the request instead of before",
        MC,
        "        now = self._exchange_time(endpoint.name)\n        params = [",
        "        params = [",
    ),
    Mutation(
        "M12",
        "uncertainty of the clock ignored when cutting the forming bar",
        MC,
        "drop_forming_bar(parse_klines(payload), now.now_ms, now.uncertainty_ms)",
        "drop_forming_bar(parse_klines(payload), now.now_ms, 0)",
    ),
    Mutation(
        "M13",
        "requested limit not passed into the snapshot",
        PM,
        "            requested_limit=requested_limit,\n        )\n    except ValueError:\n        raise ParseFailure(\"depth\"",
        "            requested_limit=None,\n        )\n    except ValueError:\n        raise ParseFailure(\"depth\"",
    ),
    Mutation(
        "M14",
        "COIN-M host given a budget of its own",
        AD,
        "            HostKind.COIN_M: futures_budget,\n        }\n    )\n\n\ndef _checked_budgets",
        "            HostKind.COIN_M: WeightBudget(\n                clock,\n                limit_per_minute=settings.ip_weight_limit_per_minute,\n                non_protect_fraction=settings.ip_weight_fraction,\n            ),\n        }\n    )\n\n\ndef _checked_budgets",
    ),
    Mutation(
        "M15",
        "COIN-M status read from 'status' first",
        PM,
        '_STATUS_KEYS: Final = {ContractVenue.USD_M: "status", ContractVenue.COIN_M: "contractStatus"}',
        '_STATUS_KEYS: Final = {ContractVenue.USD_M: "status", ContractVenue.COIN_M: "status"}',
    ),
    Mutation(
        "M16",
        "a second row of a symbol not counted",
        PM,
        "        if top.symbol in seen:\n            rejections.note(top.symbol, ParseFailure(\"bookTicker\", \"duplicate_symbol\"))\n            continue\n",
        "",
    ),
    Mutation(
        "M17",
        "a kline row of 13 slots accepted",
        PM,
        "    if len(row) != KLINE_SLOTS:",
        "    if len(row) < KLINE_SLOTS:",
    ),
    Mutation(
        "M18",
        "exponent form accepted in a number text",
        PM,
        '_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\\.[0-9]+)?")',
        '_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")',
    ),
    Mutation(
        "M19",
        "a JSON number accepted where a number text is required",
        PM,
        "    if type(value) is not str or not value or len(value) > MAX_DECIMAL_CHARS:\n        raise ParseFailure(where, \"not_a_number_text\")",
        "    if isinstance(value, int) and not isinstance(value, bool):\n        value = str(value)\n    if type(value) is not str or not value or len(value) > MAX_DECIMAL_CHARS:\n        raise ParseFailure(where, \"not_a_number_text\")",
    ),
    Mutation(
        "M20",
        "403 not treated as a throttle",
        MC,
        "    if rule == _RULE_THROTTLE or http_status == HTTP_WAF_LIMIT:",
        "    if rule == _RULE_THROTTLE:",
    ),
    Mutation(
        "M21",
        "unknown session type read as NO_TRADING",
        PM,
        "            session_type=parse_session_type(required(obj, \"type\")),",
        "            session_type=SessionType.NO_TRADING,",
    ),
    Mutation(
        "M22",
        "an unreadable symbol of the listing dropped instead of named",
        PM,
        "            skipped.append(name)\n",
        "",
    ),
    Mutation(
        "M23",
        "klines open times not checked for order",
        PM,
        "        if bars[index].open_time_ms <= bars[index - 1].open_time_ms:",
        "        if False:",
    ),
    Mutation(
        "M24",
        "depth body naming another symbol accepted",
        PM,
        "    if named is not None and named != symbol:",
        "    if False:",
    ),
]


def prepare() -> None:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    SANDBOX.mkdir(parents=True)
    shutil.copytree(ROOT / "src", SANDBOX / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "config", SANDBOX / "config")
    shutil.copy(ROOT / "pyproject.toml", SANDBOX / "pyproject.toml")
    (SANDBOX / "tests" / "unit").mkdir(parents=True)
    for name in ("__init__.py", "conftest.py"):
        shutil.copy(ROOT / "tests" / name, SANDBOX / "tests" / name)
    shutil.copy(ROOT / "tests" / "unit" / "__init__.py", SANDBOX / "tests" / "unit" / "__init__.py")
    for directory in TEST_DIRS:
        shutil.copytree(
            ROOT / directory, SANDBOX / directory, ignore=shutil.ignore_patterns("__pycache__")
        )


def run_tests() -> list[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SANDBOX / "src")
    env["PYTHONUTF8"] = "1"
    result = subprocess.run(
        [str(PY), "-m", "pytest", *TEST_DIRS, "-q", "--maxfail=4", "-p", "no:cacheprovider",
         "--no-header", "-x" if False else "-q"],
        cwd=SANDBOX,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
        check=False,
    )
    failed = [
        line.split(" - ")[0].removeprefix("FAILED ").strip()
        for line in result.stdout.splitlines()
        if line.startswith("FAILED ")
    ]
    if not failed and result.returncode != 0:
        failed = ["<error> " + result.stdout[-400:]]
    return failed


def main() -> None:
    wanted = set(sys.argv[1:])
    prepare()
    baseline = run_tests()
    print("baseline failures:", baseline)
    for mutation in MUTATIONS:
        if wanted and mutation.ident not in wanted:
            continue
        target = SANDBOX / mutation.path
        original = target.read_text(encoding="utf-8")
        assert original.count(mutation.old) == 1, (mutation.ident, original.count(mutation.old))
        target.write_text(original.replace(mutation.old, mutation.new), encoding="utf-8", newline="\n")
        try:
            failed = run_tests()
        finally:
            target.write_text(original, encoding="utf-8", newline="\n")
        verdict = "KILLED" if failed else "SURVIVED"
        print(f"{mutation.ident} {verdict}: {mutation.description}")
        for item in failed[:3]:
            print("    ", item)


if __name__ == "__main__":
    main()
