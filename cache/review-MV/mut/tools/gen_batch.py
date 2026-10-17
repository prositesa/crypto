"""Build the mutation batches of the MV0/MV1 review and check every edit against the work copy.

C:/Python314/python.exe -I .cache/review-MV/mut/tools/gen_batch.py

Writes work/_wf/mutation/{driver.py,launch.py,<batch>.json}. Every textual edit must occur exactly
``count`` times in the COPY (never the real tree); a planted file must not exist yet.
"""

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
WORK = BASE / "work"
OUT = WORK / "_wf" / "mutation"

# --- selections -------------------------------------------------------------------------------
VEN_STATIC = "tests/architecture/test_venue_static.py"
DOMAIN = [
    "tests/unit/domain/test_venues.py",
    "tests/unit/domain/test_contract_segments.py",
    "tests/unit/domain/test_contract_family.py",
    "tests/unit/venues",
    VEN_STATIC,
]
GUARDS_FAST = ["tests/unit/venues", "tests/architecture/test_venue_static.py", "tests/unit/adapters"]
GUARDS = [
    "tests/unit/venues",
    VEN_STATIC,
    "tests/unit/binance_market",
    "tests/unit/marketdata",
    "tests/unit/marketcheck",
    "tests/unit/ctl",
    "tests/unit/adapters",
]
SCOPE = ["tests/unit/boundary", "tests/architecture/test_tripwires.py"]
CONTRACTS = [
    "tests/architecture/test_import_contracts.py",
    "tests/architecture/test_import_contracts_mv.py",
]
RISK = [
    "tests/unit/risk/test_venue_inputs.py",
    "tests/unit/risk/test_inputs.py",
    "tests/unit/risk/test_intent_schema.py",
    "tests/unit/risk/test_records.py",
    "tests/unit/risk/test_reason_codes.py",
    "tests/unit/risk/test_limit_set.py",
    "tests/architecture/test_risk_static.py",
    VEN_STATIC,
    "tests/unit/adapters",
]
RISK_MONEY = [*RISK, "tests/unit/risk/test_risk_math_golden.py",
              "tests/unit/risk/test_risk_math_properties.py"]
ARCH_ALL = ["tests/architecture", "tests/unit/venues", "tests/unit/marketdata"]

VENUES = "src/trader_domain/venues.py"
CF = "src/trader_domain/contract_family.py"
RI = "src/trader_domain/risk_inputs.py"
RINT = "src/trader_domain/risk_intent.py"
RV = "src/trader_domain/risk_verdict.py"
RP = "src/trader_domain/risk_ports.py"
RM = "src/trader_domain/risk_money.py"
RC = "src/trader_domain/risk_codes.py"
SCOPE_PY = "tests/architecture/rules/scope.py"


def m(mid: str, what: str, file: str, old: str, new: str, tests: list[str], count: int = 1,
      **extra: object) -> dict:
    return {"id": mid, "what": what, "edits": [{"file": file, "old": old, "new": new,
                                                 "count": count}], "tests": tests, **extra}


def multi(mid: str, what: str, edits: list[dict], tests: list[str]) -> dict:
    return {"id": mid, "what": what, "edits": edits, "tests": tests}


MV0: list[dict] = [
    # --- venues.py: tables, guard, key, coin key, descriptors --------------------------------
    m("A01", "venue_of(BYBIT_LINEAR) = OKX", VENUES,
      "        ContractVenue.BYBIT_LINEAR: VenueId.BYBIT,\n",
      "        ContractVenue.BYBIT_LINEAR: VenueId.OKX,\n", DOMAIN),
    m("A02", "BINANCE_SEGMENTS gains BYBIT_LINEAR (the guard lets Bybit through)", VENUES,
      "BINANCE_SEGMENTS: Final[tuple[ContractVenue, ...]] = (ContractVenue.USD_M, ContractVenue.COIN_M)\n",
      "BINANCE_SEGMENTS: Final[tuple[ContractVenue, ...]] = (ContractVenue.USD_M, ContractVenue.COIN_M, ContractVenue.BYBIT_LINEAR)\n",
      GUARDS),
    m("A03", "require_binance_segment refuses OKX only", VENUES,
      "    if checked not in BINANCE_SEGMENTS:\n",
      "    if checked is ContractVenue.OKX_SWAP:\n", GUARDS),
    m("A04", "_segment no longer type-checks (a str passes)", VENUES,
      '    if not isinstance(value, ContractVenue):\n        raise TypeError("not a listing segment")\n    return value\n',
      "    return value  # type: ignore[return-value]\n", DOMAIN),
    m("A05", "InstrumentKey no longer validates its symbol", VENUES,
      "        try:\n            _SYMBOL.validate_python(self.symbol, strict=True)\n        except ValidationError:\n            raise ValueError(\"not a valid exchange symbol\") from None\n",
      "        pass\n", DOMAIN),
    m("A06", "CoinKey length bound 20 -> 21", VENUES,
      r'COIN_KEY_PATTERN: Final = r"^[A-Z0-9\u3400-\u4DBF\u4E00-\u9FFF]{1,20}$"',
      r'COIN_KEY_PATTERN: Final = r"^[A-Z0-9\u3400-\u4DBF\u4E00-\u9FFF]{1,21}$"', DOMAIN),
    m("A07", "CoinKey drops the CJK Extension A range U+3400-U+4DBF", VENUES,
      r'COIN_KEY_PATTERN: Final = r"^[A-Z0-9\u3400-\u4DBF\u4E00-\u9FFF]{1,20}$"',
      r'COIN_KEY_PATTERN: Final = r"^[A-Z0-9\u4E00-\u9FFF]{1,20}$"', DOMAIN),
    m("A08", "CoinKey fullmatch -> match (a trailing newline passes $)", VENUES,
      "    if _COIN_KEY.fullmatch(value) is None:\n",
      "    if _COIN_KEY.match(value) is None:\n", DOMAIN),
    m("A09", "margin_model_of(OKX_SWAP) = BYBIT_LINEAR", VENUES,
      "        ContractVenue.OKX_SWAP: MarginModel.OKX_SWAP,\n",
      "        ContractVenue.OKX_SWAP: MarginModel.BYBIT_LINEAR,\n", [*DOMAIN, *RISK]),
    m("A10", "VenueDescriptor no longer checks its segments", VENUES,
      "        if self.segments != SEGMENTS_OF[self.venue]:\n",
      "        if False:\n", DOMAIN),
    m("A11", "OKX descriptor credential kind HMAC instead of HMAC_PASSPHRASE", VENUES,
      "            credential_kinds=(CredentialKind.HMAC_PASSPHRASE,),\n",
      "            credential_kinds=(CredentialKind.HMAC,),\n", [*DOMAIN, *RISK]),
    m("A12", "InstrumentKey.parse splits at the LAST separator", VENUES,
      "        name, separator, symbol = value.partition(INSTRUMENT_KEY_SEPARATOR)\n",
      "        name, separator, symbol = value.rpartition(INSTRUMENT_KEY_SEPARATOR)\n", DOMAIN),
    m("A13", "require_binance_segment returns USD_M for every Binance segment", VENUES,
      "            \"not to Binance: this path serves the Binance segments only\"\n        )\n    return checked\n",
      "            \"not to Binance: this path serves the Binance segments only\"\n        )\n    return ContractVenue.USD_M\n",
      GUARDS),
    m("A14", "VenueDescriptor accepts repeated credential kinds", VENUES,
      "            or len(set(kinds)) != len(kinds)\n", "            or False\n", DOMAIN),
    # --- contract_family.py ------------------------------------------------------------------
    m("B01", "quantity_unit_of(OKX_SWAP) = BASE", CF,
      "        ContractVenue.OKX_SWAP: QuantityUnit.CONTRACT_LINEAR,\n",
      "        ContractVenue.OKX_SWAP: QuantityUnit.BASE,\n", [*DOMAIN, *RISK]),
    m("B02", "a Bybit linear record requires a contract value", CF,
      '            "a Bybit linear", contract_size=False, contract_value=False\n',
      '            "a Bybit linear", contract_size=False, contract_value=True\n', DOMAIN),
    m("B03", "a required size field may be missing (COIN-M without contract_size)", CF,
      "        if required and value is None:\n            return f\"{sizes.label} contract needs its {name}\"\n",
      "        if False:\n            return f\"{sizes.label} contract needs its {name}\"\n",
      DOMAIN),
    m("B04", "the OKX perpetual row accepts an INDEX underlying", CF,
      "        (ContractVenue.OKX_SWAP, ContractType.PERPETUAL): (\n            ContractFamily.CRYPTO_PERPETUAL,\n            _COIN_ONLY,\n",
      "        (ContractVenue.OKX_SWAP, ContractType.PERPETUAL): (\n            ContractFamily.CRYPTO_PERPETUAL,\n            _CRYPTO_UNDERLYINGS,\n",
      DOMAIN),
    m("B05", "OKX notional product in the 2-number context (rounds 3x40 digits)", CF,
      "            return _TRIPLE_ARITHMETIC.multiply(coins, price)\n",
      "            return _ARITHMETIC.multiply(coins, price)\n", DOMAIN),
    m("B06", "OKX coin_value ignores the contract value", CF,
      "            return _ARITHMETIC.multiply(qty, self.contract_value)\n",
      "            return qty\n", DOMAIN),
    m("B07", "is_inverse true for every contract-sized segment (OKX inverse)", CF,
      "        return self.quantity_unit is QuantityUnit.CONTRACT_INVERSE\n",
      "        return self.quantity_unit is not QuantityUnit.BASE\n", DOMAIN),
    m("B08", "the flat record drops contract_value", CF,
      '            "contract_value": self.contract_value,\n', "", DOMAIN),
    m("B09", "the OKX notional divides instead of multiplying by the price", CF,
      "            return _TRIPLE_ARITHMETIC.multiply(coins, price)\n",
      "            return _TRIPLE_ARITHMETIC.divide(coins, price)\n", DOMAIN),
    # --- guards ------------------------------------------------------------------------------
    m("C01", "parse_listing entry guard dropped", "src/trader/adapters/binance/parse_market_rest.py",
      '    require_binance_segment(venue)\n    obj = as_object(body, "exchangeInfo")\n',
      '    obj = as_object(body, "exchangeInfo")\n', GUARDS),
    m("C02", "BookTarget guard dropped", "src/trader/marketdata/book_sync.py",
      "        require_binance_segment(self.venue)\n", "", GUARDS),
    m("C03", "MarketStateStore.set_listing guard dropped", "src/trader/marketdata/state.py",
      "        require_binance_segment(listing.venue)\n", "", GUARDS),
    m("C04", "MeteredRest.fetch_listing guard dropped", "src/trader/marketdata/restmeter.py",
      "        return await self._inner.fetch_listing(require_binance_segment(venue))\n",
      "        return await self._inner.fetch_listing(venue)\n", GUARDS),
    m("C05", "MeteredRest.fetch_mark_prices guard dropped", "src/trader/marketdata/restmeter.py",
      "        require_binance_segment(venue)  # before the read; a third segment is not COIN-M\n        began = self._clock.monotonic_ns()\n        batch = await self._inner.fetch_mark_prices(venue)\n",
      "        began = self._clock.monotonic_ns()\n        batch = await self._inner.fetch_mark_prices(venue)\n",
      GUARDS),
    m("C06", "stream_host_for guard dropped (L0)", "src/trader_domain/market_models.py",
      "    require_binance_segment(venue)\n    return StreamHost.FSTREAM if venue is ContractVenue.USD_M else coinm_host\n",
      "    return StreamHost.FSTREAM if venue is ContractVenue.USD_M else coinm_host\n",
      [*GUARDS, *DOMAIN]),
    m("C07", "MarketFacts.book_of guard dropped", "src/trader/sys/marketcheck/facts.py",
      "        require_binance_segment(venue)\n        return self.usdm_book if venue is ContractVenue.USD_M else self.coinm_book\n",
      "        return self.usdm_book if venue is ContractVenue.USD_M else self.coinm_book\n", GUARDS),
    m("C08", "check_listing_cross guard dropped", "src/trader/sys/marketcheck/checks_listing.py",
      "    require_binance_segment(venue)\n    source = listing_source(",
      "    source = listing_source(", GUARDS),
    m("C09", "candles_lines guard dropped", "src/trader/admin/ctl/market_render_history.py",
      "    if record is not None:\n        require_binance_segment(record.venue)\n", "", GUARDS),
    m("C10", "_book_head reads _REST_HOST without the guard (KeyError)",
      "src/trader/admin/ctl/market_render_observe.py",
      "    host = _REST_HOST[require_binance_segment(record.venue)]\n",
      "    host = _REST_HOST[record.venue]\n", GUARDS),
    m("C11", "book_block_lines iterates ContractVenue again",
      "src/trader/admin/ctl/market_render_observe.py",
      "for venue in BINANCE_SEGMENTS),\n", "for venue in ContractVenue),\n", GUARDS),
    m("C12", "parse_instrument_risk entry guard dropped",
      "src/trader/adapters/binance/parse_instrument_risk.py",
      '    require_binance_segment(venue)\n    obj = as_object(body, "exchangeInfo")\n',
      '    obj = as_object(body, "exchangeInfo")\n', [*GUARDS, *RISK]),
    m("C13", "parse_instrument_risk writes the USD-M unit for every row",
      "src/trader/adapters/binance/parse_instrument_risk.py",
      '        "quantity_unit": quantity_unit_of(venue),\n',
      '        "quantity_unit": quantity_unit_of(ContractVenue.USD_M),\n', [*GUARDS, *RISK]),
    m("C14", "exchange status --symbols drops CJK Extension A U+3400-U+4DBF",
      "src/trader/admin/ctl/exchange.py",
      r'_SYMBOL_PATTERN: Final = r"[A-Z0-9_\u3400-\u4DBF\u4E00-\u9FFF]{2,40}"',
      r'_SYMBOL_PATTERN: Final = r"[A-Z0-9_\u4E00-\u9FFF]{2,40}"',
      ["tests/unit/venues", "tests/unit/ctl"]),
    m("C15", "MeteredRest.fetch_depth guard dropped", "src/trader/marketdata/restmeter.py",
      "        require_binance_segment(venue)\n        began = self._clock.monotonic_ns()\n        snapshot = await self._inner.fetch_depth(venue, symbol, limit)\n",
      "        began = self._clock.monotonic_ns()\n        snapshot = await self._inner.fetch_depth(venue, symbol, limit)\n",
      GUARDS),
    # --- scope rules (tests/architecture/rules/scope.py, scope_mv.py) ------------------------
    m("D01", "_PROVIDER_HOST drops okx", SCOPE_PY,
      '    r"|bybit|bytick|okx)\\.(?:com|vision|org|ai|me|io|fi)\\b"\n',
      '    r"|bybit|bytick)\\.(?:com|vision|org|ai|me|io|fi)\\b"\n', SCOPE),
    m("D02", "the Bybit trade WS method order.amend is not caught", SCOPE_PY,
      '    r"|\\border\\.(create|amend|create-batch|amend-batch|cancel-batch)\\b"\n',
      '    r"|\\border\\.(create|create-batch|amend-batch|cancel-batch)\\b"\n', SCOPE),
    m("D03", "Bybit v5/position/trading-stop is not caught", SCOPE_PY,
      '    r"|switch-isolated|trading-stop|set-auto-add-margin|add-margin|set-tpsl-mode)"\n',
      '    r"|switch-isolated|set-auto-add-margin|add-margin|set-tpsl-mode)"\n', SCOPE),
    m("D04", "Bybit v5/asset/withdraw is not caught", SCOPE_PY,
      '    r"|asset/(?:transfer|withdraw)\\w*)\\b"\n',
      '    r"|asset/(?:transfer)\\w*)\\b"\n', SCOPE),
    m("D05", "OKX api/v5/account/set-leverage is not caught", SCOPE_PY,
      '    r"|cancel-all-after)|account/(?:set-leverage|set-position-mode|set-account-level"\n',
      '    r"|cancel-all-after)|account/(?:set-position-mode|set-account-level"\n', SCOPE),
    m("D06", "OKX api/v5/asset/withdrawal is not caught", SCOPE_PY,
      '    r"|position/margin-balance|set-isolated-mode)|asset/(?:transfer|withdrawal))\\b"\n',
      '    r"|position/margin-balance|set-isolated-mode)|asset/(?:transfer))\\b"\n', SCOPE),
    m("D07", "the OKX alternative loses its trailing boundary (reads flagged)", SCOPE_PY,
      '    r"|position/margin-balance|set-isolated-mode)|asset/(?:transfer|withdrawal))\\b"\n',
      '    r"|position/margin-balance|set-isolated-mode)|asset/(?:transfer|withdrawal))"\n', SCOPE),
    m("D08", "_STREAM_WRITE_NAME drops mass-cancel", SCOPE_PY,
      '    r"|cancel-all|mass-cancel|cancel-all-after|disconnected-cancel-all|create-batch|batch-orders"\n',
      '    r"|cancel-all|cancel-all-after|disconnected-cancel-all|create-batch|batch-orders"\n',
      SCOPE),
    m("D09", "LATER_PHASE_CLASSES drops TwoLegCoordinator", SCOPE_PY,
      '        "OkxTradeFace", "TwoLegCoordinator", "VenueEventReader",\n',
      '        "OkxTradeFace", "VenueEventReader",\n', SCOPE),
    m("D10", "MV_PACKAGES also names the Binance adapter", "tests/architecture/rules/scope_mv.py",
      'MV_PACKAGES = frozenset({"trader.adapters.bybit", "trader.adapters.okx"})\n',
      'MV_PACKAGES = frozenset({"trader.adapters.bybit", "trader.adapters.okx", "trader.adapters.binance"})\n',
      SCOPE),
    m("D11", "planted: an OKX order path literal in the okx package", "src/trader/adapters/okx/__init__.py",
      '"""', '"""', SCOPE, count=2),  # replaced below by an append edit
    m("D12", "planted: a reserved class in the bybit package", "src/trader/adapters/bybit/__init__.py",
      '"""', '"""', SCOPE, count=2),
    m("D13", "planted: the okx adapter imports the bybit adapter (AR-MV-INDEP)",
      "src/trader/adapters/okx/__init__.py", '"""', '"""', CONTRACTS, count=2),
    m("D14", "AR-D-06-SEAM-MV loses trader.adapters.okx as a source", "pyproject.toml",
      'source_modules = ["trader.adapters.bybit", "trader.adapters.okx"]\nforbidden_modules = [\n  "httpx2",',
      'source_modules = ["trader.adapters.bybit"]\nforbidden_modules = [\n  "httpx2",',
      CONTRACTS),
]

MV1: list[dict] = [
    # --- risk_inputs.py: the per-segment rule table ------------------------------------------
    m("E01", "Bybit linear spec needs no minimum notional", RI,
      '            label="a Bybit linear",\n            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}),\n            contract_size=False,\n            contract_value=False,\n            min_notional=True,\n',
      '            label="a Bybit linear",\n            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}),\n            contract_size=False,\n            contract_value=False,\n            min_notional=False,\n',
      RISK),
    m("E02", "OKX swap families gain TRADIFI_PERPETUAL", RI,
      '            label="an OKX swap",\n            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}),\n',
      '            label="an OKX swap",\n            families=frozenset({ContractFamily.CRYPTO_PERPETUAL, ContractFamily.TRADIFI_PERPETUAL, ContractFamily.UNKNOWN}),\n',
      RISK),
    m("E03", "the spec no longer checks its quantity unit", RI,
      "        if self.quantity_unit is not quantity_unit_of(self.venue):\n",
      "        if False:\n", RISK),
    m("E04", "an account may hold another venue's position", RI,
      "        rows += [position.venue for position in self.positions]\n", "", RISK),
    m("E05", "AccountState.position(key) matches the symbol only", RI,
      "        return next((item for item in self.positions if item.key == key), None)\n",
      "        return next((item for item in self.positions if item.symbol == key.symbol), None)\n",
      RISK),
    m("E06", "venue operating facts may repeat a venue", RI,
      '        _distinct((facts.venue_id for facts in self.venue_operating), "a venue\'s operating facts")\n',
      "", RISK),
    m("E07", "RiskInputs.fee_rates(key) matches the symbol only", RI,
      "        return next((rates for rates in self.fees if rates.key == key), None)\n",
      "        return next((rates for rates in self.fees if rates.symbol == key.symbol), None)\n",
      RISK),
    m("E08", "RiskInputs.bracket_tables(key) matches the symbol only", RI,
      "        return tuple(table for table in self.brackets if table.key == key)\n",
      "        return tuple(table for table in self.brackets if table.symbol == key.symbol)\n",
      RISK),
    m("E09", "trade_segments counts every reservation (any trade)", RI,
      "            item.venue for item in self.reservations if item.trade_ref == trade_ref\n",
      "            item.venue for item in self.reservations\n", RISK),
    m("E10", "trade_segments counts every position (any trade)", RI,
      "            found.update(item.venue for item in account.positions if item.trade_ref == trade_ref)\n",
      "            found.update(item.venue for item in account.positions)\n", RISK),
    m("E11", "trade_segments ignores the working entries", RI,
      "            found.update(\n                item.venue for item in account.working_entries if item.trade_ref == trade_ref\n            )\n",
      "", RISK),
    m("E12", "a trade on two segments no longer refuses an entry", RI,
      "    if intent.venue not in bound or (len(bound) > 1 and intent.action in ENTRY_ACTIONS):\n",
      "    if intent.venue not in bound:\n", RISK),
    m("E13", "position_unknown ignores the venue", RI,
      "        return venue_of(key.segment) is self.venue_id and key.symbol in set(\n",
      "        return key.symbol in set(\n", RISK),
    m("E14", "VenueAuthorization accepts any signing algorithm", RI,
      "        if self.signing_algorithm not in VENUE_DESCRIPTORS[self.venue_id].credential_kinds:\n",
      "        if False:\n", RISK),
    m("E15", "VenueAuthorization refuses recon_clean == issued (boundary)", RI,
      "        if self.recon_clean_utc_ns > self.issued_utc_ns:\n",
      "        if self.recon_clean_utc_ns >= self.issued_utc_ns:\n", RISK),
    m("E16", "bound_to ignores the limit-set hash", RI,
      "            and self.limit_set_hash == live.limit_set_hash\n", "", RISK),
    m("E17", "AccountModes.of_flags: one_way = hedge_mode (inverted)", RI,
      "            one_way=None if hedge_mode is None else not hedge_mode,\n",
      "            one_way=None if hedge_mode is None else hedge_mode,\n", RISK),
    m("E18", "synthetic_paper_table ignores the segment's families", RI,
      "    if tiers is None or family not in segment_families(key.segment):\n",
      "    if tiers is None:\n", RISK),
    m("E19", "the depth notional ignores the contract value", RI,
      "    coins = quantity if contract_value is None else _ARITHMETIC.multiply(quantity, contract_value)\n",
      "    coins = quantity\n", RISK),
    m("E20", "depth_sample accepts a contract size AND a contract value", RI,
      '    if contract_size is not None and contract_value is not None:\n        raise ValueError("a contract has a contract size or a contract value, not both")\n',
      "", RISK),
    m("E21", "MarketFacts accepts a quality verdict of another segment (symbol only)", RI,
      "        if self.quality.key != self.key:\n",
      "        if self.quality.symbol != self.symbol:\n", RISK),
    m("E22", "TradeOutcome.key names USD-M for every trade", RI,
      '        """The instrument the trade was on."""\n        return InstrumentKey(self.venue, self.symbol)\n',
      '        """The instrument the trade was on."""\n        return InstrumentKey(ContractVenue.USD_M, self.symbol)\n',
      RISK_MONEY),
    m("E23", "an unknown position symbol may repeat", RI,
      '        _distinct(self.unknown_position_symbols, "an unknown position symbol")\n',
      "        pass\n", RISK),
    m("E24", "a listing may hold a spec of another segment", RI,
      "        if any(spec.venue is not self.venue for spec in self.specs):\n",
      "        if False:\n", RISK),
    m("E25", "an account may hold two positions on one instrument", RI,
      '        _distinct((position.key for position in self.positions), "a position instrument")\n',
      "", RISK),
    m("E26", "an account's margin pools may repeat", RI,
      '        _distinct(((pool.venue, pool.asset) for pool in self.pools), "a margin pool")\n',
      "", RISK),
    m("E27", "AccountState.pool ignores the asset", RI,
      "            (item for item in self.pools if item.venue is venue and item.asset == asset), None\n",
      "            (item for item in self.pools if item.venue is venue), None\n", RISK),
    m("E28", "an account may hold another venue's working entry", RI,
      "        rows += [entry.venue for entry in self.working_entries]\n", "", RISK),
    # --- risk_intent.py ---------------------------------------------------------------------
    m("F01", "a reference symbol may hold a dash", RINT,
      "    if REFERENCE_SYMBOL_SEPARATOR in value:\n", "    if False:\n", RISK),
    m("F02", "the intent id key names USD-M whatever the segment", RINT,
      "            venue=self.venue,\n", "            venue=ContractVenue.USD_M,\n", RISK),
    m("F03", "no authority scope covers everything", RINT,
      "        return scope is not None and scope.covers(self.reference_symbol, family, side)\n",
      "        return scope is None or scope.covers(self.reference_symbol, family, side)\n", RISK),
    m("F04", "INTENT_ID_VERSION 2 -> 1", RINT,
      "INTENT_ID_VERSION: Final = 2\n", "INTENT_ID_VERSION: Final = 1\n", RISK),
    m("F05", "TradeIntent.instrument_key names USD-M", RINT,
      "        return InstrumentKey(self.venue, self.symbol)\n",
      "        return InstrumentKey(ContractVenue.USD_M, self.symbol)\n", RISK),
    # --- risk_verdict.py, risk_ports.py, risk_money.py, risk_codes.py -------------------------
    m("G01", "ApprovedOrderIntent.venue_id is always BINANCE", RV,
      "        return venue_of(self.venue)\n", "        return VenueId.BINANCE\n", RISK_MONEY),
    m("G02", "ApprovedOrderIntent.key names USD-M", RV,
      "        return InstrumentKey(self.venue, self.symbol)\n",
      "        return InstrumentKey(ContractVenue.USD_M, self.symbol)\n", RISK_MONEY),
    m("G03", "check_record no longer compares the segment", RV,
      "        or verdict.venue is not intent.venue\n", "", RISK),
    m("G04", "GateAnswer no longer compares the approval's segment", RP,
      "            or approval.venue is not verdict.venue\n", "", RISK),
    m("G05", "CumContinuity names USD-M for every table", RM,
      "        symbol=table.symbol, venue=table.venue, source=table.source, gaps=tuple(gaps)\n",
      "        symbol=table.symbol, venue=ContractVenue.USD_M, source=table.source, gaps=tuple(gaps)\n",
      RISK_MONEY),
    m("H01", "RISK.VENUE_MISMATCH becomes information only", RC,
      "_INFORMATION: Final = frozenset({RiskCode.SIZE_CLIPPED, RiskCode.DUPLICATE_INTENT})\n",
      "_INFORMATION: Final = frozenset({RiskCode.SIZE_CLIPPED, RiskCode.DUPLICATE_INTENT, RiskCode.VENUE_MISMATCH})\n",
      RISK),
    m("H02", "RISK.UNDERLYING_HELD_ON_OTHER_VENUE may clip", RC,
      "        RiskCode.DEPTH_TOO_THIN,\n    }\n)\n",
      "        RiskCode.DEPTH_TOO_THIN,\n        RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,\n    }\n)\n",
      RISK),
]

# planted violations of the static rules (VEN-1, VEN-4)
PLANTED: list[dict] = [
    m("P01", "planted VEN-4: a comment naming fapi in an L0 risk file", RI,
      '_VAU_ID: Final = r"^vau_[0-9A-HJKMNP-TV-Z]{26}$"\n',
      '_VAU_ID: Final = r"^vau_[0-9A-HJKMNP-TV-Z]{26}$"  # shaped like the fapi ids\n',
      [VEN_STATIC]),
    m("P02", "planted VEN-1 bypass: an unguarded two-way branch by string compare in restmeter",
      "src/trader/marketdata/restmeter.py",
      "class MeteredRest:\n",
      'def _host_by_value(venue: ContractVenue) -> str:\n    """Reviewer mutant P02."""\n'
      '    return HOST_FAPI if venue == "USD_M" else HOST_DAPI\n\n\nclass MeteredRest:\n',
      ARCH_ALL),
    m("P03", "planted VEN-1 bypass: an unguarded two-way branch through an alias of the enum",
      "src/trader/marketdata/restmeter.py",
      "class MeteredRest:\n",
      'def _host_by_alias(venue: ContractVenue) -> str:\n    """Reviewer mutant P03."""\n'
      "    segment = ContractVenue\n"
      "    return HOST_FAPI if venue is segment.USD_M else HOST_DAPI\n\n\nclass MeteredRest:\n",
      ARCH_ALL),
    m("P04", "planted VEN-1 bypass: a match on a member's value", "src/trader/marketdata/restmeter.py",
      "class MeteredRest:\n",
      'def _host_by_match(venue: ContractVenue) -> str:\n    """Reviewer mutant P04."""\n'
      "    match venue.value:\n        case \"USD_M\":\n            return HOST_FAPI\n"
      "        case _:\n            return HOST_DAPI\n\n\nclass MeteredRest:\n",
      ARCH_ALL),
]


def _appends() -> None:
    """D11-D13 append code to a docstring-only package: one edit that replaces the whole file."""
    for mutant in MV0:
        if mutant["id"] not in {"D11", "D12", "D13"}:
            continue
        path = mutant["edits"][0]["file"]
        text = (WORK / path).read_text(encoding="utf-8")
        tail = {
            "D11": '\nORDER_PATH = "/api/v5/trade/order"\n',
            "D12": '\n\nclass BybitTradeFace:\n    """Reviewer mutant D12."""\n',
            "D13": "\nimport trader.adapters.bybit  # noqa: E402,F401\n",
        }[mutant["id"]]
        mutant["edits"] = [{"file": path, "old": text, "new": text + tail, "count": 1}]


def check(mutants: list[dict]) -> None:
    for mutant in mutants:
        for edit in mutant["edits"]:
            path = WORK / edit["file"]
            if "create" in edit:
                assert not path.exists(), (mutant["id"], path)
                continue
            found = path.read_text(encoding="utf-8").count(edit["old"])
            assert found == edit.get("count", 1), (mutant["id"], edit["file"], found)
            assert edit["old"] != edit["new"], mutant["id"]


def main() -> int:
    _appends()
    batches = {"mv0a": [x for x in MV0 if x["id"][0] in "AB"], "mv0b": [x for x in MV0 if x["id"][0] in "CD"], "mv1": MV1, "planted": PLANTED, "rerun_a": [x for x in MV0 if x["id"] in {"A02", "A03", "A13"}], "mv0c": [dict(x, tests=GUARDS_FAST) if x["id"][0] == "C" and x["id"] != "C14" else x for x in MV0 if x["id"][0] in "CD" and x["id"] not in {"C01", "C02"}]}
    OUT.mkdir(parents=True, exist_ok=True)
    total = 0
    for name, mutants in batches.items():
        check(mutants)
        total += len(mutants)
        (OUT / f"{name}.json").write_text(
            json.dumps({"timeout_s": 1800, "mutants": mutants}, indent=1, ensure_ascii=False),
            encoding="utf-8",
        )
    shutil.copy2(HERE / "driver.py", OUT / "driver.py")
    shutil.copy2(HERE / "launch.py", OUT / "launch.py")
    print(f"{total} mutants in {len(batches)} batches written to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
