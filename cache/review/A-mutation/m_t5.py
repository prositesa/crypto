"""T5 mutants: contract_family.py, market_models.py, market_ports.py."""

CF = "src/trader_domain/contract_family.py"
MM = "src/trader_domain/market_models.py"
MP = "src/trader_domain/market_ports.py"
TESTS = [
    "tests/unit/domain/test_contract_family.py",
    "tests/unit/domain/test_market_models.py",
    "tests/unit/domain/test_market_ports.py",
]


def mk(file, mid, old, new, what, nth=None):
    return {"id": mid, "area": "T5", "file": file, "old": old, "new": new, "what": what, "tests": TESTS, "nth": nth}


def f(*a, **k):
    return mk(CF, *a, **k)


def mm(*a, **k):
    return mk(MM, *a, **k)


def mp(*a, **k):
    return mk(MP, *a, **k)


MUTANTS = [
    f("F01", "        (ContractVenue.USD_M, ContractType.PERPETUAL): (\n            ContractFamily.CRYPTO_PERPETUAL,", "        (ContractVenue.USD_M, ContractType.PERPETUAL): (\n            ContractFamily.QUARTERLY_DELIVERY,", "USD-M perpetual classed as quarterly"),
    f("F02", "_CRYPTO_UNDERLYINGS: Final = frozenset({UnderlyingKind.COIN, UnderlyingKind.INDEX})", "_CRYPTO_UNDERLYINGS: Final = frozenset({UnderlyingKind.COIN, UnderlyingKind.INDEX, UnderlyingKind.EQUITY})", "a perpetual on a stock is a crypto perpetual"),
    f("F03", "        UnderlyingKind.FX,\n        UnderlyingKind.PREMARKET,\n    }", "        UnderlyingKind.FX,\n    }", "PREMARKET not a TradFi underlying"),
    f("F04", "_TRADIFI_UNDERLYINGS: Final = frozenset(\n    {\n        UnderlyingKind.EQUITY,", "_TRADIFI_UNDERLYINGS: Final = frozenset(\n    {\n        UnderlyingKind.COIN,\n        UnderlyingKind.EQUITY,", "a TradFi perpetual on a coin accepted"),
    f("F05", "_COIN_ONLY: Final = frozenset({UnderlyingKind.COIN})", "_COIN_ONLY: Final = frozenset({UnderlyingKind.COIN, UnderlyingKind.INDEX})", "a quarterly on an index accepted"),
    f("F06", "        ContractFamily.CRYPTO_PERPETUAL,\n        ContractFamily.TRADIFI_PERPETUAL,\n    }\n)\n\n\ndef classify_contract", "        ContractFamily.CRYPTO_PERPETUAL,\n    }\n)\n\n\ndef classify_contract", "TradFi perpetual may differ from its pair"),
    f("F07", "    if pair is not None:\n        is_own_pair = pair == symbol", "    if False:\n        is_own_pair = pair == symbol", "pair/symbol sanity check skipped"),
    f("F08", "        except ValueError:\n            return SymbolStatus.UNKNOWN\n    return SymbolStatus.UNKNOWN", "        except ValueError:\n            return SymbolStatus.TRADING\n    return SymbolStatus.UNKNOWN", "unknown status text is TRADING"),
    f("F09", "    return SymbolStatus.UNKNOWN\n\n\ndef parse_session_group", "    return SymbolStatus.TRADING\n\n\ndef parse_session_group", "a non-text status is TRADING"),
    f("F10", "        return self.status is SymbolStatus.TRADING", "        return self.status is not SymbolStatus.TRADING", "is_trading inverted"),
    f("F11", "        ContractFamily.COIN_M_DELIVERY: \"COIN-M\",", "        ContractFamily.COIN_M_DELIVERY: \"quarterly\",", "COIN-M delivery user group"),
    f("F12", "    {ContractFamily.QUARTERLY_DELIVERY, ContractFamily.COIN_M_DELIVERY}", "    {ContractFamily.QUARTERLY_DELIVERY}", "COIN-M delivery is not a delivery"),
    f("F13", "        return self.venue is ContractVenue.COIN_M\n", "        return self.venue is ContractVenue.USD_M\n", "is_inverse inverted"),
    f("F14", "            return _ARITHMETIC.multiply(qty, self.contract_size)\n        return _ARITHMETIC.multiply(price, qty)", "            return _ARITHMETIC.multiply(price, qty)\n        return _ARITHMETIC.multiply(price, qty)", "inverse notional uses the price"),
    f("F15", "quantize(COIN_VALUE_QUANTUM, rounding=ROUND_DOWN, context=_ARITHMETIC)", "quantize(COIN_VALUE_QUANTUM, rounding=ROUND_HALF_UP, context=_ARITHMETIC)", "coin value rounds instead of cutting"),
    f("F16", "COIN_VALUE_QUANTUM: Final = Decimal(\"1E-8\")", "COIN_VALUE_QUANTUM: Final = Decimal(\"1E-7\")", "coin value at 7 decimals"),
    f("F17", "if self.max_price > 0 and self.min_price > self.max_price:", "if self.max_price > 0 and self.min_price >= self.max_price:", "min_price == max_price refused"),
    f("F18", "        if self.venue is ContractVenue.COIN_M and self.contract_size is None:\n            raise ValueError(\"a COIN-M contract needs its contract size\")", "        if False:\n            raise ValueError(\"a COIN-M contract needs its contract size\")", "COIN-M without contract size accepted"),
    f("F19", "        if (up is None) != (down is None):\n            raise ValueError(\"percent_price_up and percent_price_down come together\")", "        if False:\n            raise ValueError(\"percent_price_up and percent_price_down come together\")", "one percent price bound alone accepted"),
    f("F20", "if up is not None and down is not None and down > up:", "if up is not None and down is not None and down >= up:", "down == up refused"),
    f("F21", "    return text.rstrip(\"0\").rstrip(\".\") if \".\" in text else text", "    return text.rstrip(\"0\").rstrip(\".\")", "decimal_text strips zeros of an integer"),
    f("F22", "    if value <= 0:\n        raise ValueError(\"must be greater than zero\")", "    if value < 0:\n        raise ValueError(\"must be greater than zero\")", "contract size 0 accepted"),
    f("F23", "        return None if group is SessionGroup.NONE else group", "        return group", "NONE is a schedule key"),
    f("F24", "        return _SESSION_GROUPS.get(self, SessionGroup.NONE)", "        return _SESSION_GROUPS.get(self, SessionGroup.EQUITY)", "default session group is EQUITY"),
    f("F25", "    if not isinstance(qty_value, Decimal) or not qty_value.is_finite() or qty_value < 0:", "    if not isinstance(qty_value, Decimal) or not qty_value.is_finite() or qty_value <= 0:", "zero quantity refused"),
    f("F26", "    if not isinstance(price_value, Decimal) or not price_value.is_finite() or price_value <= 0:", "    if not isinstance(price_value, Decimal) or not price_value.is_finite() or price_value < 0:", "zero price accepted (division by zero)"),
    f("F27", "        if self.contract_size is None:\n            return qty", "        if self.contract_size is not None:\n            return qty", "coin_value inverted"),
    f("F28", "        if self.venue is ContractVenue.USD_M and self.contract_size is not None:\n            raise ValueError(\"a USD-M contract has no contract size\")", "        if False:\n            raise ValueError(\"a USD-M contract has no contract size\")", "USD-M contract size accepted"),
    f("F29", "    if not isinstance(number, Decimal) or not number.is_finite():\n        raise ValueError(\"only a finite Decimal has a canonical text\")", "    if not isinstance(number, Decimal):\n        raise ValueError(\"only a finite Decimal has a canonical text\")", "decimal_text accepts NaN"),
    mm("M01", "return self.bid > 0 and self.ask > 0 and self.bid >= self.ask", "return self.bid > 0 and self.ask > 0 and self.bid > self.ask", "locked top is not crossed"),
    mm("M02", "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "return self.bid > 0 and self.ask > 0 and (self.bid_qty > 0 or self.ask_qty > 0)", "two-sided needs one quantity only"),
    mm("M03", "_HALF: Final = Decimal(2)", "_HALF: Final = Decimal(1)", "mid is the sum"),
    mm("M04", "gap = _BPS_CONTEXT.subtract(self.ask, self.bid)", "gap = _BPS_CONTEXT.subtract(self.bid, self.ask)", "spread sign flipped"),
    mm("M05", "_BPS_PER_UNIT: Final = Decimal(10_000)", "_BPS_PER_UNIT: Final = Decimal(1_000)", "bps scale"),
    mm("M06", "        if self.bid <= 0 or self.ask <= 0:\n            return None\n        return _BPS_CONTEXT.divide", "        if self.bid < 0 or self.ask < 0:\n            return None\n        return _BPS_CONTEXT.divide", "mid of a zero bid"),
    mm("M07", "        return self.start_ms <= moment_ms < self.end_ms", "        return self.start_ms <= moment_ms <= self.end_ms", "session end inclusive"),
    mm("M08", "None if self.start_ms <= self.end_ms else \"start_ms is after end_ms\"", "None if self.start_ms < self.end_ms else \"start_ms is after end_ms\"", "empty session refused"),
    mm("M09", "return matches[0] if len(matches) == 1 else None", "return matches[0] if len(matches) >= 1 else None", "ambiguous schedule guessed"),
    mm("M10", "    if len(cleaned) <= limit:\n        return cleaned", "    if len(cleaned) < limit:\n        return cleaned", "sample at the limit is cut"),
    mm("M11", "return cleaned[: max(limit - 3, 0)] + \"...\"", "return cleaned[:limit] + \"...\"", "sample longer than the limit"),
    mm("M12", "char if char.isprintable() and (char == \" \" or not char.isspace()) else \"?\"", "char if char.isprintable() else \"?\"", "plain space rule dropped"),
    mm("M13", "    return StreamHost.FSTREAM if venue is ContractVenue.USD_M else coinm_host", "    return coinm_host", "USD-M follows the COIN-M host"),
    mm("M14", "        if self.close_time_ms < self.open_time_ms:\n            raise ValueError(\"close_time_ms is before open_time_ms\")", "        if self.close_time_ms <= self.open_time_ms:\n            raise ValueError(\"close_time_ms is before open_time_ms\")", "kline bar close == open refused"),
    mm("M15", "        if len(self.bars) > self.requested_limit:", "        if len(self.bars) >= self.requested_limit:", "full page refused"),
    mm("M16", "if any(later <= earlier for earlier, later in pairwise(opens)):", "if any(later < earlier for earlier, later in pairwise(opens)):", "duplicate open time in a page accepted"),
    mm("M17", "        if not _unique_symbols(self.tops):\n            raise ValueError(\"a symbol appears twice in the book tickers\")", "        if False:\n            raise ValueError(\"a symbol appears twice in the book tickers\")", "duplicate symbol in book batch"),
    mm("M18", "        if any(top.source is not DataSource.REST for top in self.tops):", "        if False:", "stream top in a REST batch"),
    mm("M19", "        if any(record.venue is not self.venue for record in self.records):\n            raise ValueError(\"a record belongs to another venue\")", "        if False:\n            raise ValueError(\"a record belongs to another venue\")", "listing accepts another venue"),
    mm("M20", "        return frozenset(self._index) | frozenset(self.skipped_symbols)", "        return frozenset(self._index)", "skipped symbols not listed"),
    mm("M21", "            if (part is None) != (reading is None):", "            if False:", "component and reading may part"),
    mm("M22", "        if self.top is not None and self.top.symbol != self.record.symbol:", "        if False:", "top of another symbol"),
    mm("M23", "        or len(value) > SYMBOL_MAX_LENGTH\n        or any(not char.isprintable() or char.isspace() for char in value)\n    ):\n        return \"symbol is not a valid exchange symbol\"\n    return None\n\n\ndef _instance_fault", "        or len(value) >= SYMBOL_MAX_LENGTH\n        or any(not char.isprintable() or char.isspace() for char in value)\n    ):\n        return \"symbol is not a valid exchange symbol\"\n    return None\n\n\ndef _instance_fault", "symbol length off by one"),
    mm("M24", "    if type(value) is not int or not 0 <= value <= MAX_INT64:\n        return f\"{name} must be an int from 0 to {MAX_INT64}\"", "    if type(value) is not int or not 0 < value <= MAX_INT64:\n        return f\"{name} must be an int from 0 to {MAX_INT64}\"", "zero int refused"),
    mm("M25", "else _decimal_fault(\"funding_rate\", self.funding_rate, signed=True),", "else _decimal_fault(\"funding_rate\", self.funding_rate),", "negative funding rate refused"),
    mm("M26", "            return SessionType(text.strip())\n        except ValueError:\n            return SessionType.UNKNOWN", "            return SessionType(text.strip())\n        except ValueError:\n            return SessionType.NO_TRADING", "unknown session type is NO_TRADING"),
    mm("M27", "            if sum(1 for _ in [])", "            if sum(1 for _ in [])", "noop"),
    mm("M28", "                None\n                if self.group is not SessionGroup.NONE\n                else \"group must be one of the six schedule keys\",", "                None,", "NONE group accepted in a session"),
    mm("M29", "        if set(self.skipped_symbols) & set(names):", "        if False:", "symbol both read and skipped"),
    mm("M30", "        if len(set(names)) != len(names):\n            raise ValueError(\"a symbol appears twice in the listing\")", "        if False:\n            raise ValueError(\"a symbol appears twice in the listing\")", "duplicate record in listing"),
    mp("R01", "        if self.kind is not ControlReplyKind.LISTING and self.streams:", "        if False:", "ACK with stream names"),
    mp("R02", "            if type(self.error_code) is not int:\n                raise ValueError(\"an ERROR reply carries an int error code\")", "            if False:\n                raise ValueError(\"an ERROR reply carries an int error code\")", "ERROR without code"),
    mp("R03", "        elif self.error_code is not None or self.error_message:", "        elif False:", "ACK carrying an error"),
    mp("R04", "        if not self.is_array and (len(self.ticks) != 1 or self.rejected):", "        if False:", "single mark object with two ticks"),
    mp("R05", "        if len(self.samples) > MAX_SAMPLES or any(", "        if len(self.samples) >= MAX_SAMPLES or any(", "three samples refused"),
    mp("R06", "        if type(self.closed) is not bool:\n            raise ValueError(\"closed must be a bool\")", "        if False:\n            raise ValueError(\"closed must be a bool\")", "kline event closed flag unchecked"),
    mp("R07", "    if type(value) is not int or value < 0:\n        return f\"{name} must be a non-negative int\"", "    if type(value) is not int or value <= 0:\n        return f\"{name} must be a non-negative int\"", "zero count refused"),
    mp("R08", "        or len(stream) > MAX_PARAM_CHARS\n        or any(not char.isprintable() or char.isspace() for char in stream)", "        or len(stream) >= MAX_PARAM_CHARS\n        or any(not char.isprintable() or char.isspace() for char in stream)", "stream length off by one"),
    mp("R09", "        or len(text) > MAX_SAMPLE_CHARS\n", "        or len(text) >= MAX_SAMPLE_CHARS\n", "sample length off by one"),
    mp("R10", "        if any(not name or len(name) > MAX_PARAM_CHARS for name in self.streams):", "        if False:", "listing with an empty name"),
]
MUTANTS = [x for x in MUTANTS if x["id"] != "M27"]

MUTANTS += [
    mm("M31", "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "return self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "two-sided ignores the bid price"),
    mm("M32", "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "return self.bid > 0 and self.bid_qty > 0 and self.ask_qty > 0", "two-sided ignores the ask price"),
    mm("M33", "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "return self.bid > 0 and self.ask > 0 and self.ask_qty > 0", "two-sided ignores the bid quantity"),
    mm("M34", "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0", "two-sided ignores the ask quantity"),
    mm("M35", "return self.bid > 0 and self.ask > 0 and self.bid >= self.ask", "return self.bid >= self.ask", "crossed without price existence (zero bid, zero ask)"),
    mm("M36", "return tuple(record for record in self.records if record.family is family)", "return tuple(record for record in self.records if record.family is not family)", "by_family inverted"),
    mm("M37", "            key = (record.family, record.status_raw)\n            found[key] = found.get(key, 0) + 1", "            key = (record.family, record.status_raw)\n            found[key] = 1", "counts do not count"),
    mm("M38", "        return self._index.get(symbol)", "        return self._index.get(symbol.upper())", "get upper-cases"),
    mm("M39", "        if self.mark is not None and self.mark.symbol != self.record.symbol:", "        if False:", "mark of another symbol"),
    mm("M40", "        if any(tick.source is not DataSource.REST for tick in self.ticks):", "        if False:", "stream tick in a REST mark batch"),
    mm("M41", "        if not _unique_symbols(self.ticks):\n            raise ValueError(\"a symbol appears twice in the mark prices\")", "        if False:\n            raise ValueError(\"a symbol appears twice in the mark prices\")", "duplicate symbol in mark batch"),
    mm("M42", "        return matches[0] if len(matches) == 1 else None", "        return matches[0] if matches else None", "ambiguous schedule picks the first"),
    mm("M43", "                _int_fault(\"fetched_utc_ns\", self.fetched_utc_ns),\n                _optional_int_fault(\"update_ms\", self.update_ms),", "                _optional_int_fault(\"update_ms\", self.update_ms),", "schedule fetch stamp unchecked"),
]

MUTANTS += [
    mm("M44", "    FSTREAM = \"fstream\"", "    FSTREAM = \"fstreem\"", "fstream host word"),
    mm("M45", "    DSTREAM = \"dstream\"", "    DSTREAM = \"fstream\"", "dstream host word"),
]
