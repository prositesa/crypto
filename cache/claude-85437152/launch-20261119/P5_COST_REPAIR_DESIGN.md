# Design: Phase 5 per-event market cost repair (read-only Plan agent, 2026-11-18; not implemented)

From code alone on origin/claude/p5-primary-receiver (6815825e96); every timing is an estimate. D =
src/trader_domain/market_source.py, A = src/trader/admin/ctl/market_source.py, R = src/trader/risk/market_source.py,
I = src/trader_domain/__init__.py, S = src/trader/marketdata/state.py, MM = src/trader_domain/market_models.py,
T1 = tests/unit/domain/test_checked_market_copy.py, T2 = tests/unit/risk/test_market_source_quality_copy.py.

## 1. Counts per applied book-top event (S:560, S:595)
- _require_checked_market_class runs 32 times: admin _instrument_updates (A:1072) 16 = _quality_operations (A:1084 ->
  I:249-252 -> require D:1730 -> current D:1764, 6 definitions D:1679-1680) + prepare_instrument (A:1093) current before
  and after (D:1563, D:1569; 5 definitions each D:1441, D:1513-1514); risk _publish (R:479 via A:1294/A:1344) 16 =
  _quality_operations again (R:526-528) 6 + copy_row current twice (D:1591, D:1598) 10. Each call re-walks MROs, every
  vars() entry incl. dataclasses.Field (D:1093-1104), annotations (D:1105-1159), 10 attributes per field spec
  (D:1160-1173) and fields() (D:1174-1179). Plus about 162 function-role checks and about 520 duplicate namespace
  lookups (bindings test inside per-role loops: D:1510 17x5x4, D:1661 15x6x2).
- _typed runs about 80-100 times (about 91 for a USD-M perpetual with top and mark), all inside one OwnedInstrument
  construction (D:1420; __post_init__ D:315 -> D:309; fresh annotations dict D:302): 11 at OwnedInstrument level, the
  10 SymbolSnapshot fields (MM:738-747) via D:277-285: ContractRecord about 37 (20 fields D:153 + strict model_validate
  and _same_native D:233-234), BookTop about 13, MarkPriceTick about 15, None fields 3 each; each leaf also passes the
  clone wrapper role check (D:1288-1310).
- Every stream frame also runs a CONNECTION invocation (supervisor.py:768-772 -> A:1129); A:1141 builds an
  OwnedConnection for every link runner (A:873-879, get_type_hints D:304) and keeps one. Mark-array frames and REST
  batches apply N symbols without yielding (S:619-620, S:637; refresh.py:462-481; reconcile.py:646-655, 707): N x 32.
- Series path (A:853-867, D:1315-1353) rebuilds the full candle history on every publish (matches the candles.py
  samples); not addressed by B.

## 2. Candidates
- B (rank 1): compile each check point's definitions into one verification plan at definition time (D:1189,
  D:1253-1256, D:1445-1448, D:1637): unique (kind, MRO) rows, surfaces with names/identities, annotation rows,
  field-spec rows, fields() rows; verify with C-level iteration (all(map(operator.is_, ...)) held in the plan
  closure); each `for definition: require_class(definition)` (D:1232, D:1347-1348, D:1513-1514, D:1679-1680) becomes
  one plan call; bindings test hoisted out of role loops (D:1510, D:1661). No cache, no verdict, no trusted identity:
  every check point (incl. before/after pairs D:1563/1569, D:1591/1598, D:1683/1685, D:1689/1700) re-reads live state,
  order kept (Field surface before field-spec getattr; annotate fn before __annotations__ getter; key types before
  .get D:1156, D:1165); the plan function gets a role row wherever _require_checked_market_class has one (D:1193,
  D:1258, D:1450, D:1642). Risks: exception type drift (KeyError -> same TypeError), single-name itemgetter scalar,
  a missed role registration, bounded gain (_typed/pydantic untouched). Files: D (optionally I:211-219).
- C (rank 2, needs owner approval): row operations use an accessor verifying the origin chain (I:179-222), the
  _QualityPassOperations definition and operation roles but not the five quality-data definitions; saves 10 of 32;
  removes a cross-path tripwire.
- D (rank 3, not recommended now): one producer invocation per array frame/REST batch; changes key/fence meaning
  (R:298-317).
- Rejected: identity/version caches (pure Python cannot detect in-place class-dict changes), slower cadence (relaxes
  TTL), moving ingest off the loop.

## 3. Recommendation: B, then measure; C only with approval if the router still fails
- Cost test tests/unit/risk/test_market_source_event_cost.py: reuse _captured_world/_drive_row (T2:776-789) and the
  sys.monitoring PY_START counter (T1:78-100, T2:719-749); one book-top: _require_checked_market_class 32 now -> 0,
  plan calls exactly 6, _typed equals the pinned baseline, get_type_hints 0, OwnedInstrument.__init__ once (as T2:843);
  pin total PY_START per event; an N-tick mark-array case asserts 6N plan calls.
- Must stay red: T1:334-380 (17 damages x 2), T2:1003-1019, T2:280-283, T2:520-522, T2:649-650, T2:1093, T2:1268;
  T2:1149 stays green. New hostile tests: alias/code replacement of the plan checker; replacement inside one event via
  _watch_row_copies(on_terminal) (T2:744-747) for an _InstrumentUpdate slot, the SymbolSnapshot alias and Field.name
  (after-check D:1598 refuses, no donor runs); replacement between two events; a deleted class attribute raises the
  same TypeError family.
- Native qualification: the same router diagnostic case (DIAG-P5-LOOP-STACKS / test_actual_service_primary_submit_...,
  branch claude/p5-diag-loop-stacks) before and after: loop-lag max and p99, share of samples in market-data
  processing, whether startup reaches ready within the unchanged deadline (paper_execution.py:507, 522-525, 539-540)
  judged by the existing data.loop_lag_* settings.
- Not determined: the time split between class checks, role checks and _typed/pydantic; exact _typed count; router
  event rates, symbols and link runners; whether B alone suffices on arm64; the series path cost.
