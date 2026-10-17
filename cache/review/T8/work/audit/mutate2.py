"""Second mutation batch (gaps seen in batch 1 and hand review)."""
import sys

sys.path.insert(0, r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\work\audit")
import mutate  # noqa: E402

MC, PM, EP, AD = mutate.MC, mutate.PM, mutate.EP, mutate.AD

MUTANTS2 = [
    ("S01 book stamp before request", MC,
     "        endpoint = self._local(\"book_ticker\", lambda: book_ticker_endpoint(_venue(venue)))\n        payload = await self._get(endpoint)\n        fetched_utc_ns = self._clock.now_utc_ns()",
     "        endpoint = self._local(\"book_ticker\", lambda: book_ticker_endpoint(_venue(venue)))\n        fetched_utc_ns = self._clock.now_utc_ns()\n        payload = await self._get(endpoint)"),
    ("S02 mark stamp before request", MC,
     "        endpoint = self._local(\"premium_index\", lambda: premium_index_endpoint(_venue(venue)))\n        payload = await self._get(endpoint)\n        fetched_utc_ns = self._clock.now_utc_ns()",
     "        endpoint = self._local(\"premium_index\", lambda: premium_index_endpoint(_venue(venue)))\n        fetched_utc_ns = self._clock.now_utc_ns()\n        payload = await self._get(endpoint)"),
    ("S03 schedule stamp before request", MC,
     "        payload = await self._get(TRADING_SCHEDULE)\n        fetched_utc_ns = self._clock.now_utc_ns()",
     "        fetched_utc_ns = self._clock.now_utc_ns()\n        payload = await self._get(TRADING_SCHEDULE)"),
    ("S04 klines stamp before request", MC,
     "        payload = await self._get(endpoint, tuple(params))\n        fetched_utc_ns = self._clock.now_utc_ns()",
     "        fetched_utc_ns = self._clock.now_utc_ns()\n        payload = await self._get(endpoint, tuple(params))"),
    ("S05 rule throttle not mapped", MC, "    if rule == _RULE_THROTTLE or http_status == HTTP_WAF_LIMIT:", "    if http_status == HTTP_WAF_LIMIT:"),
    ("S06 rule ban not mapped", MC, "    if rule == _RULE_BAN or http_status == HTTP_TEAPOT_BAN:", "    if http_status == HTTP_TEAPOT_BAN:"),
    ("S07 estimator usable check dropped", MC, "            not estimate.usable_for_signing\n            or estimate.offset_ns is None", "            estimate.offset_ns is None"),
    ("S08 clock retry 1s -> 0", MC, 'CLOCK_RETRY_NS: Final = NS_PER_S', 'CLOCK_RETRY_NS: Final = 0'),
    ("S09 deadline not TIMEOUT", MC, "    if reason == FaultReason.DEADLINE_EXPIRED.value:\n        return MarketRestFault.TIMEOUT", "    if False:\n        return MarketRestFault.TIMEOUT"),
    ("S10 too-large not UNREADABLE", MC, "        FaultReason.RESPONSE_TOO_LARGE.value,\n", ""),
    ("S11 encoding fault not UNREADABLE", MC, "        FaultReason.UNSUPPORTED_CONTENT_ENCODING.value,\n", ""),
    ("S12 malformed not UNREADABLE", MC, "        FaultReason.MALFORMED_RESPONSE.value,\n", ""),
    ("S13 wait for retry_after fallback dropped", MC, "        return None if retry_after_s is None else retry_after_s * NS_PER_S", "        return None"),
    ("S14 REJECTED class mapping dropped", MC, "        OutcomeClass.REJECTED: MarketRestFault.REJECTED,\n", ""),
    ("S15 RETRYABLE mapping dropped", MC, "        OutcomeClass.RETRYABLE_FAILURE: MarketRestFault.SERVER_ERROR,\n", ""),
    ("S16 waiting faults lose BUDGET_REFUSED", MC, "{MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}", "{MarketRestFault.THROTTLED, MarketRestFault.BANNED}"),
    ("S17 waiting faults lose THROTTLED", MC, "{MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}", "{MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}"),
    ("S18 symbol_given forced True in wait", MC, "endpoint.weight(symbol_given=symbol_given)", "endpoint.weight(symbol_given=True)"),
    ("S19 diagnostics faults mutable", MC, "faults=MappingProxyType(dict(self._faults)),", "faults=self._faults,"),
    ("S20 message not shortened", MC, "        message = safe_sample(f\"{operation}: {fault.value} ({rule})\")", "        message = f\"{operation}: {fault.value} ({rule})\""),
    ("S21 fetch_server_time unparsed", MC, "        return self._whole(SERVER_TIME, lambda: parse_server_time(payload))", "        return payload"),
    ("S22 klines page interval from request not normalised", MC, "    return frame.value", "    return str(timeframe)"),
    ("S23 klines end_ms stored None", MC, "                end_ms=until,", "                end_ms=None,"),
    ("S24 klines requested_limit constant", MC, "                requested_limit=limit,\n                end_ms=until,", "                requested_limit=499,\n                end_ms=until,"),
    ("S25 book batch venue swapped", PM, "    batch = BookTopBatch(\n        venue=venue,", "    batch = BookTopBatch(\n        venue=ContractVenue.USD_M,"),
    ("S26 mark batch venue swapped", PM, "    batch = MarkPriceBatch(\n        venue=venue,", "    batch = MarkPriceBatch(\n        venue=ContractVenue.USD_M,"),
    ("S27 listing venue swapped", PM, '            "venue": venue,\n            "records": tuple(records),', '            "venue": ContractVenue.USD_M,\n            "records": tuple(records),'),
    ("S28 schedule update_ms dropped", PM, "sessions=tuple(sessions), fetched_utc_ns=fetched_utc_ns, update_ms=update_ms", "sessions=tuple(sessions), fetched_utc_ns=fetched_utc_ns, update_ms=None"),
    ("S29 settle price ignored", PM, 'None if settle is None else _decimal(settle, f"{where}.estimatedSettlePrice")', "None"),
    ("S30 mark source REST->STREAM-ish", PM, "            event_ms=_field_integer(obj, \"time\", where),\n            source=DataSource.REST,", "            event_ms=_field_integer(obj, \"time\", where),\n            source=DataSource.REST,"),
    ("S31 book rejected_rows zero", PM, "        rejected_rows=rejections.count,\n        fetched_utc_ns=fetched_utc_ns,\n    )\n    return rejections.result(batch)\n\n\ndef _mark_tick", "        rejected_rows=0,\n        fetched_utc_ns=fetched_utc_ns,\n    )\n    return rejections.result(batch)\n\n\ndef _mark_tick"),
    ("S32 mark rejected_rows zero", PM, "        ticks=tuple(ticks),\n        rejected_rows=rejections.count,", "        ticks=tuple(ticks),\n        rejected_rows=0,"),
    ("S33 sample limit unbounded", PM, "        if len(self.samples) < MAX_SAMPLES:\n            self.samples.append(safe_sample(f\"{name} ({failure.location}:{failure.reason})\"))", "        self.samples.append(safe_sample(f\"{name} ({failure.location}:{failure.reason})\"))"),
    ("S34 schedule rejection of group not noted", PM, "        except ParseFailure as failure:\n            rejections.note(group_key, failure)\n            continue", "        except ParseFailure:\n            continue"),
    ("S35 percent price filter unread", PM, '"percent_price_up": _filter_value(\n                filters, "PERCENT_PRICE", "multiplierUp", needed=False\n            ),', '"percent_price_up": None,'),
    ("S36 min_notional unread", PM, 'None if coin_m else _filter_value(filters, "MIN_NOTIONAL", "notional", needed=False)', "None"),
    ("S37 depth dapi symbol not compared (None body symbol)", PM, "    named = obj.get(\"symbol\")", "    named = None"),
    ("S38 tick_size from wrong filter key", PM, '"tick_size": _filter_value(filters, "PRICE_FILTER", "tickSize", needed=True),', '"tick_size": _filter_value(filters, "PRICE_FILTER", "minPrice", needed=True),'),
    ("S39 step_size from minQty", PM, '"step_size": _filter_value(filters, "LOT_SIZE", "stepSize", needed=True),', '"step_size": _filter_value(filters, "LOT_SIZE", "minQty", needed=True),'),
    ("S40 onboard from delivery", PM, '"onboard_ms": optional(obj, "onboardDate"),', '"onboard_ms": optional(obj, "deliveryDate"),'),
    ("S41 klines taker quote swapped", PM, "taker_buy_volume=_decimal(row[9], f\"{where}.takerBuyBase\"),\n                taker_buy_quote_volume=_decimal(row[10], f\"{where}.takerBuyQuote\"),", "taker_buy_volume=_decimal(row[10], f\"{where}.takerBuyBase\"),\n                taker_buy_quote_volume=_decimal(row[9], f\"{where}.takerBuyQuote\"),"),
    ("S42 klines quote volume wrong slot", PM, 'quote_volume=_decimal(row[7], f"{where}.quoteVolume"),', 'quote_volume=_decimal(row[5], f"{where}.quoteVolume"),'),
    ("S43 klines trades wrong slot", PM, 'trades=_integer(row[8], f"{where}.trades"),', 'trades=_integer(row[11] if False else row[8], f"{where}.trades"),'),
    ("S44 book qty swapped", PM, "bid_qty=_field_decimal(obj, \"bidQty\", where),\n            ask=_field_decimal(obj, \"askPrice\", where),\n            ask_qty=_field_decimal(obj, \"askQty\", where),", "bid_qty=_field_decimal(obj, \"askQty\", where),\n            ask=_field_decimal(obj, \"askPrice\", where),\n            ask_qty=_field_decimal(obj, \"bidQty\", where),"),
    ("S45 mark/index swapped", PM, 'mark=_field_decimal(obj, "markPrice", where),\n            index=_field_decimal(obj, "indexPrice", where),', 'mark=_field_decimal(obj, "indexPrice", where),\n            index=_field_decimal(obj, "markPrice", where),'),
    ("S46 depth E/T swapped", PM, 'event_ms=_field_integer(obj, "E", "depth"),\n            tx_ms=_field_integer(obj, "T", "depth"),', 'event_ms=_field_integer(obj, "T", "depth"),\n            tx_ms=_field_integer(obj, "E", "depth"),'),
    ("S47 depth bids/asks swapped", PM, 'bids=_levels(required(obj, "bids"), "depth.bids"),\n            asks=_levels(required(obj, "asks"), "depth.asks"),', 'bids=_levels(required(obj, "asks"), "depth.bids"),\n            asks=_levels(required(obj, "bids"), "depth.asks"),'),
]

if __name__ == "__main__":
    mutate.MUTANTS = MUTANTS2
    mutate.main(sys.argv[1:] or None)
