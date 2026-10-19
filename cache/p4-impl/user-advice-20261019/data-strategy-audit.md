# Advice audit: actual data and strategy support

Read-only source review by `/root/venues_review`,2026-10-19, same canonical claim. **21 topics mapped to37 pinned source/test/spec/plan files in the companion JSON. No feature or strategy is accepted by this audit.** Root supplied the categories and5m/final2m claim, not the full wording of the long advice; current external-provider/Polymarket/CPI/RL facts are root's separate official-source review. No data fetch, router call, experiment, test, mutant, install, product/docs edit, commit or sync was performed here. Tracked source remains frozen; R10/R11 acceptance remains incomplete.

The useful distinction is between three layers: current price/book/quality and pure risk code; substantial separate raw research recorders; and the still-unimplemented Intel/strategy/execution/learning applications. A list of desired features or an output enum is not the third layer. Public recorder collection is also not proof of usable history, continuous current upstream success, a working predictor or executable profit.

## What actually exists

- **Binance market-data foundation:** tops, mark/index/funding readings, candles with taker-buy fields, exchange trading sessions, snapshot/diff book rebuilding, sequence/gap/quality handling and clock/loop latency measurement. See `market_models.py:238/:326/:452/:516`, `marketdata/book_sync.py:1`, `ingest.py:1`, `loopmon.py:43/:111`. Existing tests read: raw depth equality (`test_parse_market_rest.py:220`), broken-chain withdrawal (`test_book_sync_core.py:399`), top cross-check (:524), and unknown latency (`test_loopmon.py:124/:134`).
- **Pure risk/cost foundation:** `risk_money.py:867/:942/:1028` opening cost, signed funding and loss terms, own-position liquidation estimate (:709), and evaluator liquidity/impact caps (:2158). Funding-side/adverse-cost/venue-interval goldens exist (`test_risk_math_golden.py:1129/:1216/:1679`); measured impact can only shrink size (`test_engine_execution_caps.py:393`). This is not an implemented OMS, measured own-fill cost feedback or a completed operational funding strategy.
- **Separate public tape recorder:** `.cache/recorder/tape_recorder.py` keeps Binance liquidation samples/gaps (:6/:430), OI/taker-ratio/basis metric requests (:94/:597), Kraken raw trade types/ticker OI/funding (:870/:989), depth and crossvenue funding snapshots (:1149). Tests preserve reconnect/gap/raw trade behavior (`test_tape_recorder.py:268/:469`) and offline funding response handling (:1021). These are real collector implementations; this audit did not establish the actual successful response span/coverage of any feed or a6–12month usable dataset.
- **Separate crossvenue top recorder:** `.cache/recorder/xv_tops.py:1/:1038` records13 mapped coins' bid/ask across4venues, gap/sequence state, one Kraken FX index route and latency rows. Tests check names/venues (:126), seq gaps (:361) and independent venue/symbol identity (:489). This can support later research on slower basis/funding/lead-lag effects. It is not a two-leg execution engine or proof of arbitrage.

The main Phase3 parser **deliberately** turns aggTrade/forceOrder and other uncatalogued streams into UnknownEvent (`parse_stream.py:55`, `market_ports.py:310`). `test_parse_stream.py:376`–393 explicitly pins that behavior. Do not describe raw tape from a separate recorder as current integrated Intel CVD/OFI/liquidation analysis.

`src/trader/intel/__init__.py`, `execution/__init__.py`, `learn/__init__.py`, and the Bybit/OKX adapter packages currently contain scope docstrings. Their text says where future implementation belongs; it does not establish a running service. Current main VenueId at `venues.py:86` represents3venues; the4venue raw collector is not equivalent to completing Kraken's domain/adapter/settlement integration.

## Topic disposition

| Topic | Actual narrow state | Missing/possible next step |
|---|---|---|
|News/announcements/social sentiment|Planned; NEWS_SHOCK is only output vocabulary (`brain_outputs.py:283`). Intel is a stub.|Verified-source/time/dedup/rumor-safe news ingestion and causal event policy, not a generic sentiment trading rule. No raw text becomes trusted evidence.|
|On-chain/whale/exchange flows|No producer found. `MARKET_INTELLIGENCE.md:111/:223` is a plan and explicitly calls unconfirmed exchange flows UNAVAILABLE.|Read-only provider/entity/lag/history contract first. A wallet movement does not reveal its economic intent.|
|Order book/spread/depth|Real synchronization/quality machinery; visible L2 only.|Useful input, but not proof of executable depth or secret order identity. Preserve freshness/coverage/cancel risk.|
|CVD/OFI/VPIN/footprint/taker tape|Raw taker-buy bar fields and Kraken trade recording, no integrated feature pipeline.|Phase10 typed trade source/units/gap handling then signed-flow oracles and held-out validation (`p10 PLAN:1109/:1250`).|
|Iceberg/spoofing|No validated economic detector. Broken-data checks are not manipulation inference.|Persistence/cancel/execute estimates and false-positive validation; label ESTIMATE. ICEBERG in a rejected-order fixture is not a detector.|
|Funding|Actual rate/time data and signed/adverse pure risk math; raw research recording.|Funding crowding/reversal/carry or hold-edge policy remains later integration/research. Predicting future rates is not the same as reading current funding.|
|Open interest/basis/ratios|Raw recorder implemented, main OI_CHANGE feature absent.|Audit actual coverage/units/time first; no directional inference or long-history claim from the endpoint table.|
|Macro calendar/CPI/FOMC|Exchange tradingSchedule and SessionCalendar are implemented types/ports for trading hours.|They are not CPI/consensus/actual/revision feeds. Static FOMC/FRED appears in planned source/features only (`MARKET_INTELLIGENCE:112`, `p10:1111`).|
|Liquidations/heatmaps|Observed Binance sample messages and Kraken raw liquidation trade types; own-position liquidation math.|No all-market future-level heatmap. A density model must disclose entry/leverage/coverage assumptions. Past prints do not reveal every future liquidation.|
|DXY/equity/ETF flows|TradFi future metadata/session categories only.|No verified external DXY/equity/ETF-flow ingestion. A futures proxy price is not ETF creation/redemption flows.|
|Borrow/gas/mempool|No source/model implementation.|Optional read-only context only after access/coverage/value checks. Futures funding is not spot borrow cost; no wallet or DeFi writes authorized.|
|Options IV/gamma/skew/max pain|No option chain, Greeks or surface pipeline.|Possible later read-only research with source/expiry/settlement assumptions. `brain_scoring.gamma_0` is autocovariance, not dealer gamma. No options-trading support.|
|Miners/stablecoin supply/SSR|No implementation; stablecoin source is planned (`MARKET_INTELLIGENCE:109/:223`).|Define metric and causal point-in-time data. PF_USDTUSD price/peg is not stablecoin supply or SSR.|
|DeFi metrics/GitHub activity|No feature producer/model.|Read-only research is distinct from DeFi execution. Project GitHub synchronization is unrelated to token developer-activity measurement.|
|Crossvenue spread/funding/lead-lag|13coin public top recorder and raw funding/basis inputs.|Slower futures candidates are allowed Lab scope, with pre-funded leg risk, executable prices, units/FX/costs and two-leg safety. Main adapters/coordinator remain unfinished.|
|Friction/net edge|Pure risk/cost/impact foundations exist.|Actual fills/fees/funding/reject/latency measurement, OMS and realistic Paper are unfinished; pure approved size is not a profitable fill.|
|Hour/day/session profiles|Clock/candle/session foundation; no operating hourly liquidity/edge map.|Descriptive coverage/liquidity first, then chronology/selection/availability-bias validation; no invented profitable hours (`annex:479`).|
|Latency|Data push/loop quality and recorder measurements exist.|Not actual order ACK/fill telemetry, and not an arbitrage edge. Current router performance was not remeasured here.|
|TWAP/VWAP|Execution package is a stub. P5 E14 is planned (:1505); planned initial TWAP books are SIMULATION/PAPER (:241).|No implemented live slicing scheduler. Combined-entry arithmetic or a price average is not an executor. Need OMS/reservations/partial/UNKNOWN handling and cost comparison.|
|Polymarket5m/final2m momentum/arbitrage|No adapter, binary payout/settlement/collateral model, ledger or tests found.|New product/venue/contract scope, not a configuration switch. Candle5m and binary_brier are generic data/scoring foundations, not event-market execution support. Root verifies actual market timing/fees/settlement claims separately.|
|RL/autonomous strategy training|No RL environment/trained policy/runtime found; Learn/LabCtl/Promo is a stub.|If justified later, offline/Paper causal policy research against simple baselines and governed promotion; no real-money exploration or automatic LIVE deployment.|

All exact source/test/spec/plan references above are distinguished and hash-pinned in `data-strategy-audit.json`. Empty test-reference lists on absent features are intentional: unrelated numerical tests must not be presented as feature evidence. No historical plan's provider access/default is asserted to be current verified access.

## Scope conflicts and realistic priorities

`docs/spec/RULES-PRECEDENCE.md:62` admits Binance/Bybit/OKX/Kraken **futures**, plus slower futures spread/funding/lead-lag Lab hypotheses. It keeps spot trading, DeFi/MEV and moving money between venues out of scope. Polymarket is not in those enums/adapters or the accepted execution/settlement contracts. Reading gas/on-chain/DeFi metrics would not grant account/wallet signing, borrowing, withdrawals, transfers or token approvals. No strategy bypasses deterministic Risk, human ceilings, reconciliation/protection, mandatory source sufficiency, phase gates or explicit LIVE authorization.

The smallest coherent priorities are:

1. Close existing R10 gate/mutation acceptance, then reviewed R11 context/audit/reservation integration and P5 execution/reconciliation in their original order.
2. Reuse the existing public recorders and prove actual symbol/time/units/FX/seq/gap/funding/OI/liquidation coverage. Do not confuse collection code or offline fixture tests with a complete usable dataset.
3. Build a causal after-cost simple momentum/trend baseline with matched controls, realistic Paper fills, chronological holdout and adverse cost/delay scenarios. The advice's last-minutes window is a hypothesis, not an adopted threshold or guaranteed edge.
4. Add only features with incremental evidence from already available price/depth/funding/OI data before a wide alternative-data shopping list. Start with explicit uncertainty/quality; no fabricated missing facts or hindsight release times.
5. Add verified news/calendar as optional read-only risk context where useful. Broader external metrics and RL require demonstrated benefit, source/legal/history checks, controlled research and independent promotion review. This audit authorizes no fetch/subscription/install/experiment.

No profit, current wallet performance, future settlement outcome or latest deployed runtime acceptance is established by this source audit.
