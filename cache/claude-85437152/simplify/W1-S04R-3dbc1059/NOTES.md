# W1-S04 repair (review ACCEPT_WITH_FIXES) - final head 3dbc105902

Branch claude/p5-simplify-w1-s04-md-candle-hub, fast-forward cb74054301 -> 3dbc105902 (one commit: a comment in
tests/unit/marketdata/test_hub_quote_statistics_24h.py and a paragraph in docs/spec/mistakes-ledger.md; no source change).

## Medium finding: suite rerun on the final head

- Pre-gate on frozen detached W at 3dbc105902, --base c0025ed99b: `PREGATE GREEN (static)`,
  `FENCE-GUARD GREEN net_new=0 files_red=0 shim=5 (base 0) real=0 head=3dbc105902` (PREGATE-3dbc1059.txt).
- DIAG-S04R-3dbc1059-A, leg A, the exact 19-file list of DIAG-S04-2ce4f89a-A plus --tb=short (the earlier
  4a7eef92-A run was killed while pytest formatted a huge repr): `RED DIAG-S04R-3dbc1059-A: pytest-A: 52 finding(s)`,
  `51 failed, 875 passed in 944.43s`, `RECEIPT PROVEN_CLEAN_AND_UNCHANGED 3dbc10590`.
- Attribution of the 51 failed ids (A19files-vs-baselines.txt, produced by failids.py):
  - 40 ids RED in DIAG-S03R-AB12-A19 or DIAG-S04-BASE-a7dc13c9-A: import contracts 1, default_paper_execution 14,
    native_paper_service 22, v2_full 3.
  - test_native_paper_contract_prices::test_actual_raw_price_reuses_... (1): RED in DIAG-S01R-FINAL-A and in
    DIAG-S04R-BASE-a7dc13c9-A2 (future native market event vs stale).
  - 9 default_paper_execution ids GREEN in A19 but RED here, all with NativePaperFinancialUnavailableError
    PAPER_ECONOMIC_ORIGINAL_PRICE_LAYOUT_REQUIRED. Measured at the carrier base: DIAG-S04R-BASE-a7dc13c9-A2 (frozen W
    at a7dc13c9eb, test_native_paper_contract_prices.py then test_default_paper_execution.py, --tb=short):
    `RED DIAG-S04R-BASE-a7dc13c9-A2: pytest-A: 25 finding(s)`, `24 failed, 8 passed`,
    `RECEIPT PROVEN_CLEAN_AND_UNCHANGED a7dc13c9e`. Its 24 failed ids are IDENTICAL to this run's 24 ids in those two
    files. Cause: copy.copy(NativePaperContractPrices) at test_native_paper_contract_prices.py:885 adds __slotnames__;
    paper_financial_source._economic_prices (untouched by S04) then refuses every later test in the process. Owner S07.
  - test_default_paper_bootstrap[startup_cancel] (1): unclosed _SelectorSocketTransport/socket fd=26/27 on 127.0.0.1,
    the inherited intermittent leak, RED before S04 in PRE-P5INT-f4c7-A (fd=44), DIAG-S03-92a6-A2 (fd=28),
    DIAG-R22-7890-A (fd=38); GREEN in A19. Owner: S14 or the startup owner (lesson 71 diagnosis).
- No failure in: test_static_rules, test_candle_store_stream, test_hub_quote_statistics_24h,
  test_quote_statistics_24h_observation, test_universe, test_candle_store_repair, test_hub_candles,
  test_stage_a_wiring (the 2160 test passed this time), test_runtime_inputs, test_paper_funding_cut_currentness,
  test_market_source_event_cost, test_paper_profiles, test_native_quality_producer.

## Low/info findings: dispositions

- stage-A 2161 != 2160: measured in DIAG-S04-2ce4f89a-A (run 01:56:51Z-02:13:51Z; H1 opens 2026-08-22T01:00Z to
  2026-11-20T01:00Z). `_NativeHttp` recomputes `newest` from the real clock per kline page. Recorded in the W1-S04
  ledger entry; handed to the stage-A test owner (capture now_ms once per `_World` plan).
- execution_bootstrap.py:449-450 PAPER_ORIGINAL_PHYSICAL_CLOCK_REQUIRED has no remaining control after the retired
  donor test: handed to S14 (delete as tamper-only, or a plain control with a second genuine SystemClock that turns
  RED when the check is removed).
- test_original_hub_supports_slots_and_one_property_clock_getter_over_real_http: comment added that the Hub reads its
  injected clock after the port returns and that the client's once-per-page getter rule is covered by
  test_quote_statistics_property_clock_keeps_same_epoch_and_reads_getter_once. Name unchanged (selectors may cite it).
- ctl _check_links lost `hub._stats is source._risk_client` (with _quote_statistics_source_check). Decision: not
  restored in S04; plain wiring identity, no live path affected (every composition passes stats=bundle.market:
  market_real_wiring.py:306,385; execution_bootstrap.py:782). Handed to S05, which owns _check_links: add
  (hub._stats, self._risk_client) to the direct identity list when hub._stats is not None, with one control (a Hub
  built with a second BinanceMarketClient refuses bind). S05b does not touch ctl/market_source.py.
- candle_store cast('_ContractViewSink | None', producer._sink) with the Protocol in candle_store: accepted deviation
  (same pattern as _RiskListingValidationSink in trader_domain/market_source.py:810; behaviour unchanged, a non-Source
  sink still raises). Moving the Protocol to trader_domain needs the sink attribute's declared type to change; left to
  S17 with the other SHIM-UNTIL-S17 items.
- _issued_contract_row no longer checks connection/generation/frame_sequence not None: no change (the only producer sets
  all three, OwnedContractPrice.__post_init__ allows all or none, paper_contract_prices._price_scope refuses None).
- test_native_paper_order_records PAGE observer co_firstlineno pins (1172, 1188): repair once after S01/S04/S16 by
  deriving the line from the function name (completeness-critic item).
