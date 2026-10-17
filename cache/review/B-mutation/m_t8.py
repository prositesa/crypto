T8 = [
    "tests/unit/binance_market/test_market_endpoints.py",
    "tests/unit/binance_market/test_parse_market_rest.py",
    "tests/unit/binance_market/test_parse_market_rest_rejections.py",
    "tests/unit/binance_market/test_market_client.py",
    "tests/unit/binance_market/test_market_client_failures.py",
    "tests/unit/binance_market/test_market_client_loopback.py",
    "tests/unit/binance_market/test_shared_budgets.py",
    "tests/unit/binance_market/test_book_ticker_last_update_id.py",
    "tests/unit/binance_market/test_exchange_now.py",
]
EP = "src/trader/adapters/binance/market_endpoints.py"
PR = "src/trader/adapters/binance/parse_market_rest.py"
MC = "src/trader/adapters/binance/market_client.py"
AD = "src/trader/adapters/binance/adapter.py"

DEPTH_TABLE = "{5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}"


def m(id, file, old, new, what, tests=T8, **kw):
    d = {"id": id, "area": "T8", "file": file, "old": old, "new": new, "what": what, "tests": tests}
    d.update(kw)
    return d


MUTANTS = [
    m("T8-01", EP, DEPTH_TABLE, "{5: 2, 10: 2, 20: 2, 50: 2, 100: 10, 500: 10, 1000: 20}", "depth limit 100 charged 10 instead of 5"),
    m("T8-02", EP, DEPTH_TABLE, "{5: 2, 10: 2, 20: 2, 50: 5, 100: 5, 500: 10, 1000: 20}", "depth limit 50 charged 5 instead of 2"),
    m("T8-03", EP, DEPTH_TABLE, "{5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 10}", "depth limit 1000 charged 10 instead of 20"),
    m("T8-04", EP, "_WEIGHT_BOOK_ALL_SYMBOLS: Final = 5", "_WEIGHT_BOOK_ALL_SYMBOLS: Final = 2", "bookTicker all-symbol weight 5 -> 2"),
    m("T8-05", EP, "_WEIGHT_PREMIUM_ALL_SYMBOLS: Final = 10", "_WEIGHT_PREMIUM_ALL_SYMBOLS: Final = 5", "premiumIndex all-symbol weight 10 -> 5 (both hosts)"),
    m("T8-06", EP, "    weight=_WEIGHT_PREMIUM_ALL_SYMBOLS,\n    source=(\n        \"Phase 3 plan Appendix B: 10 flat on dapi", "    weight=1,\n    source=(\n        \"Phase 3 plan Appendix B: 10 flat on dapi", "dapi premiumIndex charged the live 1 instead of the doc 10"),
    m("T8-07", EP, "_WEIGHT_TRADING_SCHEDULE: Final = 5", "_WEIGHT_TRADING_SCHEDULE: Final = 1", "tradingSchedule weight 5 -> 1"),
    m("T8-08", EP, "    weight_header_reliable=False,\n)\nPREMIUM_INDEX", "    weight_header_reliable=True,\n)\nPREMIUM_INDEX", "dapi bookTicker header trusted"),
    m("T8-09", EP, "_WEIGHT_BOOK_ONE_SYMBOL: Final = 2", "_WEIGHT_BOOK_ONE_SYMBOL: Final = 5", "bookTicker one-symbol weight 2 -> 5"),
    m("T8-10", EP, "    return EXCHANGE_INFO if venue is ContractVenue.USD_M else COIN_M_EXCHANGE_INFO", "    return EXCHANGE_INFO", "COIN-M exchangeInfo sent to fapi"),
    m("T8-11", EP, "    weight=_WEIGHT_PREMIUM_ONE_SYMBOL_USD_M,", "    weight=_WEIGHT_PREMIUM_ALL_SYMBOLS,", "fapi premiumIndex with symbol charged 10"),
    m("T8-12", PR, "if type(value) is not str or not value or len(value) > MAX_DECIMAL_CHARS:", "if type(value) is not str or not value or len(value) >= MAX_DECIMAL_CHARS:", "number text of exactly 64 chars refused"),
    m("T8-13", PR, "pattern = _PLAIN_SIGNED_NUMBER if signed else _PLAIN_NUMBER", "pattern = _PLAIN_NUMBER if signed else _PLAIN_SIGNED_NUMBER", "signed/unsigned pattern swapped"),
    m("T8-14", PR, "if type(value) is not int or not 0 <= value <= MAX_INT64:", "if type(value) is not int or not 0 < value <= MAX_INT64:", "integer 0 refused (nextFundingTime 0 of a delivery contract)"),
    m("T8-15", PR, "if type(value) is not int or not 0 <= value <= MAX_INT64:", "if type(value) is not int or not 0 <= value < MAX_INT64:", "int64 max refused"),
    m("T8-16", PR, "if named is not None and named != symbol:", "if named is not None and named == symbol:", "depth: body symbol check inverted"),
    m("T8-17", PR, "            requested_limit=requested_limit,\n        )\n    except ValueError:\n        raise ParseFailure(\"depth\"", "            requested_limit=None,\n        )\n    except ValueError:\n        raise ParseFailure(\"depth\"", "H2-F6: snapshot forgets the requested limit"),
    m("T8-18", PR, "if len(row) != KLINE_SLOTS:", "if len(row) < KLINE_SLOTS:", "kline row with more than 12 slots accepted"),
    m("T8-19", PR, "if bars[index].open_time_ms <= bars[index - 1].open_time_ms:", "if bars[index].open_time_ms < bars[index - 1].open_time_ms:", "duplicate kline open time accepted"),
    m("T8-20", PR, "taker_buy_volume=_decimal(row[9], f\"{where}.takerBuyBase\"),\n            taker_buy_quote_volume=_decimal(row[10], f\"{where}.takerBuyQuote\"),", "taker_buy_volume=_decimal(row[10], f\"{where}.takerBuyBase\"),\n            taker_buy_quote_volume=_decimal(row[9], f\"{where}.takerBuyQuote\"),", "kline taker slots swapped"),
    m("T8-21", PR, "quote_volume=_decimal(row[7], f\"{where}.quoteVolume\"),\n            trades=_integer(row[8]", "quote_volume=_decimal(row[5], f\"{where}.quoteVolume\"),\n            trades=_integer(row[8]", "kline quote volume read from the base volume slot"),
    m("T8-22", PR, "            update_id=_field_integer(obj, \"lastUpdateId\", where),\n            event_ms=time_ms,", "            update_id=_field_integer(obj, \"lastUpdateId\", where) + 1,\n            event_ms=time_ms,", "REST top update id off by one"),
    m("T8-23", PR, "        if top.symbol in seen:\n            rejections.note(top.symbol, ParseFailure(\"bookTicker\", \"duplicate_symbol\"))\n            continue", "        if False:\n            rejections.note(top.symbol, ParseFailure(\"bookTicker\", \"duplicate_symbol\"))\n            continue", "duplicate book ticker symbol kept"),
    m("T8-24", PR, "    if not tops:\n        raise ParseFailure(\"bookTicker\", \"none_parsed\")", "    if False:\n        raise ParseFailure(\"bookTicker\", \"none_parsed\")", "book ticker answer with no usable row accepted"),
    m("T8-25", PR, "None if rate is None else _decimal(rate, f\"{where}.lastFundingRate\", signed=True)", "None if rate is None else _decimal(rate, f\"{where}.lastFundingRate\")", "negative funding rate refused"),
    m("T8-26", PR, "    if not ticks:\n        raise ParseFailure(\"premiumIndex\", \"none_parsed\")", "    if False:\n        raise ParseFailure(\"premiumIndex\", \"none_parsed\")", "mark answer with no usable row accepted"),
    m("T8-27", PR, "    if not sessions:\n        raise ParseFailure(\"marketSchedules\", \"none_parsed\")", "    if False:\n        raise ParseFailure(\"marketSchedules\", \"none_parsed\")", "schedule with no session accepted"),
    m("T8-28", PR, "            skipped.append(name)\n            rejections.note(name, failure)", "            rejections.note(name, failure)", "unreadable listing symbol no longer named in skipped_symbols"),
    m("T8-29", PR, "\"contract_size\": required(obj, \"contractSize\") if coin_m else None,", "\"contract_size\": None,", "COIN-M contractSize dropped"),
    m("T8-30", PR, "None if coin_m else _filter_value(filters, \"MIN_NOTIONAL\", \"notional\", needed=False)", "None", "USD-M min notional dropped"),
    m("T8-31", PR, "    if primary is not None:\n        return primary\n    return required(obj, _OTHER_STATUS_KEYS[venue])", "    return required(obj, _STATUS_KEYS[venue])", "status key fallback removed"),
    m("T8-32", PR, "        if kind in found:\n            raise ParseFailure(f\"filters.{kind}\", \"duplicate\")", "        if False:\n            raise ParseFailure(f\"filters.{kind}\", \"duplicate\")", "duplicate filter type accepted"),
    m("T8-33", PR, "        if len(self.samples) < MAX_SAMPLES:\n            self.samples.append(safe_sample(f\"{name}", "        if len(self.samples) <= MAX_SAMPLES:\n            self.samples.append(safe_sample(f\"{name}", "rejection samples capped at 4"),
    m("T8-34", PR, "    if isinstance(body, dict):\n        return [body]\n    return as_array(body, where)", "    return as_array(body, where)", "single-object (fapi) bulk answer refused"),
    m("T8-35", PR, "        if name is None:\n            raise ParseFailure(f\"symbols[{index}].symbol\", \"no_readable_symbol\")", "        if name is None:\n            continue", "listing entry without symbol silently dropped"),
    m("T8-36", MC, "    if rule == _RULE_BAN or http_status == HTTP_TEAPOT_BAN:\n        return MarketRestFault.BANNED", "    if rule == _RULE_BAN:\n        return MarketRestFault.BANNED", "HTTP 418 no longer BANNED"),
    m("T8-37", MC, "HTTP_WAF_LIMIT: Final = 403", "HTTP_WAF_LIMIT: Final = 404", "WAF 403 no longer THROTTLED"),
    m("T8-38", MC, "    if reason == FaultReason.DEADLINE_EXPIRED.value:\n        return MarketRestFault.TIMEOUT", "    if False:\n        return MarketRestFault.TIMEOUT", "deadline no longer TIMEOUT"),
    m("T8-39", MC, "        FaultReason.RESPONSE_TOO_LARGE.value,\n", "", "oversized body no longer UNREADABLE"),
    m("T8-40", MC, "HTTP_SERVER_ERROR_FIRST: Final = 500", "HTTP_SERVER_ERROR_FIRST: Final = 501", "HTTP 500 not a server error"),
    m("T8-41", MC, "        budget.refund(ticket)\n        return None if retry_after_s", "        return None if retry_after_s", "trial admission never refunded (weight leak)"),
    m("T8-42", MC, "return None if retry_after_s is None else retry_after_s * NS_PER_S", "return None if retry_after_s is None else retry_after_s * NS_PER_MS", "Retry-After seconds read as milliseconds"),
    m("T8-43", MC, "uncertainty_ms = (estimate.uncertainty_ns + NS_PER_MS - 1) // NS_PER_MS", "uncertainty_ms = estimate.uncertainty_ns // NS_PER_MS", "uncertainty rounded down instead of up"),
    m("T8-44", MC, "        if (\n            not estimate.usable_for_signing\n            or estimate.offset_ns is None", "        if (\n            False\n            or estimate.offset_ns is None", "unusable estimate accepted by exchange_now"),
    m("T8-45", MC, "if type(end_ms) is not int or not 0 < end_ms <= MAX_INT64:", "if type(end_ms) is not int or not 0 <= end_ms <= MAX_INT64:", "end_ms 0 accepted"),
    m("T8-46", MC, "            self._unreadable_answers += 1\n", "", "unreadable counter never incremented"),
    m("T8-47", MC, "        self._rejected_rows += parsed.rejected\n", "", "rejected rows never counted"),
    m("T8-48", MC, "        if len(self._samples) < MAX_SAMPLES:\n            self._samples.append", "        if len(self._samples) <= MAX_SAMPLES:\n            self._samples.append", "client samples capped at 4"),
    m("T8-49", MC, "        symbol_given = any(name == SYMBOL_PARAM for name, _ in params)", "        symbol_given = False", "weight of a symbol call computed as without symbol"),
    m("T8-50", MC, "        if until is not None:\n            params.append((END_TIME_PARAM, str(until)))", "        if until is None:\n            params.append((END_TIME_PARAM, str(until)))", "endTime param not sent"),
    m("T8-51", MC, "if not all(char.isalnum() or char in SYMBOL_EXTRA_CHARS for char in checked):", "if not all(char.isalnum() or True for char in checked):", "symbol character check removed"),
    m("T8-52", MC, "                retry_after_ns=CLOCK_RETRY_NS,", "                retry_after_ns=None,", "clock refusal without a wait"),
    m("T8-53", MC, "        self._faults[fault] = self._faults.get(fault, 0) + 1", "        self._faults[fault] = 1", "fault counter saturates at 1"),
    m("T8-54", MC, "OutcomeClass.AUTH_OR_CLOCK: MarketRestFault.REJECTED,", "OutcomeClass.AUTH_OR_CLOCK: MarketRestFault.UNREADABLE,", "AUTH_OR_CLOCK mapped to UNREADABLE"),
    m("T8-55", AD, "    if budgets[HostKind.COIN_M] is not budgets[HostKind.FUTURES]:", "    if False:", "unshared COIN-M budget accepted"),
    m("T8-56", AD, "            HostKind.COIN_M: futures_budget,\n        }\n    )\n\n\ndef _checked", "            HostKind.COIN_M: WeightBudget(clock, limit_per_minute=settings.ip_weight_limit_per_minute, non_protect_fraction=settings.ip_weight_fraction),\n        }\n    )\n\n\ndef _checked", "default budgets: COIN-M gets its own pool"),
    m("T8-57", AD, "    if set(budgets) != set(HostKind):", "    if False:", "budgets lacking a host accepted"),
]
