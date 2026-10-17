"""Mutation runner for the T8 files, on the COPY only. Each mutant: exact text replacement in one
file, run the given test paths with -x, restore the file byte for byte."""
import hashlib
import subprocess
import sys
import time
from pathlib import Path

WORK = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\work")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
EP = "src/trader/adapters/binance/market_endpoints.py"
MC = "src/trader/adapters/binance/market_client.py"
PM = "src/trader/adapters/binance/parse_market_rest.py"
AD = "src/trader/adapters/binance/adapter.py"
PS = "src/trader/adapters/binance/parse_market.py"
CD = "src/trader_domain/candles.py"
EN = "src/trader/adapters/binance/endpoints.py"
CL = "src/trader/adapters/binance/client.py"
BU = "src/trader/adapters/binance/budget.py"

TESTS = ["tests/unit/binance_market", "tests/unit/binance_read/test_scope_law.py",
         "tests/unit/binance_read/test_budget.py"]

MUTANTS = [
    # --- endpoints
    ("E01 depth 100 -> 10", EP, "{5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}", "{5: 2, 10: 2, 20: 2, 50: 2, 100: 10, 500: 10, 1000: 20}"),
    ("E02 depth 1000 -> 10", EP, "500: 10, 1000: 20}", "500: 10, 1000: 10}"),
    ("E03 depth 500 -> 20", EP, "100: 5, 500: 10, 1000: 20}", "100: 5, 500: 20, 1000: 20}"),
    ("E04 depth 50 -> 5", EP, "50: 2, 100: 5", "50: 5, 100: 5"),
    ("E05 dapi depth path = fapi", EP, '"/dapi/v1/depth" if coin_m else "/fapi/v1/depth"', '"/fapi/v1/depth" if coin_m else "/fapi/v1/depth"'),
    ("E06 dapi klines path = fapi", EP, '"/dapi/v1/klines" if coin_m else "/fapi/v1/klines"', '"/fapi/v1/klines" if coin_m else "/fapi/v1/klines"'),
    ("E07 coin_m bookTicker header reliable", EP, "    weight_header_reliable=False,\n)\nPREMIUM_INDEX", "    weight_header_reliable=True,\n)\nPREMIUM_INDEX"),
    ("E08 dapi premiumIndex weight 1", EP, "    host=HostKind.COIN_M,\n    weight=_WEIGHT_PREMIUM_ALL_SYMBOLS,", "    host=HostKind.COIN_M,\n    weight=1,"),
    ("E09 fapi premium w/o symbol 1", EP, "weight_without_symbol=_WEIGHT_PREMIUM_ALL_SYMBOLS,\n    source=(\n        \"Phase 3 plan Appendix B: 10 without a symbol (927", "weight_without_symbol=1,\n    source=(\n        \"Phase 3 plan Appendix B: 10 without a symbol (927"),
    ("E10 tradingSchedule 10", EP, "_WEIGHT_TRADING_SCHEDULE: Final = 5", "_WEIGHT_TRADING_SCHEDULE: Final = 10"),
    ("E11 coin_m bookTicker all = 2", EP, "weight_without_symbol=_WEIGHT_BOOK_ALL_SYMBOLS,\n    source=(\n        \"BX-RL-02 and plan D11", "weight_without_symbol=2,\n    source=(\n        \"BX-RL-02 and plan D11"),
    ("E12 market rows lane RECON", EP, "lane=Lane.DATA,", "lane=Lane.RECON,"),
    ("E13 coin_m exchangeInfo cap ORDINARY", EP, "    weight=_WEIGHT_EXCHANGE_INFO,\n    cap=ResponseCap.EXCHANGE_INFO,\n    source=\"BX-FLT-01, BX section 4.2; 30", "    weight=_WEIGHT_EXCHANGE_INFO,\n    cap=ResponseCap.ORDINARY,\n    source=\"BX-FLT-01, BX section 4.2; 30"),
    ("E14 rows signed", EP, "signed=False,", "signed=True,"),
    ("E15 klines rows host swapped", EP, "coin_m = host is HostKind.COIN_M\n    return _row(\n        f\"{'coin_m_' if coin_m else ''}klines_w{weight}\",", "coin_m = host is HostKind.FUTURES\n    return _row(\n        f\"{'coin_m_' if coin_m else ''}klines_w{weight}\","),
    ("E16 kline tier 99->100", CD, "((99, 1), (499, 2), (1_000, 5))", "((100, 1), (499, 2), (1_000, 5))"),
    ("E17 kline tier 499->500", CD, "((99, 1), (499, 2), (1_000, 5))", "((99, 1), (500, 2), (1_000, 5))"),
    ("E18 kline tier 1000->1001", CD, "((99, 1), (499, 2), (1_000, 5))", "((99, 1), (499, 2), (1_001, 5))"),
    ("E19 kline above 10->5", CD, "_KLINE_WEIGHT_ABOVE: Final = 10", "_KLINE_WEIGHT_ABOVE: Final = 5"),
    ("E20 phase2 BOOK_TICKER reliable", EN, "    evidence=EvidenceTag.VERIFIED,\n    weight_header_reliable=False,\n)\nACCOUNT", "    evidence=EvidenceTag.VERIFIED,\n    weight_header_reliable=True,\n)\nACCOUNT"),
    # --- client
    ("C01 symbol check off", MC, "    try:\n        checked = _SYMBOL.validate_python(symbol, strict=True)\n    except ValidationError:\n        raise ValueError(\"not a valid exchange symbol\") from None\n    if not all(", "    checked = symbol\n    if False and not all("),
    ("C02 depth limit param wrong", MC, "(LIMIT_PARAM, str(limit))))\n        return self._whole(\n            endpoint, lambda: parse_depth_snapshot", "(LIMIT_PARAM, str(limit + 1))))\n        return self._whole(\n            endpoint, lambda: parse_depth_snapshot"),
    ("C03 klines pair instead of symbol", MC, "params = [(SYMBOL_PARAM, name), (INTERVAL_PARAM, frame)", "params = [(\"pair\", name), (INTERVAL_PARAM, frame)"),
    ("C04 klines endTime name", MC, "params.append((END_TIME_PARAM, str(until)))", "params.append((\"end_time\", str(until)))"),
    ("C05 forming bar kept", MC, "bars=split.closed,", "bars=split.closed + split.forming,"),
    ("C06 forming_dropped always False", MC, "forming_dropped=split.forming_dropped,", "forming_dropped=False,"),
    ("C07 exchange time read after request", MC, "        now = self._exchange_time(endpoint.name)\n        params = [(SYMBOL_PARAM, name), (INTERVAL_PARAM, frame), (LIMIT_PARAM, str(limit))]\n        if until is not None:\n            params.append((END_TIME_PARAM, str(until)))\n        payload = await self._get(endpoint, tuple(params))\n", "        params = [(SYMBOL_PARAM, name), (INTERVAL_PARAM, frame), (LIMIT_PARAM, str(limit))]\n        if until is not None:\n            params.append((END_TIME_PARAM, str(until)))\n        payload = await self._get(endpoint, tuple(params))\n        now = self._exchange_time(endpoint.name)\n"),
    ("C08 retry once in _get", MC, "        try:\n            return await self._client.get(endpoint, params)\n        except ExchangeReadError as error:\n            raise self._translate(endpoint, error, symbol_given=symbol_given) from None",
     "        try:\n            try:\n                return await self._client.get(endpoint, params)\n            except ExchangeReadError:\n                return await self._client.get(endpoint, params)\n        except ExchangeReadError as error:\n            raise self._translate(endpoint, error, symbol_given=symbol_given) from None"),
    ("C09 418 -> THROTTLED", MC, "    if rule == _RULE_BAN or http_status == HTTP_TEAPOT_BAN:\n        return MarketRestFault.BANNED", "    if rule == _RULE_BAN:\n        return MarketRestFault.BANNED"),
    ("C10 trial ticket not refunded", MC, "        budget.refund(ticket)\n        return None if retry_after_s is None", "        return None if retry_after_s is None"),
    ("C11 wait_ns always None", MC, "        except BudgetRefusal as refusal:\n            return refusal.retry_after_ns", "        except BudgetRefusal as refusal:\n            return None"),
    ("C12 403 not throttled", MC, "or http_status == HTTP_WAF_LIMIT:", "or False:"),
    ("C13 unreadable not counted", MC, "            self._unreadable_answers += 1\n", "            pass\n"),
    ("C14 listing stamped before request", MC, "        endpoint = self._local(\"exchange_info\", lambda: exchange_info_endpoint(_venue(venue)))\n        payload = await self._get(endpoint)\n        fetched_utc_ns = self._clock.now_utc_ns()", "        endpoint = self._local(\"exchange_info\", lambda: exchange_info_endpoint(_venue(venue)))\n        fetched_utc_ns = self._clock.now_utc_ns()\n        payload = await self._get(endpoint)"),
    ("C15 depth requested_limit dropped", MC, "parse_depth_snapshot(payload, symbol=name, requested_limit=limit)", "parse_depth_snapshot(payload, symbol=name, requested_limit=1000)"),
    ("C16 rejected rows not counted", MC, "        self._rejected_rows += parsed.rejected\n", "        pass\n"),
    ("C17 samples unbounded", MC, "        if len(self._samples) < MAX_SAMPLES:\n            self._samples.append(safe_sample(text))", "        self._samples.append(safe_sample(text))"),
    ("C18 faults not counted", MC, "        self._faults[fault] = self._faults.get(fault, 0) + 1\n", "        pass\n"),
    ("C19 clock unusable -> use 0", MC, "        except ClockOffsetUnavailableError:\n            raise self._fail(\n                MarketRestFault.BUDGET_REFUSED,\n                operation,\n                RULE_NO_EXCHANGE_CLOCK,\n                retry_after_ns=CLOCK_RETRY_NS,\n            ) from None", "        except ClockOffsetUnavailableError:\n            return ExchangeNow(now_ms=0, uncertainty_ms=0)"),
    ("C20 server error mapping lost", MC, "    if http_status is not None and http_status >= HTTP_SERVER_ERROR_FIRST:\n        return MarketRestFault.SERVER_ERROR\n    return MarketRestFault.UNREADABLE", "    return MarketRestFault.UNREADABLE"),
    ("C21 TransportClosed not mapped", MC, "        except TransportClosedError:\n            raise self._fail(\n                MarketRestFault.UNREACHABLE, endpoint.name, RULE_TRANSPORT_CLOSED\n            ) from None", "        except TransportClosedError:\n            raise"),
    ("C22 cap rule -> THROTTLED", MC, "    if rule == _RULE_CAP:\n        return MarketRestFault.BUDGET_REFUSED", "    if rule == _RULE_CAP:\n        return MarketRestFault.THROTTLED"),
    ("C23 uncertainty rounding down", MC, "uncertainty_ms = (estimate.uncertainty_ns + NS_PER_MS - 1) // NS_PER_MS", "uncertainty_ms = estimate.uncertainty_ns // NS_PER_MS"),
    ("C24 venue not validated (listing)", MC, "lambda: exchange_info_endpoint(_venue(venue))", "lambda: exchange_info_endpoint(venue)"),
    ("C25 end_ms bool accepted", MC, "if type(end_ms) is not int or not 0 < end_ms <= MAX_INT64:", "if not isinstance(end_ms, int) or not 0 < end_ms <= MAX_INT64:"),
    # --- parsers
    ("P01 exponent allowed", PM, r'_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?")', r'_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?")'),
    ("P02 12 slots not enforced", PM, "    if len(row) != KLINE_SLOTS:\n        raise ParseFailure(where, \"not_12_slots\")\n", "    if len(row) < 11:\n        raise ParseFailure(where, \"not_12_slots\")\n"),
    ("P03 klines order not checked", PM, "        if bars[index].open_time_ms <= bars[index - 1].open_time_ms:", "        if False:"),
    ("P04 depth symbol mismatch ignored", PM, "    if named is not None and named != symbol:", "    if False:"),
    ("P05 object row not accepted", PM, "    if isinstance(body, dict):\n        return [body]\n    return as_array(body, where)", "    return as_array(body, where)"),
    ("P06 duplicate book row kept (no check)", PM, "        if top.symbol in seen:\n            rejections.note(top.symbol, ParseFailure(\"bookTicker\", \"duplicate_symbol\"))\n            continue\n", ""),
    ("P07 skipped symbols not named", PM, "            skipped.append(name)\n", "            pass\n"),
    ("P08 status fallback removed", PM, "    return required(obj, _OTHER_STATUS_KEYS[venue])", "    raise ParseFailure(\"status\", \"missing\")"),
    ("P09 signed numbers everywhere", PM, "    pattern = _PLAIN_SIGNED_NUMBER if signed else _PLAIN_NUMBER", "    pattern = _PLAIN_SIGNED_NUMBER"),
    ("P10 book update_id from time", PM, 'update_id=_field_integer(obj, "lastUpdateId", where),', 'update_id=time_ms,'),
    ("P11 unknown group parsed as skip->kept", PM, '    if group is None:\n        raise ParseFailure(where, "unknown_group")', '    if False:\n        raise ParseFailure(where, "unknown_group")'),
    ("P12 depth requested_limit dropped", PM, "            requested_limit=requested_limit,\n        )\n    except ValueError:", "            requested_limit=None,\n        )\n    except ValueError:"),
    ("P13 listing none parsed ok", PM, '    if not records:\n        raise ParseFailure("symbols", "none_parsed")', "    pass"),
    ("P14 book none parsed ok", PM, '    if not tops:\n        raise ParseFailure("bookTicker", "none_parsed")', "    pass"),
    ("P15 coin-m contract size not read", PM, '"contract_size": required(obj, "contractSize") if coin_m else None,', '"contract_size": required(obj, "contractSize") if False else None,'),
    ("P16 funding rate signed off", PM, 'else _decimal(rate, f"{where}.lastFundingRate", signed=True)', 'else _decimal(rate, f"{where}.lastFundingRate")'),
    ("P17 decimal length cap off", PM, "or len(value) > MAX_DECIMAL_CHARS:", ":"),
    ("P18 integer bool accepted", PM, "    if type(value) is not int or not 0 <= value <= MAX_INT64:", "    if not isinstance(value, int) or not 0 <= value <= MAX_INT64:"),
    ("P19 text type loosened", PM, "    if type(value) is not str or not value:\n        raise ParseFailure(where, \"not_text\")", "    if not value:\n        raise ParseFailure(where, \"not_text\")"),
    ("P20 duplicate filter allowed", PM, "        if kind in found:\n            raise ParseFailure(f\"filters.{kind}\", \"duplicate\")\n", ""),
    ("P21 sample not rejection-noted", PM, "            rejections.note(name, failure)\n    if not records:", "            pass\n    if not records:"),
    ("P22 level pair type loosened", PM, "if type(pair) is not list or len(pair) != LEVEL_FIELDS:", "if len(pair) < LEVEL_FIELDS:"),
    ("P23 symbols no readable name tolerated", PM, '            raise ParseFailure(f"symbols[{index}].symbol", "no_readable_symbol")', "            continue"),
    # --- adapter sharing
    ("A01 budgets coin_m separate", AD, "            HostKind.COIN_M: futures_budget,\n        }\n    )\n\n\ndef _checked_budgets", "            HostKind.COIN_M: WeightBudget(clock, limit_per_minute=settings.ip_weight_limit_per_minute, non_protect_fraction=settings.ip_weight_fraction),\n        }\n    )\n\n\ndef _checked_budgets"),
    ("A02 checked_budgets no same-object check", AD, "    if budgets[HostKind.COIN_M] is not budgets[HostKind.FUTURES]:", "    if False:"),
    ("A03 budgets argument ignored", AD, "default_budgets(settings, clock) if budgets is None else _checked_budgets(budgets)", "default_budgets(settings, clock)"),
    ("A04 checked_budgets host set", AD, "    if set(budgets) != set(HostKind):", "    if False:"),
    ("B01 book last_update_id not read", PS, '"last_update_id": optional(obj, "lastUpdateId"),', '"last_update_id": None,'),
    # --- shared read client behaviours
    ("R01 failed call refunded (any fault)", CL, "        except TransportFault as fault:\n            if not fault.request_may_have_been_sent:\n                budget.refund(ticket)", "        except TransportFault as fault:\n            if True:\n                budget.refund(ticket)"),
    ("R02 header adopted for unreliable endpoint", CL, "weight_header_reliable=endpoint.weight_header_reliable,", "weight_header_reliable=True,"),
    ("R03 429 not recorded", CL, "            applied = budget.record_throttle(HTTP_TOO_MANY_REQUESTS, retry_after)\n        return None if retry_after is None else applied\n\n    def _apply_class", "            applied = 0\n        return None if retry_after is None else applied\n\n    def _apply_class"),
    ("R04 ban only on this host", CL, "            for other in self._budgets.values():\n                if other is not budget:\n                    other.ban(retry_after)", "            pass"),
    ("R05 retry-after ignored", CL, "    retry_after = _retry_after_seconds(response)\n        if response.status == HTTP_TEAPOT_BAN:", "    retry_after = None\n        if response.status == HTTP_TEAPOT_BAN:"),
]


def sha(b):
    return hashlib.sha256(b).hexdigest()[:12]


def run(tests, timeout=240):
    cmd = [PY, "-X", "utf8", "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider", f"--rootdir={WORK}"]
    env = {**__import__("os").environ, "PYTHONPATH": f"{WORK / 'src'};{WORK}"}
    try:
        p = subprocess.run(cmd, cwd=WORK, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "TIMEOUT"
    tail = [ln for ln in p.stdout.strip().splitlines() if ln.strip()][-3:]
    return p.returncode, " | ".join(tail)[-300:]


def main(selection=None):
    originals = {}
    results = []
    for label, rel, old, new in MUTANTS:
        if selection and not any(label.startswith(s) for s in selection):
            continue
        path = WORK / rel
        if rel not in originals:
            originals[rel] = path.read_bytes()
        original = originals[rel]
        text = original.decode("utf-8")
        count = text.count(old)
        if count != 1:
            results.append((label, "NOT APPLIED (matches=%d)" % count, ""))
            print(f"{label:48s} NOT APPLIED (matches={count})", flush=True)
            continue
        mutated = text.replace(old, new, 1)
        if mutated == text:
            results.append((label, "NO-OP MUTANT", ""))
            print(f"{label:48s} NO-OP mutant (identical text)", flush=True)
            continue
        t0 = time.time()
        try:
            path.write_bytes(mutated.encode("utf-8"))
            code, tail = run(TESTS)
        finally:
            path.write_bytes(original)
        status = "KILLED" if code not in (0, None) else ("SURVIVED" if code == 0 else "TIMEOUT")
        results.append((label, status, tail))
        print(f"{label:48s} {status:9s} {time.time() - t0:5.1f}s {tail[-110:] if status != 'KILLED' else ''}", flush=True)
    for rel, original in originals.items():
        assert sha((WORK / rel).read_bytes()) == sha(original), f"{rel} not restored"
    print("restored all; survivors:", [r[0] for r in results if r[1] not in ("KILLED",)])


if __name__ == "__main__":
    main(sys.argv[1:] or None)
