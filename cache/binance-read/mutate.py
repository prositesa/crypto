"""Throwaway mutation check: break a COPY of the package on purpose and require a test to fail.

Usage: python mutate.py [start] [stop]   (indices into MUTANTS)
The real tree is never touched: sources and tests are copied under .cache/binance-read/mut.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".cache" / "binance-read" / os.environ.get("MUT_DIR", "mut")
PY = ROOT / ".venv" / "Scripts" / "python.exe"
PKG = "src/trader/adapters/binance"

# (label, file under PKG, old text (must occur exactly once), new text)
MUTANTS: list[tuple[str, str, str, str]] = [
    # --- client ---
    ("client: no refund on CONNECT fault", "client.py", "if not fault.request_may_have_been_sent:\n                budget.refund(ticket)", "if False:\n                budget.refund(ticket)"),
    ("client: refund on every fault", "client.py", "if not fault.request_may_have_been_sent:", "if True:"),
    ("client: headers not recorded", "client.py", "budget.record_response(ticket, extract_rate_limit_headers(response))", "pass"),
    ("client: 418 does not ban the other host", "client.py", "if other is not budget:\n                        other.ban(retry_after)", "pass"),
    ("client: message not given to the classifier", "client.py", "exchange_code=code, message=message", "exchange_code=code, message=None"),
    ("client: clock refusal ignored", "client.py", "if outcome.clock_resync_required:\n            self._on_clock_refused()", "pass"),
    ("client: 403 not a back-off", "client.py", "or response.status == HTTP_WAF_LIMIT", "or False"),
    ("client: retry-after ignored", "client.py", "retry_after = _retry_after_seconds(response)", "retry_after = None"),
    ("client: unsigned endpoints get signed too", "client.py", "if endpoint.signed:\n            request = self._signed(operation, request)", "request = self._signed(operation, request)"),
    ("client: signed endpoints not signed", "client.py", "if endpoint.signed:\n            request = self._signed(operation, request)", "pass"),
    ("client: exchange info cap is the ordinary one", "client.py", "return self._settings.exchange_info_max_bytes", "return self._settings.max_response_bytes"),
    ("client: time cap is the ordinary one", "client.py", "return min(TIME_MAX_RESPONSE_BYTES, self._settings.max_response_bytes)", "return self._settings.max_response_bytes"),
    ("client: budget not charged by weight", "client.py", "endpoint.weight(symbol_given=symbol_given)", "1"),
    ("client: symbol never counts for weight", "client.py", "symbol_given = any(name == SYMBOL_PARAM for name, _ in params)", "symbol_given = False"),
    ("client: bad JSON on 200 returned as data", "client.py", "if decoded is _UNDECODABLE:\n            raise", "if False:\n            raise"),
    ("client: error code needs a msg", "client.py", "code if isinstance(code, int) and not isinstance(code, bool) else None", "code if isinstance(code, int) and not isinstance(code, bool) and isinstance(message, str) else None"),
    ("client: spot origin used for futures", "client.py", "if endpoint.host is HostKind.FUTURES:\n            return self._settings.futures_origin", "if False:\n            return self._settings.futures_origin"),
    ("client: missing spot origin not refused", "client.py", "if self._settings.spot_origin is None:\n            raise", "if False:\n            raise"),
    ("client: retry-after accepts text", "client.py", "if text.isascii() and text.isdigit() and len(text) <= RETRY_AFTER_MAX_DIGITS:\n        return int(text)", "if text:\n        return int(text.split()[0]) if text[0].isdigit() else 1"),
    # --- adapter ---
    ("adapter: open_orders skips the algo store", "adapter.py", "algo_payload = await self._get(WORKING_ALGO_ORDERS, params)", "algo_payload = []"),
    ("adapter: open_orders skips the normal store", "adapter.py", "normal_payload = await self._get(WORKING_ORDERS, params)", "normal_payload = []"),
    ("adapter: parse failure is REJECTED", "adapter.py", "OutcomeClass.INDETERMINATE, f\"{RULE_PARSE_PREFIX}{failure}\"", "OutcomeClass.REJECTED, f\"{RULE_PARSE_PREFIX}{failure}\""),
    ("adapter: clock refusal does not invalidate", "adapter.py", "on_clock_refused=self._estimator.invalidate,", "on_clock_refused=lambda: None,"),
    ("adapter: permission read always offered", "adapter.py", "permission_read=self._settings.spot_origin is not None,", "permission_read=True,"),
    ("adapter: as_of is always host time", "adapter.py", "return self._estimator.corrected_utc_ns()", "return self._clock.now_utc_ns()"),
    ("adapter: live weight limit not adopted", "adapter.py", "self._budgets[HostKind.FUTURES].adopt_limit(limit.limit)", "pass"),
    ("adapter: connect not idempotent", "adapter.py", "if self._connected:\n            return", "if False:\n            return"),
    ("adapter: connect ignores an unusable estimate", "adapter.py", "if not estimate.usable_for_signing:", "if False:"),
    ("adapter: symbol validation removed", "adapter.py", "if not all(char.isalnum() or char in SYMBOL_EXTRA_CHARS for char in checked):", "if False:"),
    ("adapter: symbol sent upper-cased unchecked", "adapter.py", "checked = _SYMBOL.validate_python(symbol, strict=True)", "checked = symbol"),
    ("adapter: round never aborted by a rate limit", "adapter.py", "abort_round=error.outcome.outcome_class is OutcomeClass.RATE_LIMITED", "abort_round=False"),
    ("adapter: failed round returns an empty estimate", "adapter.py", "if report.accepted == 0 and probe.last_error is not None:", "if False:"),
    ("adapter: closed adapter still reads", "adapter.py", "if self._closed:\n            raise", "if False:\n            raise"),
    ("adapter: keys ignored (public adapter signs)", "adapter.py", "None\n            if credentials is None", "None\n            if True"),
    ("adapter: info lag always None", "adapter.py", "return now_ms - info.server_time_ms", "return None"),
    ("adapter: spot budget gets the futures pool", "adapter.py", "limit_per_minute=settings.spot_weight_limit_per_minute,", "limit_per_minute=settings.ip_weight_limit_per_minute,"),
    ("adapter: diagnostics not stored", "adapter.py", "self._diagnostics[operation] = tuple(ctx.unknown)", "pass"),
    # --- parse_account ---
    ("account: balance wallet key swapped", "parse_account.py", "\"wallet_balance\": required(obj, wallet_key),", "\"wallet_balance\": required(obj, \"availableBalance\"),"),
    ("account: duplicate asset allowed", "parse_account.py", "raise ParseFailure(\"balance\", \"duplicate_asset\")", "pass"),
    ("account: duplicate position allowed", "parse_account.py", "raise ParseFailure(\"positionRisk\", \"duplicate_symbol_and_side\")", "pass"),
    ("account: assets optional", "parse_account.py", "rows = as_array(required(obj, \"assets\"), \"assets\")", "rows = as_array(obj.get(\"assets\", []), \"assets\")"),
    ("account: INF notional becomes a number path", "parse_account.py", "if isinstance(value, str) and value.strip().casefold() == _UNLIMITED_TEXT:\n        return None", "pass"),
    ("account: liquidation price defaults to zero", "parse_account.py", "\"liquidation_price\": required(obj, \"liquidationPrice\"),", "\"liquidation_price\": obj.get(\"liquidationPrice\", 0),"),
    ("account: can_withdraw defaults to false", "parse_account.py", "\"can_withdraw\": _required_flag(obj, \"canWithdraw\"),", "\"can_withdraw\": obj.get(\"canWithdraw\", False),"),
    ("account: restrictions flag read as truthy", "parse_account.py", "\"enable_withdrawals\": strict_flag(obj, \"enableWithdrawals\"),", "\"enable_withdrawals\": bool(obj.get(\"enableWithdrawals\")),"),
    ("account: missing transfer flag defaults false", "parse_account.py", "\"permits_universal_transfer\": strict_flag(obj, \"permitsUniversalTransfer\"),", "\"permits_universal_transfer\": bool(obj.get(\"permitsUniversalTransfer\", False)),"),
    ("account: symbol config duplicate allowed", "parse_account.py", "raise ParseFailure(\"symbolConfig\", \"duplicate_symbol\")", "pass"),
    ("account: margin type uppercased", "parse_account.py", "\"margin_type\": required(obj, \"marginType\"),", "\"margin_type\": str(required(obj, \"marginType\")).upper(),"),
    ("account: commission maker/taker swapped", "parse_account.py", "\"maker_commission_rate\": required(obj, \"makerCommissionRate\"),", "\"maker_commission_rate\": required(obj, \"takerCommissionRate\"),"),
    # --- parse_orders ---
    ("orders: closePosition quantity default removed", "parse_orders.py", "if value is None and close_position:\n        return 0", "pass"),
    ("orders: quantity always defaults to zero", "parse_orders.py", "if value is None and close_position:\n        return 0", "if value is None:\n        return 0"),
    ("orders: trailing trigger default removed", "parse_orders.py", "if value is None and order_type == _TRAILING_TYPE:\n        return 0", "pass"),
    ("orders: trigger price always defaults", "parse_orders.py", "if value is None and order_type == _TRAILING_TYPE:\n        return 0", "if value is None:\n        return 0"),
    ("orders: actual id 0 means triggered", "parse_orders.py", "_NOT_TRIGGERED_ORDER_IDS = frozenset({\"\", \"0\"})", "_NOT_TRIGGERED_ORDER_IDS = frozenset({\"\"})"),
    ("orders: duplicate order id allowed", "parse_orders.py", "raise ParseFailure(\"openOrders\", \"duplicate_order_id\")", "pass"),
    ("orders: duplicate algo id allowed", "parse_orders.py", "raise ParseFailure(\"openAlgoOrders\", \"duplicate_algo_id\")", "pass"),
    ("orders: algo status read from the wrong key", "parse_orders.py", "\"status\": required(obj, \"algoStatus\"),", "\"status\": \"NEW\","),
    ("orders: reduceOnly defaults to false", "parse_orders.py", "\"reduce_only\": _flag(obj, \"reduceOnly\"),\n            \"close_position\": close_position,", "\"reduce_only\": False,\n            \"close_position\": close_position,"),
    ("orders: order side defaults to buy", "parse_orders.py", "\"side\": required(obj, \"side\"),\n            \"order_type\": required(obj, \"type\"),", "\"side\": \"BUY\",\n            \"order_type\": required(obj, \"type\"),"),
    ("orders: executed quantity ignored", "parse_orders.py", "\"executed_quantity\": required(obj, \"executedQty\"),", "\"executed_quantity\": 0,"),
    ("orders: symbol scope dropped", "parse_orders.py", "\"symbol_scope\": symbol_scope,", "\"symbol_scope\": None,"),
    # --- parse_market ---
    ("market: trading symbol failure skipped", "parse_market.py", "if status in {_STATUS_TRADING, _UNREADABLE_STATUS}:\n                raise", "if False:\n                raise"),
    ("market: any failure fails the read", "parse_market.py", "if status in {_STATUS_TRADING, _UNREADABLE_STATUS}:\n                raise", "if True:\n                raise"),
    ("market: none parsed accepted", "parse_market.py", "raise ParseFailure(\"symbols\", \"none_parsed\")", "pass"),
    ("market: min notional from the wrong filter", "parse_market.py", "\"min_notional\": required(notional, \"notional\"),", "\"min_notional\": required(price, \"tickSize\"),"),
    ("market: tick size from the precision", "parse_market.py", "\"tick_size\": required(price, \"tickSize\"),", "\"tick_size\": required(obj, \"pricePrecision\"),"),
    ("market: duplicate filter allowed", "parse_market.py", "raise ParseFailure(f\"filters.{kind}\", \"duplicate\")", "pass"),
    ("market: server time accepts bool", "parse_market.py", "if isinstance(value, bool) or not isinstance(value, int) or value <= 0:", "if not isinstance(value, int) or value <= 0:"),
    ("market: server time accepts zero", "parse_market.py", "or value <= 0:\n        raise ParseFailure(\"serverTime\"", "or value < 0:\n        raise ParseFailure(\"serverTime\""),
    # --- parsing ---
    ("parsing: floats instead of Decimal", "parsing.py", "parse_float=Decimal,", "parse_float=float,"),
    ("parsing: NaN accepted", "parsing.py", "parse_constant=_refuse_constant", "parse_constant=lambda _: 0"),
    ("parsing: flag accepts 1", "parsing.py", "if isinstance(value, bool):\n        return value\n    if value == \"true\":", "if isinstance(value, bool | int):\n        return bool(value)\n    if value == \"true\":"),
    ("parsing: strict flag accepts text", "parsing.py", "if not isinstance(value, bool):\n        raise ParseFailure(key, \"not_a_boolean\")", "if isinstance(value, str):\n        return value == \"true\""),
    ("parsing: unknown enum not recorded", "parsing.py", "if entry not in self.unknown and len(self.unknown) < UNKNOWN_VALUES_PER_RUN_MAX:\n                self.unknown.append(entry)", "pass"),
    ("parsing: failure text keeps the value", "parsing.py", "raise ParseFailure(f\"{where}.{location}\", str(first[\"type\"])) from None", "raise ParseFailure(f\"{where}.{location}\", str(first.get(\"input\", first[\"type\"]))) from None"),
    ("parsing: zero goodTillDate kept", "parsing.py", "(isinstance(value, int) and not isinstance(value, bool) and value == 0)", "False"),
    ("parsing: failure keeps the offending input", "parsing.py", "first = error.errors(include_input=False, include_url=False, include_context=False)[0]\n        location = \".\".join(str(part) for part in first[\"loc\"]) or where\n        raise ParseFailure(f\"{where}.{location}\", str(first[\"type\"])) from None", "first = error.errors(include_url=False, include_context=False)[0]\n        location = \".\".join(str(part) for part in first[\"loc\"]) or where\n        raise ParseFailure(f\"{where}.{location}\", str(first.get(\"input\", first[\"type\"]))) from None"),
    # --- budget ---
    ("budget: cap uses >=", "budget.py", "if self._used(now) + weight > cap:", "if self._used(now) + weight >= cap:"),
    ("budget: cap ignores the fraction", "budget.py", "return int(Decimal(limit_per_minute) * Decimal(str(fraction)))", "return limit_per_minute"),
    ("budget: protect is capped too", "budget.py", "if lane is not Lane.PROTECT:\n            if self._throttled_until is not None:", "if True:\n            if self._throttled_until is not None:"),
    ("budget: ban lets protect through", "budget.py", "if self._banned_until is not None:\n            raise BudgetRefusal(RefusalReason.BAN_ACTIVE, self._banned_until - now)", "if self._banned_until is not None and lane is not Lane.PROTECT:\n            raise BudgetRefusal(RefusalReason.BAN_ACTIVE, self._banned_until - now)"),
    ("budget: used takes the smaller", "budget.py", "return max(own, observation.value + newer)", "return min(own, observation.value + newer)"),
    ("budget: window boundary off by one", "budget.py", "while self._charges and now - self._charges[0].admitted_mono_ns >= window_ns:", "while self._charges and now - self._charges[0].admitted_mono_ns > window_ns:"),
    ("budget: refund removes everything", "budget.py", "self._charges = deque(c for c in self._charges if c.number != ticket.number)", "self._charges = deque()"),
    ("budget: ban shortened by a later one", "budget.py", "self._banned_until = max(self._banned_until or 0, now + seconds * NS_PER_S)", "self._banned_until = now + seconds * NS_PER_S"),
    ("budget: throttle shortened by a later one", "budget.py", "self._throttled_until = max(self._throttled_until or 0, now + seconds * NS_PER_S)", "self._throttled_until = now + seconds * NS_PER_S"),
    ("budget: retry-after not bounded below", "budget.py", "return min(max(retry_after_s, RETRY_AFTER_MINIMUM_S), BAN_MAXIMUM_S)", "return min(retry_after_s, BAN_MAXIMUM_S)"),
    ("budget: retry-after not bounded above", "budget.py", "return min(max(retry_after_s, RETRY_AFTER_MINIMUM_S), BAN_MAXIMUM_S)", "return max(retry_after_s, RETRY_AFTER_MINIMUM_S)"),
    ("budget: 429 default is the ban default", "budget.py", "seconds = _wait_seconds(retry_after_s, THROTTLE_DEFAULT_S)", "seconds = _wait_seconds(retry_after_s, BAN_MINIMUM_S)"),
    ("budget: observation never expires", "budget.py", "if self._observation is not None and now - self._observation.seen_mono_ns >= window_ns:\n            self._observation = None", "pass"),
    ("budget: late answer replaces newer", "budget.py", "                held is None\n                or ticket.number >= held.ticket_number\n                or now - held.seen_mono_ns >= window_ns", "                True"),
    ("budget: unknown pool still capped", "budget.py", "if self._limit is None:\n            return\n        cap", "if False:\n            return\n        cap"),
    # --- endpoints ---
    ("endpoints: positionSide/dual weight 1", "endpoints.py", "\"/fapi/v1/positionSide/dual\",\n    signed=True,\n    weight=30,", "\"/fapi/v1/positionSide/dual\",\n    signed=True,\n    weight=1,"),
    ("endpoints: openOrders all-symbol weight 1", "endpoints.py", "_WEIGHT_ALL_SYMBOLS_ORDERS: Final = 40", "_WEIGHT_ALL_SYMBOLS_ORDERS: Final = 1"),
    ("endpoints: account weight 1", "endpoints.py", "\"/fapi/v3/account\",\n    signed=True,\n    weight=5,", "\"/fapi/v3/account\",\n    signed=True,\n    weight=1,"),
    ("endpoints: time signed", "endpoints.py", "\"/fapi/v1/time\",\n    signed=False,", "\"/fapi/v1/time\",\n    signed=True,"),
    ("endpoints: balance unsigned", "endpoints.py", "\"/fapi/v3/balance\",\n    signed=True,", "\"/fapi/v3/balance\",\n    signed=False,"),
    ("endpoints: restrictions on the futures host", "endpoints.py", "host=HostKind.SPOT,", "host=HostKind.FUTURES,"),
    ("endpoints: v2 account path", "endpoints.py", "\"/fapi/v3/account\"", "\"/fapi/v2/account\""),
    ("endpoints: algo path typo", "endpoints.py", "\"/fapi/v1/openAlgoOrders\"", "\"/fapi/v1/openAlgoOrder\""),
    # --- settings ---
    ("settings: recv window unbounded", "settings.py", "gt=0, le=MAX_RECV_WINDOW_MS", "gt=0"),
    ("settings: transport cap ignores exchange info", "settings.py", "max_response_bytes=max(self.max_response_bytes, self.exchange_info_max_bytes),", "max_response_bytes=self.max_response_bytes,"),
    ("settings: spot origin not allowed", "settings.py", "if self.spot_origin is not None:\n            found.add(self.spot_origin)", "pass"),
    ("settings: total below waits accepted", "settings.py", "if self.total_ms < max(self.connect_ms, self.read_ms):", "if False:"),
    ("settings: loopback flag ignored", "settings.py", "allow_plaintext_loopback=allow_plaintext_loopback,", "allow_plaintext_loopback=True,"),
]


def prepare() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    (WORK / "tests" / "unit").mkdir(parents=True)
    shutil.copytree(ROOT / "src", WORK / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "pyproject.toml", WORK / "pyproject.toml")
    shutil.copy(ROOT / "tests" / "__init__.py", WORK / "tests" / "__init__.py")
    shutil.copy(ROOT / "tests" / "conftest.py", WORK / "tests" / "conftest.py")
    shutil.copy(ROOT / "tests" / "unit" / "__init__.py", WORK / "tests" / "unit" / "__init__.py")
    shutil.copytree(
        ROOT / "tests" / "unit" / "binance_read",
        WORK / "tests" / "unit" / "binance_read",
        ignore=shutil.ignore_patterns("__pycache__"),
    )


def run_tests() -> tuple[bool, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WORK / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(  # noqa: S603
        [str(PY), "-m", "pytest", "tests/unit/binance_read", "-p", "no:cacheprovider", "-q", "-x", "--no-header", "-m", "not probes and not soak"],
        cwd=WORK,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
        check=False,
    )
    tail = result.stdout.strip().splitlines()[-3:]
    return result.returncode == 0, " | ".join(tail)


def main() -> None:
    if len(sys.argv) > 1 and "," in sys.argv[1]:
        indices = [int(item) for item in sys.argv[1].split(",")]
    else:
        start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
        stop = int(sys.argv[2]) if len(sys.argv) > 2 else len(MUTANTS)
        indices = list(range(start, stop))
    prepare()
    clean_ok, clean_tail = run_tests()
    print("baseline:", "PASS" if clean_ok else "FAIL", clean_tail, flush=True)
    if not clean_ok:
        return
    survivors: list[str] = []
    for index in indices:
        label, name, old, new = MUTANTS[index]
        target = WORK / PKG / name
        original = (ROOT / PKG / name).read_text(encoding="utf-8")
        count = original.count(old)
        if count != 1:
            print(f"[{index}] SKIPPED (pattern occurs {count}x): {label}", flush=True)
            survivors.append(f"{index} SKIPPED {label}")
            continue
        target.write_text(original.replace(old, new), encoding="utf-8")
        started = time.perf_counter()
        try:
            passed, tail = run_tests()
        finally:
            target.write_text(original, encoding="utf-8")
        elapsed = time.perf_counter() - started
        verdict = "SURVIVED" if passed else "killed"
        print(f"[{index}] {verdict} ({elapsed:.0f}s): {label}", flush=True)
        if passed:
            survivors.append(f"{index} {label}")
    print("SURVIVORS:", survivors if survivors else "none", flush=True)


if __name__ == "__main__":
    main()
