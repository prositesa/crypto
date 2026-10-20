# Native market-source test migration — proposal only

Read-only plan for API `73fa72daff684b17179710659365f971a52b7dd69110741f95aeb636a65aadf3` and cutset `e951758bb9bf2732667c8b6a1455c2b07d5b265feef6b31061645dbe3c5cffea`. No source/test edits, imports or runtime. Current27 hook paths remain exact.

The literal scan finds11 Store calls (1 production +10 calls in9 test files) and4 HubParts calls (1 production +3 tests). The existing migration is12 distinct test files. Keep the one dynamic `type(rig.hub)(parts,config)` negative aimed at its current history/candle conflict.

Proposed ownership is exactly16 test paths:12 existing constructor files, one new native-world helper, and three new test modules. The controlled legacy Writer belongs in already-owned support.py, imports L0 only, records operations and returns STALE. It never creates native source authority. Native tests use actual bundle/Hub/fixed producer identities on the SAME configured financial repository.

## Proposed existing paths

- `tests/integration/marketdata/replay.py` — HubParts:208
- `tests/unit/marketdata/hubkit.py` — MarketStateStore:616
- `tests/unit/marketdata/hubrig.py` — HubParts:616
- `tests/unit/marketdata/support.py` — MarketStateStore:284
- `tests/unit/marketdata/test_hub_candles.py` — HubParts:124
- `tests/unit/marketdata/test_publisher.py` — MarketStateStore:309
- `tests/unit/marketdata/test_reconcile.py` — MarketStateStore:180
- `tests/unit/marketdata/test_refresh.py` — MarketStateStore:72
- `tests/unit/marketdata/test_state_listing.py` — MarketStateStore:40
- `tests/unit/marketdata/test_state_marks.py` — MarketStateStore:189
- `tests/unit/marketdata/test_state_tops.py` — MarketStateStore:264, MarketStateStore:328
- `tests/unit/marketdata/test_view.py` — MarketStateStore:246

## Proposed new paths

- `tests/unit/ctl/market_source_support.py` — native facts/world helper; no copied source authority.
- `tests/unit/risk/test_market_source.py`
- `tests/unit/marketdata/test_owned_source_values.py`
- `tests/unit/ctl/test_market_source_wiring.py`

## Finite proof categories

- MS01 **Native SAME-world binding, no construction I/O**: Use the actual configured BinanceClockBundle with a real financial book and actual public parsed scripted HTTP data plus native Hub components. Assert backend/root/service/Clock/store/tracker/supervisor/book/reconcile/candle identities and one-time ready binding. Reject unbound, second bind, equal-but-distinct/foreign repo or service/Clock/Hub, and donated raw provider/frame/token before source I/O. No source-ready flag or fake report.
- MS02 **All actual Root carries**: Capture actual one Root and complete all configured financial snapshots/receipts/contexts/records/H1/cash, market and clock children. Genuine financial commit, clock probe install and clock invalidate preserve latest market child. Actual source updates preserve latest financial and clock children; initial market absence is explicit. Check all four current Root constructors at memory_store923/1094/1145/1168; do not fabricate a root.
- MS03 **Positive predecessor strict WHOLE Root CAS**: A real selector pulls a fixed native producer outside the same Lock. Gate before CAS; publish genuine financial winner or clock update while source candidate prepares. Candidate returns STALE with no hidden retry and no changes to the winner Root or full financial graph. Conversely real source observation publication stales an already prepared actual financial request under current conservative CAS; this is not a permission epoch per tick.
- MS04 **Latest-root known closure and ABA**: Actual listing/session/link/book/proof/series/source/legacy-quality control closes on latest Root, even after genuine unrelated book publication and even for empty affected symbols. A->B->A equal outward values never revive the old predecessor. Inject a concrete later local/mirror failure and assert closure survives plus every financial/clock reference remains latest.
- MS05 **Copy failure/lock boundary/return loss**: Use actual coherent copy/provider seams after source exists, never guess a serializer. Deep validation/copy and public return graphs occur outside actual same publication Lock; constant shell/predecessor/swap only inside. Before-swap failure publishes no candidate. Post-swap return-copy failure leaves the actual committed Root intact. Tests use real Lock wrappers and fail-fast callbacks rather than hanging under a bad mutant.
- MS06 **Full actual listing plus tracker composite**: Actual UniverseRefresher public response retains full Listing records/skipped/fetched-host UTC and accepted mono. Check both Store and Tracker completed outputs; never sample halfway through set_listing. Same-record read refresh preserves old quality time; true descriptor/status/add/remove change closes first. Native malformed/default-erased/extra/bool originals refuse before reconstruction. Direct standalone Store remains legal diagnostics but cannot claim full Tracker source association.
- MS07 **Whole schedule and selected stream groups**: Actual ScheduleKeeper response retains complete TradingSchedule plus actual selected/held SessionState groups and original stream-vs-schedule receipt identities. Fresh stream/schedule mismatch remains a mismatch. Governed segment/session transition closes before fallible _take/mirrors; missing schedule remains None.
- MS08 **Real observations, books and proofs**: Decode genuine captured top/mark/depth through actual Store/Synchroniser/Reconciler. Check complete immutable book view/facts/proofs/sequence/generation/connection/original receipts; no LocalOrderBook machine alias installed. An ordinary changed row shares unchanged owned private rows and does not increment governing identity; it still replaces Root and may stale work. Actual DESYNC/detach/proof mismatch/loss closes before repair.
- MS09 **Connections and control with no affected instruments**: Use actual supervisor live/lost/stopped transitions and native complete ConnectionFacts, actual generations or honest None, all ack/frame/ever-live/phase fields. Empty affected-symbol disconnect still closes. Preserve original invalidation fields/store epoch; never manufacture observation time in backend/capture.
- MS10 **Native closed series and nullable candles**: With actual native history enabled, feed actual closed and forming klines plus REST pages through CandleStore/Keeper, retaining only real closed bars, coverage/count/first/last/gaps/incomplete/facts and original observed mono or honest None. Gap/fail/abandon/source replacement closes before repair; unchanged rows share private originals. Native history=None legitimately has no native CandleStore and no bars/StageA claim. Command-local market_history539 CandleStore is not Hub lineage. External CandleFactsSource semantics await exact finite API.
- MS11 **Quality full/partial and pre-mirror closure**: Actual publisher includes every row incl EXCLUDED/LISTING_UNKNOWN with exact provisional/final/global and original pass time; since/receipt stamps remain older/nullable. Full source output is pulled only after actual local pass completes; Root STALE never resurrects old association. Direct legal partial/unknown-symbol legacy writes keep old identity/getter behavior while native complete association closes BEFORE a failing local mirror. No rollback of actual hysteresis/ask-proof history is claimed.
- MS12 **Honest source times/no hidden current reads**: Capture is detached history and makes no Clock/source/freshness/re-evaluation calls. REST listing/schedule/other raw host stamps remain HOST_UTC_UNMAPPED; legacy quality judgment_utc_ns remains None. Exchange event_ms remains distinct. No adding current offset/collection-now stamp and no fabricated corrected SymbolQuality/GlobalQuality or ENTRY certificate. Existing StageA upperceil/public source consumer remains outside this slice.
- MS13 **Deep strict graph and aliases**: For each required DTO model/dataclass original, reject missing/paired-default-erased/extra/wrong-native/bool/enum/Fraction/model_copy forgeries before repair. Use fresh actual caller producer graphs. Mutate caller originals and independent outward captures, nested policies/records/books/proofs/series/quality separately; private Root and second capture stay unchanged. Do not use numeric Decimal 0E-8 as a false mismatch or normalize original wire claims.
- MS14 **Duplicate/minimal reduction preserved**: Actual exact financial duplicate returns its original complete receipt before new source pull/clock/TTL, with all ledger/cash/audit unchanged. Genuine existing minimal reduce/close path works with absent market/quality sources and source pull bombs; do not build ENTRY dependencies or claim a new full admission fence.
- MS15 **Native runtime and legacy compatibility**: Exercise actual native wiring composition without donating an arbitrary backend; one existing repository, actual native hub, one meter/window/clock service and unchanged resource cleanup. Preserve MarketView exactly five methods and legacy stored verdict/global identity. Current admin real-wiring fcntl and entry pywintypes portability debt stays explicit; no stubs, hidden platform skips or source portability changes.

## Consumption and remaining exact choices

The696-file AST scan retains82 transitive test modules and14 helper consumers; exact maps and source hashes are in `market-source-constructor-consumers.json`. This is static consumption, not collected/executed coverage. Proposed existing focused union is91 modules plus three new modules and five architecture selectors; root must select supported actual OS scopes transparently. It adds direct standalone backfill, native wiring, root/cash/clock carries and the static import tripwire omitted by the Store/Hub helper closure.

Before code, adopt exact required source_writer argument, native backend factory/bind names and concrete admin bridge path. Resolve nullable native candles and known quality closure before a fallible local mirror. No new constructor or serializer is guessed here. Preserve valid no-history=None and actual command-local candles as distinct from Hub lineage.

Unmapped legacy quality UTC and REST HOST_UTC_UNMAPPED stay truthful. This plan cannot prove a missing full source-aware ENTRY fence, common virtual ledger,69 clauses/P-prelude, dispatch or full R11. Current entry/Vault portability and Windows SystemCA failures remain explicit; no stubs or hidden skips.
