# MARKET_INTELLIGENCE - data, features, regimes, detectors, wake policy

> **Current runtime placement (user amendment, 2026-10-15; reaffirmed 2026-10-25):** the complete product runs on Linux in the CCR2116 router containers; the laptop is for development, builds, Linux tests, synchronization and browser access only. Windows stores, process controls, logon and laptop uptime are not product requirements. See [rules precedence](spec/RULES-PRECEDENCE.md) and [current architecture](ARCHITECTURE.md). Original dated platform measurements and answers remain historical references; they do not establish Linux implementation or deployment. The actual legacy CLI vault dependency is tracked as OPEN in HANDOFF until the Linux replacement passes.


Document ID: MI. Date: 2026-10-09 (Binance facts from research/binance.md, read 2026-10-08; non-Binance pages read 2026-10-09). Phase 1 of 20 (M§84): architecture only. Author role: principal architect, market intelligence.

Owns: M§12-M§14, M§15 (detection side), M§74, M§75 (data side), A§25, A§26, A§38, A§39. Components: `MarketData`, `Intel`, `OppEngine`. Artifacts defined here (GL 4.1): regime classifiers, Opportunity score, Evidence facts. Neighbours: ARCHITECTURE (`Trigger`, entry gate, NTC semantics), AI_AGENT (`Scheduler`, `Evidence`), TOOLS, RISK_PORTFOLIO (`Portfolio`), LEARNING_RESEARCH (outcome labels, setup statistics).

Conventions. V = VERIFIED (source cited; "extract" = read through a summarising fetch, re-read before implementation). RV = REQUIRES_VERIFICATION (closed by an MI-P probe, section 13). Ids: MI-D decisions, -X external sources, -F features, -DET detectors, -W wake rules, -Q quality checks, -U rules for changing the active set, -P probes. Every default value written after a key name is "proposed default - to be calibrated by evidence": a class H configuration key (GL 2.14), not a fact and not a performance claim. Units: `_ms _s _min _h _d _bps`; times are UTC `ts_utc_ns`.

Amended 2026-10-09 to apply the user's answers (`spec/readme-answers.md`, binding). Two answers change this document: RD-Q-37 (the universe is every eligible USD-M crypto perpetual under fixed, code-owned gates) and RD-Q-36 (all listed external data sources are allowed, keyed ones with a key the user enters locally). Defaults were confirmed for RD-Q-38 (two table classes in `market.db`), RD-Q-21 (money data to external providers only as fractions and R multiples) and RD-Q-29 (no Binance demo account: this document uses none). Changed passages are labelled "USER DEPARTURE 2026-10-09" or "ANSWERED 2026-10-09" with the answer row id, and "Amendments 2026-10-09" at the end lists them. What the answers do not settle (how deep monitoring goes at the size of the full universe, and how an AI removal interacts with automatic inclusion) is not decided here; it is listed in README follow-ups RD-Q-51 and RD-Q-52. Amended 2026-11-26 and 2026-11-27 (HOT-TAPE-KEPT-20261126, ALL-TRADES-ALL-VENUES-20261126, ALL-TRADES-SCOPE-PERPETUALS-20261126, COIN-M-REMOVED-20261127): "Amendments 2026-11-26" at the end lists the changed passages.

## 1. Decisions

| ID | Decision | Basis |
|---|---|---|
| MI-D01 | Facts, features, regimes, detectors and scores are deterministic code; the AI interprets and never computes or invents a market fact. One feature library serves live, `LabWorker` and snapshots, so live and backtest cannot diverge and no future bar leaks. | M§73, M§75, INV-18 |
| MI-D02 | Classifiers, MTF and Opportunities use closed bars only; the forming bar is exposed as `forming`; nothing repaints. | M§75 |
| MI-D03 | Candles are dual-source: 1m stream aggregated upward, verified against REST (5.1). | MI-Q05 |
| MI-D04 | Symbol tiers E, M, A plus Held (4). | D-31, A§38 |
| MI-D05 | Inputs are CRITICAL (failure blocks entries via NTC) or CONTEXT (failure degrades, flagged, never filled in). | M§55, INV-10 |
| MI-D06 | Every datum reaching an AI is a Fact: source, `as_of_utc_ns`, `data_age_ms`, `quality` (7.1). | M§73 |
| MI-D07 | Latency is stated: market detectors work at 1m-close resolution (up to about 60 s plus processing); sub-minute logic exists only for book events on A and Held. Not a low-latency system. | M§83 |
| MI-D08 | Detection is free, waking is not: a funnel of detector, score and caps wakes the AI, never a tick. | D-21, A§25 |
| MI-D09 | Every feature carries `FEATURE_HISTORY` in {FULL, PARTIAL, FORWARD_ONLY}; FORWARD_ONLY cannot enter backtest or promotion evidence. | D-12, 3.2 |
| MI-D10 | Binance is the only default source. External sources are adapters with `terms_checked_at`; unavailability is reported, never papered over. USER DEPARTURE 2026-10-09 (RD-Q-36): the user allowed all listed external sources, so an adapter is no longer OFF until the user enables it one by one: it is enabled in setup and goes ON only after its probe or terms check passes (MI-P08..P10) and, for a keyed source, after the user has entered the key locally. | M§4, 3.4, RD-Q-36 |
| MI-D11 | News and exchange strings are untrusted text; unverified rumours never wake a trade cycle. | M§74, D-29 |
| MI-D12 | Detector, regime and quality thresholds are class H (`intel.*`, `trigger.*`, `data.*`): the AI cannot loosen data-quality gates. AI reach here: `universe.active_set` (class A; additions are LOOSEN and gated, MI-D14, MI-D15; USER DEPARTURE 2026-10-09, RD-Q-37: the default content of A is every admissible symbol and the gates are fixed and code-owned, so the AI cannot loosen them), `create_watch`, read tools. A Strategy Version may override detector parameters only inside class H bounds `intel.bounds.*`. | GL 2.14, UD-17 |
| MI-D13 | A `MarketSnapshot` is written for every cycle including NO_TRADE, and for detector firings that did not wake (12). | M§31, M§32 |
| MI-D14 | `universe.active_set` declares its `loosen_direction`: a symbol added. Core computes `change_kind` from the applied diff: additions only = LOOSEN, removals only = TIGHTEN, both = MIXED, no difference = NEUTRAL. LOOSEN and MIXED fall under the SC-D04 interval `sec.gov.loosen_min_interval_s`; TIGHTEN never does. Only A can trade, so a larger A is a larger risk surface (4.1). | SC-D04, SC-R03, UD-17 |
| MI-D15 | A symbol enters A only if it is in M and its admission record (MI-F14) passes: warm-up complete (`intel.history.min_days`) and, on every one of the last `intel.admit.depth_samples` samples, spread <= `data.max_spread_bps` and depth cover >= `data.min_depth_cover` at `intel.opp.ref_notional_usdt`. These are class H data-and-liquidity preconditions of the same kind as eligibility, not appetite limits; the AI cannot loosen them. The gate fails closed on stale data. USER DEPARTURE 2026-10-09 (RD-Q-37): these are the "fixed, code-owned eligibility gates (spread, depth, status, listing age)" of the user's universe: status is the E rule (`TRADING`), listing age is read here as the warm-up `intel.history.min_days` (the editor's reading: no separate listing-age key exists), spread and depth are the sample conditions above; DECIDED READING (review finding DA-11, 2026-10-09; PROPOSED, the user may overrule): the gate values are class C code constants, as GL 2.14 lists the family `universe.eligible.*` (C with H restriction) and as the user's word "fixed" says: `universe.eligible.max_spread_bps`, `universe.eligible.min_depth_cover` and `universe.eligible.min_history_days` (the listing-age gate). Each value is set in the Phase 3 code, "proposed default - to be calibrated by evidence", and only a software release changes it. The class H keys `data.max_spread_bps`, `data.min_depth_cover` and `intel.history.min_days` stay the settings of the data-quality checks (MI-Q04, 5.1) and a human may only set them stricter than the constant: the effective threshold is the stricter of the two, and a setting looser than its constant is refused at load (fail closed). The AI may read the constants (GL 2.14, READ) and cannot change either layer. | M§55, M§12, D-31, UD-17, RD-Q-37 |

## 2. Architecture

```mermaid
flowchart LR
  BX["Binance REST and streams"] --> MD["MarketData: ingest, validate, books, candles"]
  EXT["External adapters: context, news, calendar"] --> IN["Intel: features, MTF, Regime Engine, news store"]
  MD --> IN
  MD --> QG["Quality gate: NTC, DATA_STALE"]
  QG --> SYS["Sys entry gate"]
  IN --> DET["Detectors"]
  DET --> OPP["OppEngine: veto, score"]
  OPP --> TRG["Trigger"]
  TRG --> SCH["Scheduler"]
  IN --> TOOLS["Evidence facts and ANALYSIS tools"]
  IN --> SNAP["Snapshots: core.db, market.db"]
  IN --> ADM["Admission records (4.1)"]
  ADM --> GOVT["set_active_universe (TOOLS): admission gate, change_kind"]
```

| Component | Does | Never |
|---|---|---|
| `MarketData` | stream and REST ingestion (including the REST depth samples of 4.1), official local order book, candle build and gap-fill, series store, freshness and sanity checks, `DATA_STALE`/`DATA_RECOVERED`, data-quality NTCs | decide, call an AI, hold an exchange secret (the one key-needing market endpoint, `historicalTrades`, is not used) |
| `Intel` | features, MTF views, regime states, correlation, news store, detectors, snapshots, admission records (4.1) | order anything, parse text into a trade |
| `OppEngine` | vetoes and scores setups, emits `OPPORTUNITY_DETECTED` | size, approve, or rank by profit promises |

## 3. Data sources

### 3.1 Binance (V: BX §13, BX-RL, BX-ENV-02, BX-FND)

| Need | Source and limits | Note |
|---|---|---|
| Candles 1m-1d | stream `<symbol>@kline_1m` (250 ms push); REST `klines` (max 1500 per call, weight 1/2/5/10 by limit) | closed-bar flag, taker-buy fields: RV, MI-P01 |
| Mark, index, funding | `!markPrice@arr` (1 s or 3 s); REST `premiumIndex`, `fundingRate` (weight 0, 500 per 5 min shared with `fundingInfo`) | `r` = last settled or live estimate: RV, MI-P02 |
| 24h stats, universe rank; top of book | `!ticker@arr`; `!bookTicker` | stream, 0 weight |
| Depth | `<symbol>@depth@100ms` plus REST snapshot (limit 1000, weight 20), official procedure with `pu` continuity (V S8); streamed for A and Held only; other M symbols get polled REST snapshots for admission (4.1) | RPI orders excluded (V) |
| Trades | `<symbol>@aggTrade` (100 ms), read live for A and Held. Core writes no trade tape: the standalone recorder records the live trades of every listed USDT- and USDC-margined perpetual contract on Binance USD-M, Bybit, OKX and Kraken (no coin-margined, dated or spot contracts; ALL-TRADES-SCOPE-PERPETUALS-20261126, COIN-M-REMOVED-20261127), and its host receive times are archival, never a trading clock (ALL-TRADES-ALL-VENUES-20261126, PUBLIC-RECORDER-RAW-CLOCK-20261124); core tapes only the hot depth20 of hot and held symbols, and scout kline_1m of every pair unless the standalone recorder already records it (HOT-TAPE-KEPT-20261126) | payload keys RV, MI-P03 |
| Open interest | REST `openInterest` (weight 1) polled; `openInterestHist` (weight 0, 5m-1d, latest 1 month, 1000 per 5 min) | no OI stream found (RV A-13) |
| Crowd positioning | `/futures/data/` `globalLongShortAccountRatio` (30 days), `topLongShortAccountRatio`, `topLongShortPositionRatio`, `takerlongshortRatio`; poll at 5 min or slower | last three: limits RV, MI-P06 |
| Liquidations | `!forceOrder@arr`: SAMPLE, largest per 1000 ms (V) | side semantics RV, MI-P04 |
| Risk context | `symbolAdlRisk` (30 min), `!contractInfo`, `exchangeInfo` | |

### 3.2 What exists historically

Bulk files at `data.binance.vision` (listing read 2026-10-09, extract; each zip has a `.CHECKSUM`; daily files appear next day, monthly on the first Monday, V BX §13). The software downloads them, verifies checksums, parses with a strict schema, never executes them.

| Dataset | Live REST reach | Bulk dump | `FEATURE_HISTORY` |
|---|---|---|---|
| OHLCV, mark, index, premium klines | from listing, 1500 per page (per-symbol depth RV) | `klines`, `markPriceKlines`, `indexPriceKlines`, `premiumIndexKlines` (V) | FULL |
| aggTrades | last 48 h only (V); `historicalTrades` 1 month, weight 200 | `aggTrades`, `trades` (V) | FULL via dumps |
| Funding | REST, 1000 per page (V) | monthly `fundingRate` (V) | FULL |
| Open interest | latest 1 month (V) | daily `metrics`, BTCUSDT from 2020-09-01 (V listing); columns and granularity RV | PARTIAL until MI-P05 |
| Long/short ratios | 30 days (V) | probably inside `metrics` (RV) | PARTIAL |
| Top of book | none | `bookTicker`, BTCUSDT from 2023-05-16 (V listing) | PARTIAL |
| Depth | none | `bookDepth`, BTCUSDT from 2023-01-01 (V listing); schema RV | PARTIAL |
| Liquidations | none market-wide (`forceOrders` is the user's own) | no folder in the listing (V) | FORWARD_ONLY |
| News, on-chain, macro, sentiment | per adapter (3.4) | none | FORWARD_ONLY unless an adapter proves history |

This corrects BX-DC-19: OI history is not limited to one month if the `metrics` dump holds it. The Lab may backtest FULL features, and PARTIAL ones inside their covered span, labelled; liquidation, book-wall and news features accumulate forward from the first recorded day and serve OBSERVE/PAPER/SHADOW evidence only.

### 3.3 Request and stream budget (arithmetic on keys; N_M = monitored count)

| Item | Formula | N_M = 25 |
|---|---|---|
| OI polling | N_M x 60 / `intel.poll.oi_s` (60) weight per min | 25 of 2400 per min (V BX-RL-01) |
| Ratio polling | 4 x N_M per `intel.poll.ratio_s` (300) | 100 per 5 min vs 1000 cap |
| Bootstrap | (8 frames + 1 extra 15m page for `intel.history.min_days`, 5.1) x N_M x 10 weight | 2250 once, paced over several minutes inside `rate.ip_weight_fraction` (default 0.5 = 1200 per min, EXECUTION) |
| Streams | 2 per M symbol, 2 more per A or Held, 4 global | far below 1024 per connection (V); rotate before 24 h |
| Admission depth samples (4.1) | (N_M minus symbols with a local book) x 20 x 60 / `intel.admit.depth_sample_s` (600) weight per min; weight 20 per snapshot at limit 1000 (3.1) | at most 50 of 2400 per min (V BX-RL-01) |

OI plus admission polling at N_M = 25 is at most 25 + 50 = 75 weight per min, about 3% of 2400, before depth resyncs and execution traffic; ratio polling has its own cap (above). On HTTP 429 non-essential reads stop (design rule BX-DC-12), the admission samples go stale and admission fails closed (MI-D15). Depth resyncs are bounded by `book.max_resyncs_per_hour`. aggTrade and depth message rates under Python asyncio on the deployed Linux router runtime are RV (MI-P12); the fallback is fewer depth symbols, never skipped checks.

USER DEPARTURE 2026-10-09 (RD-Q-37): the table and the paragraph above were computed for N_M = 25 and a handful of active symbols. With a universe of every eligible perpetual, N_M is the number of symbols `exchangeInfo` reports in E at the time; that count is not known here and is read by the first `MarketData` run. Arithmetic on the formulas above (not a measurement): ratio polling (4 x N_M per `intel.poll.ratio_s` = 300 s against the cap of 1000 per 5 min) reaches its cap at N_M = 250; OI polling plus admission sampling for symbols with no local book (N_M plus 2 x N_M weight per min) reaches `rate.ip_weight_fraction` (1200 per min) at N_M = 400, before depth resyncs and execution traffic; the bootstrap costs 90 weight per symbol once (N_M x 90); streams (2 per M symbol, 2 more per A or Held, 4 global) reach 1024 on one connection at N_M = 255 when A equals M; and the local order book and tape of every A symbol (`@depth@100ms`, `aggTrade`) is the open load of MI-P12. The design as written therefore does not cover full local books and tapes for every admissible symbol. The answers do not say how deep monitoring goes at that size (full feeds for all, tiered feeds, or a ceiling on the number of symbols); that is not decided here (README follow-up RD-Q-51).

### 3.4 External sources (USER DEPARTURE 2026-10-09, RD-Q-36: allowed by the user; each ON only after its probe or terms check passes and, if keyed, after the user enters the key locally; earlier rule: all default OFF, user enables per source, Q-MI-1)

| Id | Need | Access and facts read | Caveats |
|---|---|---|---|
| MI-X01 | BTC dominance, total cap | CoinGecko `/global`, field `market_cap_percentage.btc`, refreshed every 10 min; Demo plan 100 calls/min (V extract, docs.coingecko.com) | page shows the Pro host and key; keyless or Demo access and attribution terms RV (MI-P08). Fallback `LOCAL_PROXY`: BTC share of USDT-perp quote volume from `!ticker@arr`, quality PROXY |
| MI-X02 | Stablecoin supply, peg | DefiLlama `api.llama.fi`: `/stablecoincharts/all`, `/stablecoins`, `/stablecoinprices`; no key; limit "Standard", no number; stablecoin dominance is Pro (V extract) | price semantics RV. USDT is the margin asset of USDⓈ-M, so a depeg is a systemic input |
| MI-X03 | Sentiment | alternative.me `/fng/`, daily; attribution next to displayed data required, commercial use allowed with it (V extract) | method unverified; context only, quality PROXY |
| MI-X04 | On-chain | Coin Metrics Community API, no key, 10 requests per 6 s per IP, licence linked as CC BY-NC (V extract) | metric coverage of the community tier and commercial status RV; no verified source of exchange flows, so those report UNAVAILABLE |
| MI-X05 | Macro calendar | Federal Reserve FOMC page: 2026 meetings listed, 2027 tentative until confirmed (V extract). FRED `releases/dates` needs an API key (V extract) | key via `Vault` if enabled; cross-asset prices have no verified source (RV); data-only TradFi perpetuals (BX-ENV-08) are a candidate, RV |
| MI-X06 | Exchange notices | Binance announcement push topic `com_announcement_en`; fields `catalogId`, `catalogName` (example "Delisting"), `publishDate`, `title`, `body`, `disclaimer`; changelog 2025-07-21 (V extract) | connection URL, auth, terms not stated: RV (MI-P09). ON after the probe |
| MI-X07 | Headlines | GDELT DOC 2.0 (rolling 3-month window, terms not stated); CryptoPanic docs unreadable | RV; OFF |

mempool.space (BTC fees and hashrate; limits enforced with bans, V extract) is a possible MI-X04 companion and stays OFF.

State of each source after RD-Q-36 (USER DEPARTURE 2026-10-09; the user wrote "everything available" and named three groups: Binance announcements plus the static FOMC calendar; CoinGecko, DefiLlama and alternative.me; Coin Metrics and a FRED macro key). MI-X01 and MI-X02: allowed, ON after MI-P08. MI-X03: allowed, ON (attribution shown, quality PROXY). MI-X04: allowed; the answers call Coin Metrics keyed while the research reads the Community API as keyless (V extract), so the community tier runs without a key and a Coin Metrics key, if the user has one, is entered locally; ON after MI-P10 (RV, README follow-up RD-Q-54). MI-X05: the static FOMC calendar is allowed and ON; FRED is allowed with a key the user enters locally, ON after MI-P10 and the key. MI-X06: allowed, ON after MI-P09. MI-X07 (GDELT, CryptoPanic) and mempool.space were not in the user's three groups: allowed in principle under "everything available", OFF until a probe or a terms reading shows access (their terms are not stated or unreadable, RV; follow-up RD-Q-54). Keys: entered through the same local secret path as the other secrets (`ctl secret set`, hidden prompt, README RD-F-03), stored in `Vault`, never visible to an AI (INV-12) and carrying no exchange authority; SECURITY and DEPLOYMENT_DESKTOP are asked to list them in their secret registry. Every source keeps its `source_class`, reliability A to D and verification label (section 10); rumors and unverified news never trigger trades (MI-N2, MI-N3, M§74).

An adapter has state AVAILABLE, STALE or UNAVAILABLE. A tool or Evidence field built from an UNAVAILABLE adapter returns `DATA_UNAVAILABLE` (GL 2.12) with `quality=UNAVAILABLE`.

## 4. Universe and symbol selection (M§12, A§38, A§39)

| Tier | Rule | Owner |
|---|---|---|
| E eligible | `exchangeInfo`: `PERPETUAL`, quote USDT, status `TRADING`, ASCII, not TradFi (BX-DC-16); refreshed every `exchange_info.refresh_s` and on `!contractInfo`. ANSWERED 2026-10-09 (RD-Q-37): this rule already excludes TradFi perpetuals, SETTLING symbols, quarterlies and non-USDT quotes, as the user's universe requires | code, class C with H restriction |
| M monitored | USER DEPARTURE 2026-10-09 (RD-Q-37): every symbol in E that has `intel.history.min_days` = 30 of bars, else WARMUP: regime UNKNOWN, not scored. The top-K rank no longer bounds M. Earlier rule: E and (top `intel.universe.monitor_top_k` = 25 by 24h quote volume from `!ticker@arr`, or in A, or Held, or pinned in `intel.universe.pinned`, class H, default empty), re-ranked every `intel.universe.rerank_s` = 900, leaving only after `intel.universe.leave_hold_s` = 3600 outside the top K. The keys stay defined; whether they still order polling priority at this size is open (README RD-Q-51) | code |
| A active | USER DEPARTURE 2026-10-09 (RD-Q-37): by default every symbol in M that passes the admission gate of MI-D15, computed by code at each evaluation; the five-symbol seed (BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT, D-31) is no longer the starting set. The AI keeps `set_active_universe` as before (RISK_GOVERNOR; an addition must be in M and pass the admission gate and counts as LOOSEN, a removal as TIGHTEN, 4.1); how an AI removal and the automatic inclusion interact is open (README RD-Q-52); interim rule until the user answers (PROPOSED, fail closed, review DA-11): a removal by the AI stays in force, code never adds a removed symbol back, and the AI re-admits a symbol only through its own addition (LOOSEN, MI-U1) | code (default content), AI class A (changes) |
| Held | any symbol with a position or working order, even after removal from A; full feeds stay until flat | code |

Only A receives ENTRY wakes and entries (`RISK.SYMBOL_NOT_ACTIVE` otherwise). Opportunities on M symbols outside A are scored, flagged `in_active_set=false`, never wake ENTRY, and appear in `get_opportunities(scope=MONITORED)` and the GOVERN Evidence Pack together with their admission status: the evidence for widening A. Rank-based selection of M was self-scaling and needed no absolute volume floor (USER DEPARTURE 2026-10-09, RD-Q-37: M is no longer rank-based); admission to A adds a depth floor expressed in the reference notional, because A is where orders go (4.1). Sector tags (majors, L1, L2, DeFi, memecoins: M§12) come from `exchangeInfo.underlyingType/underlyingSubType` (fields V BX-FLT-01; values RV, MI-P07) with a human override `intel.sector_map`; unmapped = `UNMAPPED`. Spot data is not ingested in v1 (UD-13). A symbol leaving E becomes EXCLUDED or REDUCE_ONLY through `Adapter`/`Sys`; `Intel` stops scoring it.

### 4.1 Changing A: classification and admission gate (MI-D14, MI-D15)

Only A members can trade, so adding a symbol is the one direction in which `universe.active_set` increases what the AI can put at risk. Eligibility alone (E) lets any USDT perpetual in, including thin or newly listed ones. This section fixes the loosening direction (SC-R03) and the entry conditions for an addition. The pipeline stays SC-D04's; MI supplies the facts and the rules for this key.

```mermaid
flowchart TD
  C["SC-D04 validation step for set_active_universe"] --> E{"Added symbol in E?"}
  E -->|"no"| RI["rejected_ineligible"]
  E -->|"yes"| M{"In M?"}
  M -->|"no"| RA["rejected_inadmissible: NOT_MONITORED"]
  M -->|"yes"| G{"Admission record fresh and passing?"}
  G -->|"no"| RB["rejected_inadmissible: reason codes"]
  G -->|"yes"| D["Applied diff"]
  D --> K["change_kind: LOOSEN, TIGHTEN, MIXED, NEUTRAL"]
  K --> R["SC-D04 continues. LOOSEN or MIXED: evidence class, interval check, confirmation, audit row, PENDING until activation. TIGHTEN or NEUTRAL: audit row, swap at once"]
```

| Id | Rule |
|---|---|
| MI-U1 | Direction. Core computes `change_kind` from the applied diff: additions only = LOOSEN; removals only = TIGHTEN; both (a swap included) = MIXED; no difference = NEUTRAL and no new version (a pending version is still superseded, TL-V7). A removal-only call is TIGHTEN: never gated, effective at once, and it supersedes a pending addition (SC-D04 rule 2). A swap is MIXED and therefore pending as a whole (SC-D04 rule 3), so to drop a symbol at once the AI submits the removal as its own call. A removed symbol with an open trade stays Held under reduce-only management (TL-29). The AI-declared `direction` in `sch.govern` (target ACTIVE_UNIVERSE, AI_AGENT) is a claim: the audit row stores the computed `change_kind` and any mismatch. |
| MI-U2 | Rate limit. LOOSEN and MIXED fall under `sec.gov.loosen_min_interval_s` (SC-D04). The interval limits how often A can widen, not by how many symbols (Q-SC-02, Q-MI-8). |
| MI-U3 | Candidate pool. An added symbol must be in M. The AI has no tool that nominates a symbol for monitoring, so its pool is the top `intel.universe.monitor_top_k` by 24h quote volume, the symbols in leave-hold, Held symbols, and the human pins (Q-MI-7). A symbol outside that pool becomes addable only after a human pin or after it enters the top K and passes MI-U4. USER DEPARTURE 2026-10-09 (RD-Q-37): M now contains every symbol in E, so the pool is every eligible symbol; the top-K clause and `intel.universe.pinned` no longer narrow it, and Q-MI-7 is superseded. |
| MI-U4 | Admission gate. Core reads the stored admission record (MI-F14) of each added symbol at call time and never uses numbers supplied by the AI. A symbol is refused with the listed reasons if: `NOT_MONITORED` (not in M); `HISTORY_SHORT` (WARMUP: fewer than `intel.history.min_days` of complete bars, or gaps); `SAMPLES_INSUFFICIENT` (fewer than `intel.admit.depth_samples` samples); `DEPTH_THIN` (depth cover below `data.min_depth_cover` at `intel.opp.ref_notional_usdt` in any sample of the window); `SPREAD_WIDE` (spread_bps above `data.max_spread_bps` in any sample); `DATA_STALE` (newest sample older than `intel.admit.max_age_s`, or a CRITICAL input of section 11 other than depth is stale); `NTC_ACTIVE` (a symbol-scoped NTC of section 11 is active). Every sample of the window must pass, so one momentary book does not admit a symbol. |
| MI-U5 | Partial application. Refused additions are not added and are listed in `rejected_inadmissible[]` as {symbol, reason[]}; the rest of the change applies, and `change_kind` is computed on what was applied (the same pattern as `rejected_ineligible`). When nothing remains to apply: no version, no audit row for a change, code `TOOL.SYMBOL_NOT_ADMISSIBLE`. The call itself stays in the tool-call ledger. |
| MI-U6 | Flags. The audit row carries `change_flags`: `ADMIT_BELOW_TIER_RANK` (an added symbol is outside the current top K and is in M only through leave-hold, Held status or a pin) and `ADMIT_BULK` (additions in one change >= `intel.admit.bulk_n`). USER DEPARTURE 2026-10-09 (RD-Q-37): with M equal to E the first flag would fire for most additions and its use is open (README RD-Q-52). A set flag raises the `Notify` severity; DP-PG7 already lists every `set_active_universe` call and flags loosening, and is to show these flags too (A-MI-06). The audit row stores the ids of the admission records that admitted each symbol. |
| MI-U7 | Scope. The gate checks that history and displayed liquidity exist at the reference notional; it does not rank symbols, judge manipulability or fit to a strategy. It applies when the AI adds a symbol, evaluated at acceptance, and again at every ENTRY decision on any symbol, an A member or not (review finding DA-11, 2026-10-09): the stored admission record (MI-F14) is read at its current age and a symbol that no longer passes (`HISTORY_SHORT`, `DEPTH_THIN`, `SPREAD_WIDE`, `DATA_STALE`, `NTC_ACTIVE`) gets no entry, through MI-Q04 and the Opportunity vetoes (9), whether or not it is still in A. A later degradation, including one during the PENDING period of a LOOSEN (`sec.gov.loosen_effect_delay_s`, default 1800 s in SECURITY SC-14.2), is handled by the existing entry checks: entries on the symbol meet MI-Q04 and the Opportunity vetoes (9), and removal stays the AI's decision. The seed set is written by SYSTEM at installation and is not gated; WARMUP still blocks scoring. USER DEPARTURE 2026-10-09 (RD-Q-37): the content written by SYSTEM is the admissible set computed by code (MI-D15), not the five-symbol seed; the admission gate is the same, so a symbol that fails it is not in A whoever would add it. |
| MI-U8 | Visibility. `get_opportunities(scope=MONITORED)` and the GOVERN Evidence Pack carry for each M symbol outside A its `admission` summary (`admissible`, `reasons[]`, `depth_cover_min`, `spread_bps_max`, rank, `in_top_k`, `as_of_utc_ns`), so the AI sees what the gate will say before it asks. |
| MI-U9 | Requirements on others. TOOLS: TL-29 returns `change_kind`, `change_flags` and `rejected_inadmissible[]`, and adopts `TOOL.SYMBOL_NOT_ADMISSIBLE` (AI-facing wording: "Symbol not admissible now: {reason}. Nothing was changed for it."); its wording "removals are never delayed" is to read "a removal-only call is never delayed" (MI-U1: a swap is MIXED and pending as a whole). SECURITY: SC-R03 names MARKET_INTELLIGENCE as declaring `loosen_direction` for `universe.active_set` (MI-D14); RV-TL-10: the `admission` summary (MI-U8) and the stored MI-F14 record it summarises are computed by deterministic code from recorded data, so they can serve as the code-written record for universe additions; whether that is what SC-D04 rule 4 calls the "feasibility record" is SECURITY's to confirm (A-MI-09). ARCHITECTURE: an event name for the notification of an active-set change (A-MI-06). |

Keys (class H, `intel.admit.*`, each "proposed default - to be calibrated by evidence"): `depth_samples` 6, `depth_sample_s` 600 (a symbol that newly joins M needs about one hour of samples), `max_age_s` 1200, `bulk_n` 3. The depth-cover and spread thresholds are the existing `data.min_depth_cover` and `data.max_spread_bps`; the reference notional is `intel.opp.ref_notional_usdt`. Samples come from the local book where one is kept (A, Held), otherwise from a REST depth snapshot at `book.snapshot_limit` (budget in 3.3). Displayed depth can be spoofed and a gate on it is passed by a spoof that persists across the window; residual risk 2 states what remains.

## 5. Multi-timeframe model (M§13)

### 5.1 Candle pipeline (MI-D03)

1. Bootstrap each of the eight frames by REST (`klines`, 1500 bars per page), with further pages until the frames of `intel.critical.timeframes` cover `intel.history.min_days` (at the default 30 days only 15m needs a second page: 1500 bars of 15m span 15.6 days). 2. Live: closed `kline_1m` bars (closed flag once MI-P01 confirms it, else next open time) feed one pure aggregation function for 3m, 5m, 15m, 30m, 1h, 4h, 1d on UTC epoch buckets (alignment of 3m, 4h, 1d: RV, MI-P01). 3. Verify: at each close of 1h and above, and on a sample of lower frames, compare with REST (`limit=2`); a mismatch beyond `data.candle_vol_tol_frac` replaces the bar by the REST bar, logs an incident, raises MI-Q05. 4. Gaps: a missing 1m bar is back-filled by REST before dependent features run; unresolved = `INCOMPLETE`. 5. After sleep or reconnect all series are STALE until steps 4 and 3 pass.

### 5.2 Per-timeframe state and agreement

`TfState` per symbol and timeframe, from closed bars: `trend_state` (UP, DOWN, FLAT from EMA stack, slope/ATR, efficiency ratio), `momentum`, `volatility_pct`, last confirmed swing high and low, `range_position`, `bars_available`, `last_closed_ts`, `forming`. Layers (`intel.mtf.layers`): CONTEXT {1d, 4h}, SETUP {1h, 30m, 15m}, TRIGGER {5m, 3m, 1m}. `alignment_score` = sum(w_tf x s_tf) / sum(w_tf), s in {+1, 0, -1}, weights `intel.mtf.weight.<tf>` (higher frames heavier).

| Pattern | `conflict_type` |
|---|---|
| all layers share a sign | ALIGNED |
| CONTEXT and 1h agree, 30m/15m oppose | PULLBACK |
| PULLBACK and TRIGGER sign equals the CONTEXT sign (the M§13 example: 1D, 4H, 1H up, 15M pullback, 5M trigger) | TRIGGER_READY |
| CONTEXT opposes the SETUP majority | COUNTER_TREND |
| no majority, or at least half FLAT | MIXED |
| any timeframe below `intel.mtf.min_bars` or with a gap | INCOMPLETE (no alignment claimed) |

`MtfView` = {symbol, as_of, per-timeframe `TfState`, layer signs, `alignment_score`, `conflict_type`, `bias`, `complete`}; served by `get_multi_timeframe_view`.

## 6. Regime Engine (M§14, GL 2.7)

Deterministic classifiers produce `RegimeState` per symbol, plus a market state from `intel.regime.market_symbol` (BTCUSDT) and breadth. Trend and liquidity axes are evaluated at each close of `intel.regime.timeframes` (15m, 1h, 4h, 1d); PANIC, squeeze and event axes at each 1m close. Thresholds are keys under `intel.regime.*`; percentiles are against the symbol's own history, so no cross-symbol absolute number is assumed. Liquidation side semantics are RV (MI-P04).

| Axis and codes | Rule (inputs) |
|---|---|
| trend: STRONG_UPTREND, UPTREND, RANGE, BREAKOUT, DOWNTREND, STRONG_DOWNTREND | trend score T in [-1, 1] = weighted timeframes of (efficiency ratio, EMA stack, slope/ATR, pivot structure). \|T\| >= `t_strong`: STRONG; >= `t_trend`: plain; RANGE when efficiency ratio <= `er_range` and price inside the `range_lookback` Donchian band; BREAKOUT overrides when a close exits the band by >= `k_atr` x ATR with volume ratio >= `v_ratio` for `confirm_bars` |
| volatility: LOW_VOLATILITY, HIGH_VOLATILITY, CHAOTIC, PANIC | LOW: ATR% and Bollinger-bandwidth percentiles <= `p_low`. HIGH: ATR% percentile >= `p_high`. CHAOTIC: HIGH with efficiency ratio <= `er_range` and direction-flip rate >= `flip_min`. PANIC (downside only): fall >= `k_panic` x ATR within `panic_window_min`, volume ratio >= `v_panic`, long-side liquidation SAMPLE burst, and breadth (share of M symbols falling) >= `breadth_panic`; a lone-symbol collapse is HIGH_VOLATILITY or NEWS, not PANIC |
| positioning: SHORT_SQUEEZE, LONG_SQUEEZE | SHORT_SQUEEZE: price up >= `k_sq` x ATR in window AND at least two of {OI falling >= `oi_drop`, funding z-score rising or turning positive, short-side liquidation burst}; LONG_SQUEEZE mirrors |
| liquidity: LIQUIDITY_EXPANSION, LIQUIDITY_CONTRACTION | spread and depth percentiles vs own history: EXPANSION = depth >= `p_hi` and spread <= `p_lo`; CONTRACTION = depth <= `p_lo` or spread >= `p_hi`. Needs the book (A, Held); for others the axis stays unset, not guessed |
| event: NEWS, POST_NEWS | NEWS: verified `NEWS_EVENT` (10) within `intel.news.window_s`, or inside a scheduled-macro window. POST_NEWS: afterwards until volatility percentile < `p_high` or `post_s` |
| calendar: WEEKEND, SESSION_ASIA, SESSION_EUROPE, SESSION_US | UTC rules: Sat-Sun; hour sets `intel.calendar.asia`, `.europe`, `.us` (overlaps allowed). Tags for stratification only, never a trading window (UD-03) |
| UNKNOWN | warm-up, a critical input stale, or classifier conflict |

`primary` follows the GL 2.7 priority. `confidence` = (share of regime timeframes agreeing) x (smallest normalised margin to a threshold): ordinal, uncalibrated, not a probability until LEARNING_RESEARCH measures reliability. Hysteresis: separate enter and exit thresholds (`intel.regime.hysteresis`) and `confirm_bars`; `REGIME_CHANGED` fires when `primary` or the trend or volatility axis changes after confirmation, with cooldown `trigger.regime.cooldown_s`. `classifier_version` = hash of the parameter set; stored states are never relabelled. The AI is the interpreter: MARKET_ANALYST receives `RegimeState` with its inputs and may disagree; the disagreement is recorded in the Decision and never overwrites the state. Regime at entry and exit is stored via snapshots (12).

## 7. Features and Evidence facts

### 7.1 Fact record (Evidence facts)

`Fact` = {`fact_id`, `kind`, `symbol`, `timeframe`, `value`, `unit`, `as_of_utc_ns`, `data_age_ms`, `source_id`, `method_id` (feature id plus version), `quality`, `feature_history`}; `quality` in {OK, STALE, SAMPLE, PROXY, APPROXIMATE, UNAVAILABLE}. A number in an AI output that matches no Fact is ungrounded (INV-18).

### 7.2 Catalogue

| Id | Feature | Definition | Source | History |
|---|---|---|---|---|
| MI-F01 | trend and volatility set | EMA fast/slow, slope/ATR, efficiency ratio, ROC, ATR, ATR% percentile, bandwidth, Donchian, confirmed swing pivots | klines | FULL |
| MI-F02 | volume | ratio to rolling median, turnover, taker-buy share per bar (RV), volume profile POC and value area from aggTrades when stored, else 1m bars spread over their range (APPROXIMATE) | klines, tape | FULL |
| MI-F03 | funding | rate normalised to 8 h by the `fundingInfo` interval (absence = default, RV BX-FND-02), z-score vs `intel.feat.funding_lookback_d` = 30, change vs last 3 settlements, minutes to next funding, cap proximity | `!markPrice@arr`, REST | FULL |
| MI-F04 | open interest | level, change over 5m/15m/1h/4h, z-score, OI/volume, price-OI quadrant (PX_UP_OI_UP, PX_UP_OI_DN, PX_DN_OI_UP, PX_DN_OI_DN; descriptive) | poll | PARTIAL |
| MI-F05 | crowd | global and top-trader account/position ratios, taker long/short, z-scores; contrarian reading is the AI's judgement | poll | PARTIAL |
| MI-F06 | premium | (mark - index) / index, a perpetual basis proxy; `/futures/data/basis` exists, limits RV | stream | FULL |
| MI-F07 | liquidations | long-side and short-side notional per window and burst ratio against the trailing baseline of the same sample; ADL risk class. Always quality SAMPLE | stream | FORWARD_ONLY |
| MI-F08 | order flow | taker delta, CVD, taker ratio, trade rate, large-trade share (size >= `intel.flow.large_x` x rolling median trade) | aggTrade (A, Held) | FULL via dumps |
| MI-F09 | book | spread_bps, microprice, depth within +/-{5, 10, 25} bps, imbalance, wall (level >= `intel.book.wall_x` x median level in band, persisting `intel.book.wall_persist_s`), slippage for a notional by walking the book (feeds `estimate_execution`). Displayed liquidity only; spoofing is possible | local book | PARTIAL |
| MI-F10 | correlation | rolling Pearson of log returns (1h, 5m) over `intel.corr.windows`, beta to BTC, clusters at distance 1-rho cut `intel.corr.cluster_cut`; feeds `get_correlation_matrix` and `Portfolio` | klines | FULL |
| MI-F11 | dominance and breadth | MI-X01 or LOCAL_PROXY; breadth = share of M symbols with trend UP or DOWN; advance-decline | MI-X01, tickers | PARTIAL |
| MI-F12 | sector rotation | equal-weight sector return minus BTC return over windows, rank change, sector breadth; UNMAPPED excluded | klines, tags | FULL (tags RV) |
| MI-F13 | context | stablecoin supply and peg deviation, fear-and-greed, on-chain metrics confirmed in the community tier, scheduled-macro windows; daily, quality PROXY; anything unconfirmed (exchange flows, cross-asset prices) is UNAVAILABLE | MI-X02..X05 | FORWARD_ONLY |
| MI-F14 | admission record | per M symbol, refreshed every `intel.admit.depth_sample_s`: `history_state` (COMPLETE: closed bars without an unresolved gap over the last `intel.history.min_days` on every frame of `intel.critical.timeframes`; WARMUP: a shorter span, as for a new listing; INCOMPLETE: span reached but a gap is unresolved, MI-Q05), `rank_24h`, `in_top_k`, the last `intel.admit.depth_samples` samples of spread_bps and depth cover (the MI-F09 and MI-Q04 function, same band, at `intel.opp.ref_notional_usdt`), `spread_bps_max`, `depth_cover_min`, active symbol-scoped NTCs, `admissible`, `reasons[]` (MI-U4). A Fact of kind ADMISSION; quality OK, or STALE when the newest sample is older than `intel.admit.max_age_s`. Governance input only: it never enters a score or a backtest | `exchangeInfo`, `!ticker@arr`, series store; local book or REST depth snapshot | FORWARD_ONLY |

## 8. Event detectors and wake policy (M§15, M§61, A§25, A§26)

| Id | Event | Deterministic condition (keys under `intel.*` / `trigger.*`) |
|---|---|---|
| MI-DET01 | `CANDLE_CLOSED` | closed bar on a frame in `trigger.candle_close_timeframes` (15m, 1h, 4h) |
| MI-DET02 | `BREAKOUT_DETECTED` | close beyond the `intel.breakout.lookback_bars` Donchian extreme by >= `k_atr` x ATR with volume ratio >= `v_ratio`; close-based, never wick-based; re-entry within `confirm_bars` marks it failed |
| MI-DET03 | `VOLATILITY_SPIKE` | absolute return over w in {5, 15, 60} min >= `intel.vol.k_atr` x 1h ATR, or ATR% percentile jump >= `jump` (A§36's "+2.1% in 10 minutes" is such a crossing) |
| MI-DET04 | `FUNDING_CHANGED` | absolute funding z >= `intel.funding.extreme_z`, or change vs previous settlement >= `delta`, or cap proximity; once per settlement interval and direction |
| MI-DET05 | `OPEN_INTEREST_CHANGED` | OI change over a window >= `k` x its rolling standard deviation, labelled with the price-OI quadrant; latency up to the poll interval |
| MI-DET06 | `LIQUIDATION_BURST` | sample notional in window >= `k` x trailing sample baseline; SAMPLE |
| MI-DET07 | `REGIME_CHANGED` | section 6 |
| MI-DET08 | `NEWS_EVENT` | section 10 (verified item, scheduled-macro window start, or stablecoin peg deviation >= `intel.peg.dev_bps`) |
| MI-DET09 | `BOOK_ANOMALY` (new event) | A and Held only; kinds SPREAD_WIDENING (spread_bps >= `k` x rolling median), DEPTH_COLLAPSE (band depth down >= `f` vs baseline), IMBALANCE_EXTREME persisting `imb_persist_s`, WALL_APPEARED, WALL_REMOVED |
| MI-DET10 | `MARKET_UPDATE` | throttled to `trigger.market_update_ms`; never wakes |

Order and position events come from `Adapter`/`OMS` and wake MANAGE per GL 2.10; `Intel` adds market context and the held profile (MI-W5).

```mermaid
flowchart TD
  D["Detector fires"] --> R["Debounce: cooldown and re-arm"]
  R --> S["OppEngine: veto then score"]
  S -->|"below min_score_wake"| L["DETECTOR snapshot only"]
  S -->|"at or above, within caps"| W["OPPORTUNITY_DETECTED"]
  W --> SC["Scheduler: priority, budget, coalescing"]
  H["Held-symbol event"] --> SC
  T["SCAN_DUE, MANAGE_DUE, WATCH_TRIGGERED"] --> SC
  SC --> A["Cycle and episodes"]
```

| Id | Wake rule |
|---|---|
| MI-W1 | Detectors cost no AI. Wake only by: (a) `OPPORTUNITY_DETECTED` on A with score >= `intel.opp.min_score_wake` = 60; (b) held-symbol events: REGIME_CHANGED, VOLATILITY_SPIKE, BOOK_ANOMALY, NEWS_EVENT, LIQUIDATION_BURST, FUNDING_CHANGED within `intel.funding.pre_window_min` = 60 of settlement, plus order and position events; (c) timers `SCAN_DUE` (`trigger.scan_interval_s` = 3600) and `MANAGE_DUE` (`trigger.manage_interval_s` = 900); (d) `WATCH_TRIGGERED`. Nothing else (D-21). |
| MI-W2 | Cooldown `trigger.<det>.cooldown_s` per (detector, symbol, timeframe); re-arm only after the metric falls below `rearm`. The event carries the trigger bar open time, so re-detecting the same bar is a duplicate. |
| MI-W3 | Caps `trigger.max_wakes_per_symbol_h` and `trigger.max_entry_wakes_h`; overflow is ranked by `significance`, the rest becomes DETECTOR snapshots, not lost. AI_PROVIDERS budgets apply on top. |
| MI-W4 | Hints for the Scheduler: `significance` = min(1, exceedance / threshold); `group_key` = symbol plus direction; `triage=SCREENER_OK` when the score is within `intel.opp.screener_band` of the threshold, so the local SCREENER may see it first. Evidence uses current facts, never the stale values of an old event. |
| MI-W5 | Held profile: `trigger.held.*` thresholds are more sensitive than the entry profile, priority P1. Protection checks never wait for an AI (`Guard`). |
| MI-W6 | Quiet market: only timers wake; NO_TRADE is normal (M§15, A§7). `create_watch` evaluators: LEVEL_CROSS, INDICATOR_CONDITION, TIME, FUNDING_CHANGE, OI_CHANGE, ATR_ADVERSE (held), VOLUME_DRYUP, bounded by `ai.watch.max_active`. |
| MI-W7 | Every firing is stored with its feature vector under a `detector_version`, woken or not. LEARNING_RESEARCH scores precision and recall with deterministic outcome labels; only the human changes thresholds. |
| MI-W8 | Optional session filter (UD-03: there is no mandatory trading session window, so this filter is OFF by default). Two keys, class H, AI reach NEVER (GL 2.14, `trigger.*`): `trigger.session_filter.enabled` (boolean, default false) and `trigger.session_filter.windows_utc` (list of `HH:MM-HH:MM` windows, 24-hour clock, UTC only: GL 0.5; default empty; a window that starts and ends at the same minute and a repeated window are refused; a window may cross midnight). The filter ON with no window is a contradiction and the configuration is refused at start (fail closed, not silently "always on"). When ON, an ENTRY wake outside every window (`OPPORTUNITY_DETECTED` or `SCAN_DUE` that would open an ENTRY cycle) is not delivered and is stored as a DETECTOR snapshot like an overflowed wake (MI-W3). MANAGE cycles, `Guard`, reconciliation, protection checks and every event of an open position are never filtered (D-15, BK-03). Status: the existence of an optional filter is DECIDED (UD-03); the key names, the window format and these semantics are PROPOSED (first fixed by the Step 1b configuration schema, 2026-10-09, and entered here by review finding F4; the user may overrule). The wake side is built with the Trigger code in Phase 10; Step 1b implements only the two keys and the contradiction check. |

## 9. Opportunity engine (M§15, A§39)

Evaluated for A at each close of `trigger.scan_timeframes` (5m, 15m, 1h) and on detector events; for M outside A, flagged only. Setups are deterministic definitions, seeds for the M§33 patterns (LEARNING_RESEARCH validates them statistically): `brk_vol` (DET02), `failed_brk`, `sweep_rev` (wick beyond the prior confirmed pivot by >= `k` x ATR, close back inside, volume spike), `fund_rev` (DET04 plus reversal bar), `oi_conf` / `oi_rej` (DET05 with price confirmation or rejection), `vol_div` (price extreme without volume or CVD confirmation), `mom_exh` (ROC decay and efficiency drop at a range extreme), `compress_exp` (bandwidth percentile <= `p_low`, then expansion bar), `reclaim_rej` (close back across a level, retest holds), `trend_cont` (TRIGGER_READY in a trend regime), `mss` (close through the last pivot against the trend).

Vetoes first, no score: symbol not TRADABLE, any active NTC, regime UNKNOWN, `coverage` < `intel.opp.min_coverage`, spread or depth gate failed for the reference notional `intel.opp.ref_notional_usdt`. Then `score` = 100 x sum(w_i c_i) / sum(w_i) over available components c_i in [0, 1]: setup_strength, mtf_alignment, regime_fit (regimes the active Strategy Version's playbook supports; neutral if none), execution_quality, volume_liquidity, volatility_suitability (stop distance feasible against ATR noise), derivs_context, rr_estimate (next key level vs invalidation level), invalidation_clarity, portfolio_fit (from `Portfolio`; neutral if absent), history (`get_setup_statistics`; `INSUFFICIENT_DATA` removes the component and sets `HISTORY_UNKNOWN`, never a positive). Weights `intel.opp.weight.<component>`. Output: {`opportunity_id` (GL 2.13), symbol, `setup_id`, `side_hint`, timeframe, `score`, contributions, vetoes, `coverage`, `in_active_set`, `admission` (summary of MI-F14, present when `in_active_set=false`), regime and MTF refs, `snapshot_ref`, `expectancy_R_lcb` (null unless LR has a sufficient sample), `ttl_s`}. If nothing passes: no event, one `scan_result` record with the top scores (threshold calibration, M§31). The score ranks candidates; it is not a probability, expected value or promise (M§83).

## 10. News and external information (M§74)

`NewsItem` = {`news_id` (hash of source, url, publish time), `source_id`, `source_class` in {EXCHANGE_OFFICIAL, REGULATOR_OFFICIAL, DATA_PROVIDER, AGGREGATOR, SOCIAL, UNKNOWN}, `published_ts_utc_ns`, `ingested_ts_utc_ns`, `title`, capped `body_excerpt`, `url`, `symbols[]` (structured fields or deterministic ticker match, never AI), `reliability` A-D, `verification` in {OFFICIAL, CORROBORATED, SINGLE_SOURCE, UNVERIFIED_RUMOR}, `untrusted=true`, `dedupe_group`}. CORROBORATED = at least `intel.news.corroboration_n` = 2 independent publishers; syndicated copies collapse by `dedupe_group`.

| Id | Rule |
|---|---|
| MI-N1 | Code uses only structured fields (class, time, symbols, catalog). Text is never parsed into a trade, a limit or a restriction (M§11). |
| MI-N2 | `NEWS_EVENT` only for OFFICIAL or CORROBORATED items with symbol or market relevance, or a scheduled-macro window start. Everything else is stored, retrievable through `get_news` with its label, and cannot wake a cycle. |
| MI-N3 | An ENTER_* Trade Intent whose news evidence is all SINGLE_SOURCE or UNVERIFIED_RUMOR is refused with new code `TOOL.UNVERIFIED_ONLY_BASIS` (TOOLS to adopt). Technical or derivatives evidence may stand alone. |
| MI-N4 | Text reaches an AI only inside delimiters marked untrusted; suspected injected instructions are logged with the field (D-29). |
| MI-N5 | A "Delisting" announcement raises `NEWS_EVENT` and a MANAGE wake on a held symbol; restrictions stay enforced by `Adapter` from `exchangeInfo` status (BX-FLT-04). |
| MI-N6 | Freshness is measured from ingest time. Source-class reliability is configuration (`intel.news.reliability.<class>`), later informed by LR outcome studies. An AI reading of news is an interpretation in the Decision, never a stored fact. |

## 11. Data quality and staleness (M§55, A§41)

| Id | Check | Condition (key) | Effect |
|---|---|---|---|
| MI-Q01 | feed age | age > `data.max_age_ms.<feed>`: book_top 2000, mark 7000 (3 s push), bar close 5000 after bar end, OI and ratios 3 x poll | `NTC.STALE_MARKET_DATA` (S), `DATA_STALE` |
| MI-Q02 | price sanity | non-positive or non-finite; mark vs last vs book mid deviation > `data.max_dev_bps` = 50; jump > `data.jump_atr` x ATR without volume corroboration | `NTC.INVALID_PRICE` (S) |
| MI-Q03 | book integrity | `pu` break, crossed book, empty side, `book.max_resyncs_per_hour` exceeded | `NTC.MISSING_ORDER_BOOK` (S); reduce-only unaffected |
| MI-Q04 | spread, depth | spread_bps > `data.max_spread_bps`; depth cover (band depth / reference notional) < `data.min_depth_cover` | `NTC.HIGH_SPREAD`, `NTC.INSUFFICIENT_LIQUIDITY` (S); `ExecEngine` re-checks with the real size |
| MI-Q05 | candle integrity | gap or REST mismatch (5.1) | series INCOMPLETE, `NTC.STALE_MARKET_DATA` (S) for decision frames |
| MI-Q06 | stream lag | p95 of corrected receive time minus event time `E` > `data.max_lag_ms` | `NTC.ABNORMAL_LATENCY` (G), raised by `Adapter` from this measurement |
| MI-Q07 | plausibility | OI negative or jump > `data.oi_jump_frac` in one poll; funding beyond cap or floor; ratio out of range | feature quality STALE and excluded (CONTEXT) |
| MI-Q08 | breadth | stale share of M >= `data.global_stale_frac` = 0.5 | raised for every symbol; `Sys` shows a feed fault |
| MI-Q09 | external adapters | no update within 2 x expected cadence | adapter STALE, facts UNAVAILABLE (CONTEXT) |

CRITICAL inputs (`intel.critical_inputs`): mark and last price, closed bars of `intel.critical.timeframes` (15m, 1h, 4h), book top, and book depth for entries on A. CONTEXT: funding, OI, ratios, liquidation sample, all external data; loss lowers `coverage`, which lowers or vetoes the Opportunity score, and the AI is told what is missing. An NTC clears after `data.clear_hold_s` = 30 of good data, so feeds cannot flap. After sleep or reconnect all feeds are STALE until 5.1 steps 3-4 pass and the book is rebuilt (V S8); then the gate reopens. Clock offset belongs to `Power` (`NTC.CLOCK_SKEW`).

Amendment 2026-10-10 (Phase 3, task T9: the data quality model of `trader_domain.market_quality`, Phase 3 design decisions D9 to D18): the class H keys of this section are registered as `data.max_age_ms.book_top` 2000 (now the silence FLOOR of a real-time book top, not an age limit), `data.max_age_ms.book_top_throttled` 12000, `data.max_age_ms.mark` 4000 (was 7000, which stays required for a 3 s push), `data.max_age_ms.mark_rest` 6000, `data.max_age_ms.bar_close` 8000 (was 5000), `data.max_msg_age_ms` 10000, `data.conn_silence_ms` 3000, `data.first_msg_deadline_ms` 10000, `data.reconnect_storm_n` 5, `data.reconnect_storm_window_s` 600, `data.lag_window_s` 30, `data.lag_warn_ms` 1500, `data.max_lag_ms` 3000 (MI-Q06 named it without a number), `data.enter_hold_ms.lag` 5000, `data.lag_baseline_s` 600, `data.lag_excess_warn_ms` 800, `data.lag_excess_fail_ms` 2500, `data.rest_rtt_warn_ms` 1000, `data.rest_rtt_fail_ms` 4000, `data.loop_lag_warn_ms` 500, `data.loop_lag_fail_ms` 2000, `data.silence_k` 12, `data.silence_cap_s` 180, `data.activity_window_s` 300, `data.verify_interval_s` 60, `data.verify_max_age_s` 180, `data.verify_grace_ms` 2000, `data.verify_grace_throttled_ms` 8000, `data.warn_dev_bps` 50, `data.max_dev_bps` 100 (was 50, now the FAIL limit beside the new WARN limit), `data.enter_hold_ms.dev` 3000, `data.clear_hold_s` 30, `data.global_warn_frac` 0.2, `data.global_stale_frac` 0.5, `data.candle_vol_tol_frac` 0.001, `data.backfill_deadline_s` 30; the checks above keep their meaning, with MI-Q01 book_top read as an adaptive silence timeout that a REST proof turns into QUIET (`data.silence_k`, `data.silence_cap_s`, `data.verify_*`), MI-Q02 split into WARN and FAIL, and MI-Q06 judged on the p95 lag plus the clock uncertainty and on the excess of the 30 s median over its 600 s minimum.

Amendment 2026-10-10 (Phase 3, task T10: the hub of `trader.marketdata`, decision D15): the refresh of `exchangeInfo` that section 4 calls `exchange_info.refresh_s` (900 in BX-CFG-17) is the class H key `data.exchange_info.refresh_s`, default 300 (weight 1 per host); a listing older than three times that value makes the admission of every symbol of its host UNKNOWN, and while a quarterly delivery date is within 10 minutes the hub reads the listing every 60 s.

Amendment 2026-10-10 (Phase 3, task T11: the connection supervisor of `trader.marketdata`, decisions D5 to D9): the class H keys `stream.coinm_host` `dstream` (the host of the per-symbol COIN-M streams, D7), `stream.markprice_speed_s` 1 (3 needs `data.max_age_ms.mark` of 7000 and `data.conn_silence_ms` of 3500, D9), `stream.depth_speed_ms` 100, `stream.compression` true (D5), `stream.rotate_after_h` 23 (at most 24), `stream.reconnect.backoff_initial_ms` 1000, `stream.reconnect.backoff_max_ms` 60000, `stream.reconnect.max_per_h` 30 and `stream.silence_abort_s` 15 (a connection whose canary stream is silent that long is aborted and reconnected, D6; it must exceed `data.conn_silence_ms`).

Amendment 2026-10-10 (Phase 3, task T12: the local order books of `trader.marketdata`, decision D2 and the top cross-check): the class H keys `book.snapshot_limit` 1000 (the depth of the REST snapshot that starts a book; at least twice `book.min_levels`), `book.max_symbols` 25 (at most 100), `book.max_resyncs_per_hour` 6 (MI-Q03: the seventh rebuild in an hour leaves that book out), `book.resync_cooloff_s` 600 (the shortest time a book stays out), `book.align_deadline_s` 30 (the time a book has to join its snapshot to the stream), `book.verify_max_age_s` 180 (MD-35; keep it longer than `data.verify_interval_s`), `book.min_levels` 10 (a side with fewer levels is THIN) and `book.watch_symbols` (empty: the reference set found by role); a book is joined by the Futures rule `U <= lastUpdateId <= u` or `pu == lastUpdateId` and is checked against the `bookTicker` stream at the update id of each event (two mismatches in a row are a DESYNC).

Amendment 2026-10-11 (Phase 3, task T13: `MarketHub` and `MarketSession` of `trader.marketdata`, no new keys): the hub is a long-lived component with an idempotent `start` and `stop` that the application supervisor owns (GO LIVE and STOP LIVE never start or stop it); once a second the verdict publisher runs the data quality model over every TRADING symbol and the six global inputs and stores the result for the view; the REST proof of MI-Q01 is the all-symbol `bookTicker` of both hosts every `data.verify_interval_s` (a row is compared with the stream only after `data.verify_grace_ms`, or `data.verify_grace_throttled_ms` for a throttled symbol, plus one publisher period; a failed read leaves the old proofs to age out after `data.verify_max_age_s`; a 429 or 418 holds back both hosts); while the mark price heartbeat is dead longer than `data.max_age_ms.mark` the hub polls `premiumIndex` every 10 s; the clock offset is measured on `/fapi/v1/time` (a full round every `resync_interval_s` of the estimator, one probe every `data.verify_interval_s`); the trading schedule is read every 30 minutes.

Amendment 2026-10-11 (Phase 3, task T14: `CandleStore`, `HistoryBootstrap` and `CandleKeeper` of `trader.marketdata`): the class H keys `intel.history.min_days` 30 (at most 90), `intel.history.weight_per_min` 600 (at most 2400; the pace of the bootstrap, a quarter of the shared pool) and `intel.history.concurrency` 4 (at most 16) are registered; the bootstrap pages every frame backwards in pages of 499 bars (2 weight each, decision D1 of the Phase 3 design, not the 1500 bars of section 5.1) and reaches `intel.history.min_days` on the frames of `intel.critical.timeframes` with `ceil(bars / 499)` pages (6 pages of 15m for 30 days); a closed 1m bar from the stream is appended only when contiguous, a hole is one REST back-fill within `data.backfill_deadline_s`, a closing message that is late is read from REST once, each 1h, 4h and 1d bar is compared with REST once (a difference beyond `data.candle_vol_tol_frac` replaces it and is counted), and every watched series is read again after a reconnect or an invalidation (M§66).

Amendment 2026-10-11 (Phase 3, review of task T9, no new keys): the data quality model settles three points. (1) A latency, REST round trip or loop delay input that is UNKNOWN only because nothing was measured (an unusable clock, too few lag samples, no REST sample, no loop delay, an input not supplied) raises `NTC.STALE_MARKET_DATA` (freshness cannot be proven), never `NTC.ABNORMAL_LATENCY`, which is raised only for a lag that was measured to be too high (this settles decision D13 against D16 of the Phase 3 design); the gate stays closed either way. (2) A closed bar of a decision frame that has been due for more than `data.backfill_deadline_s` is a missing bar (STALE, `BAR_MISSING`) whether or not the one REST look-up ever completed; before that it is LAGGING. (3) A statistical FAIL that waits for its hold (`data.enter_hold_ms.dev`, `data.enter_hold_ms.lag`) never delays a structural FAIL found in the same verdict (a crossed top, an empty side, an unknown input): that verdict is shown at once.

Amendment 2026-10-11 (Phase 3 close-out, task T19, no new keys): two rules between keys protect the REST proof of MI-Q01, `data.verify_interval_s` + `data.verify_grace_throttled_ms` + `data.rest_rtt_fail_ms` + 1 s must stay below `data.verify_max_age_s`, and `book.verify_max_age_s` must be longer than `data.verify_interval_s` + `data.rest_rtt_fail_ms` + 1 s (both hold at the defaults). A REST proof whose top does not match is a mismatch whatever the update ids; a symbol that keeps no local book is not judged on depth (`book_judged` False in its verdict), so an open gate is necessary for an entry and not sufficient. MI-F09: `depth_within` of Phase 3 measures the band from the touch of the side, not from the mid price, and a band beyond the known range of the book is reported incomplete; Phase 4 decides the reference point and amends MI-F09.

Amendment 2026-10-11 (Phase 3, task T15: `trader.sys.marketcheck`, no new keys): the market check turns what the hub shows into the PASS, WARN, FAIL, UNKNOWN report of Phase 2, with the checks `MD.hub.ready`, `MD.watch`, `MD.clock`, `MD.listing.parse`, `MD.listing.families`, `MD.listing.cross` (and `.coinm`), one `MD.route.<host>.<route>.<kind>` first-frame probe per stream cell (an acknowledgement is never a frame; a dense cell silent on a LIVE link is FAIL, a sparse one UNKNOWN), `MD.stream.control`, `MD.feed.<host>-<route>`, `MI-Q01.mark`, `MI-Q01.book-top` (QUIET is a WARN with a reason, never a FAIL), `MI-Q02.price`, `MI-Q03.book.<n>`, `MI-Q03.pu-chain`, `MI-Q03.top-crosscheck`, `MI-Q05.candles`, `MI-Q06.latency`, `MI-Q06.rest-rtt`, `MD.loop-lag`, `MD.reconnects`, `MD.resume`, `MD.rest.reconcile`, `MD.hub.counters` (ghost rows are a WARN) and `MD.breadth`; the check itself reads only `GET /fapi/v1/time` and the all-symbol `bookTicker` of both hosts (weight 11), and a Saturday or Sunday exchange day adds the note that rates and TradFi sessions are weekend values.

Amendment 2026-10-15 (Phase 3 hardening fixes, no new keys): `data.verify_grace_throttled_ms` is 30000 (was 8000; the captures show the throttled `!bookTicker` catching up with a change after up to 14.4 s, ETHUSDT_270326, and 9.05 s for TSLAUSDT), and a top seeded from REST takes the class of the stream that will feed it; a REST proof that is not ahead of the local state covers a silence at once (the grace only waits for a stream that may lag a row that IS ahead); a real-time book top silent beyond the MI-Q01 timeout asks for an early all-symbol `bookTicker` read of its host (at most one per host every 10 s, so at most 60 weight a minute for both hosts) and stays FRESH while it comes, at most 20 s, never after a failed read; a refused diff depth frame or a real-time `bookTicker` row the book does not reach within `data.verify_grace_ms` withdraws the local book (MI-Q03); `intel.history.weight_per_min` may be at most the share `rate.ip_weight_fraction` of 2400 less `book.max_symbols` snapshots of `book.snapshot_limit` levels and 90 (610 at the defaults), and the history bootstrap waits while the pool lacks that reserve plus one snapshot per book not yet usable.

## 12. Market snapshots for learning (M§59, M§75, M§31, M§32)

`MarketSnapshot` (`snp_` + ULID) = {`snapshot_id`, `kind`, `ts_utc_ns`, `trigger_ref`, per symbol: Facts at `feature_set_version` (in a GOVERN cycle including MI-F14 for every M symbol outside A, so a universe change can be audited against what the gate saw), `RegimeState`, `MtfView`, top of book and depth bands, derivatives block, news refs, quality flags, `coverage`, `evidence_pack_hash`, `classifier_version`, `detector_version`}.

| Kind | Written | Use |
|---|---|---|
| DECISION | at the start of every cycle, NO_TRADE included | counterfactuals and missed opportunities labelled later by deterministic code (R-02); regime at entry |
| POSITION | trade open, trade close, REGIME_CHANGED on a held symbol | regime at entry and exit (M§14), autopsies |
| DETECTOR | every firing that did not wake (MI-W3, MI-W7) | detector precision and recall |
| PERIODIC | every `intel.snapshot.periodic_s` = 900 for M | base rates, regime and pattern studies |

Storage. DECISION and POSITION snapshots are compact hashed JSON in `core.db` (not rebuildable). Bulk series live in `market.db` in two classes: REBUILDABLE (candles, funding, OI from REST or dumps) and RECORDED, which holds only what core alone sees (the hot depth20 tape of hot and held symbols, book samples every `intel.snapshot.book_s` = 60 and the admission samples of MI-F14) and is backed up because it cannot be rebuilt; this refines GL 1.10 (Q-MI-4). `market.db` holds no series the standalone recorders already write: they record the live trades of every listed USDT- and USDC-margined perpetual contract on Binance USD-M, Bybit, OKX and Kraken (no coin-margined, dated or spot contracts; ALL-TRADES-SCOPE-PERPETUALS-20261126, COIN-M-REMOVED-20261127) and the liquidations of the four venues (LIQUIDATIONS-FOUR-VENUES-20261125), and nothing is written or polled twice (HOT-TAPE-KEPT-20261126, ALL-TRADES-ALL-VENUES-20261126). Retention follows the storage governor and the NVMe free-space floor, with no fixed retention days per class; DECISION and POSITION are never pruned for size. Point-in-time rule: only data stamped <= `ts_utc_ns`, closed bars, `computed_at` stored, code shared with `LabWorker`.

## 13. Probes (run by the built program; the assistant calls nothing)

| Id | Question | Decides |
|---|---|---|
| MI-P01 | kline payload: closed flag, taker-buy fields; bucket alignment of 3m, 4h, 1d against local aggregation | 5.1 |
| MI-P02 | `r` on `!markPrice@arr` and `lastFundingRate`: last settled or live estimate; update speeds | MI-F03, DET04 |
| MI-P03 | aggTrade keys (buyer-is-maker, `nq`) | MI-F08 |
| MI-P04 | `forceOrder` side key and sample cadence | MI-F07, regime rules |
| MI-P05 | `metrics` and `bookDepth` dump columns, granularity, per-symbol start dates | 3.2 |
| MI-P06 | lookback and limits of top-trader, taker and basis endpoints | MI-F05, MI-F06 |
| MI-P07 | `underlyingSubType` vocabulary | sector map |
| MI-P08 | CoinGecko `/global` keyless or Demo access and terms; DefiLlama price semantics | MI-X01, MI-X02 |
| MI-P09 | Binance announcement channel: URL, auth, terms, catalog ids | MI-X06 |
| MI-P10 | Coin Metrics community metric set and licence for this use; FRED key terms | MI-X04, MI-X05 |
| MI-P11 | `fundingInfo` absence meaning (BX-FND-02); REST kline depth per symbol | MI-F03, 3.2 |
| MI-P12 | message-rate load test of aggTrade and depth for N_A + Held on the deployed Linux router runtime. USER DEPARTURE 2026-10-09 (RD-Q-37): N_A is now every admissible symbol, so the test must run at that count, not at 5 | 3.3 |
| MI-P13 | weight actually charged by REST depth snapshots at `book.snapshot_limit` (read from `X-MBX-USED-WEIGHT`, V BX-RL-02) at the admission cadence with N_M up to 30 (USER DEPARTURE 2026-10-09, RD-Q-37: up to every eligible symbol), and whether the total stays inside `rate.ip_weight_fraction` | 3.3, MI-F14 |

## 14. Residual risks (stated plainly)

1. Every threshold is an uncalibrated default; mis-tuned detectors show the AI a biased subset of the market. Timers, DETECTOR snapshots and LR calibration reduce this, not remove it.
2. USER DEPARTURE 2026-10-09 (RD-Q-37): the default content of A is every symbol that passes the fixed gates, so the risk surface is every admissible perpetual and not a short list the AI chose. Thin-but-passing, recently listed (only the 30-day warm-up) and manipulable symbols all trade; the gates (status, warm-up, spread and depth at the reference notional) are the only filter, spoofed depth passes them, and hundreds of symbols multiply the feed load (3.3) and the number of places a data fault can hide. The funded capital, isolated margin and the AI-owned limit set bound the loss, not the universe. The text below applies to the changes the AI still makes. Under UD-17 the AI chooses A. Additions are LOOSEN (rate-limited and flagged, SC-D04) and must be in M and pass the admission gate (MI-D15), so a thin or newly listed symbol cannot enter. Not bounded here: how many symbols one change adds (no magnitude cap, Q-SC-02, Q-MI-8); whether an admitted symbol suits the strategy; manipulated depth (a persistent spoof passes a depth gate, and top-K volume is not a manipulation filter; samples across the window reduce this, not remove it). An admitted symbol that later degrades is not removed automatically, and the gate is not re-run at activation of the PENDING version (MI-U7, A-MI-09): its entries are blocked by MI-Q04 and the Opportunity vetoes. Appetite is the AI's own limit set (RISK_PORTFOLIO).
3. Liquidation, OI and ratio data are sampled or delayed, so squeeze and panic labels can misfire.

## Spec coverage

| M§ | A§ | Section |
|---|---|---|
| 12 (universe, USER DEPARTURE 2026-10-09, RD-Q-37) | 38, 39 | 3, 4, 4.1, 7 (MI-F14) |
| 10, 25 (UD-17 departure; owners SECURITY, RISK_PORTFOLIO) | 19 | 4.1 (MI-D14, MI-D15, MI-U1..U9), 14, A-MI-09 |
| 13 | | 5 |
| 14 | | 6, 12 |
| 15 (detection) | 25, 26, 39 | 8, 9 |
| 74 | | 3.4, 10 |
| 75 (data side) | | 3.2, 12, MI-D01 |
| 55 (data part; owner AR) | 41 | 11, 4.1 (the gate fails closed on stale data) |
| 61 (events; owner AR) | 26 | 8 |
| 73 (owner AG) | | 7.1, MI-D06 |
| 33, 31, 32 (owners LR) | | 9, 12 |
| 59 (snapshots; owner AR) | | 12 |

## Assumptions and REQUIRES_VERIFICATION

| Id | Item | Closes by |
|---|---|---|
| A-MI-01 | Binance facts are as in research/binance.md; extract-class pages are re-read before Phase 3 | MI-P01..P06, P11 |
| A-MI-02 | Bucket listings (2026-10-09) show that datasets exist; contents are not read | MI-P05 |
| A-MI-03 | External pages were read through a summarising fetch; terms for MI-X01, X04, X06, X07 are not established | MI-P08..P10 |
| A-MI-04 | 1m-resolution detection suffices for the setups the Lab can express; 25 monitored and 5 active symbols fit the original measured development laptop (historical, not a Linux-runtime capacity claim). USER DEPARTURE 2026-10-09 (RD-Q-37): the second half is superseded; the universe is every eligible symbol and its fit on the deployed Linux router runtime is unmeasured (README RD-Q-51) | MI-P12, LR evidence |
| A-MI-05 | Binance `underlyingSubType` is a usable sector source | MI-P07 |
| A-MI-06 | SC-D04 does not say whether `sec.gov.loosen_min_interval_s` counts per governance target or across targets, and the GL event list has no event for an active-set change (only `LIMITS_CHANGED`, `POLICY_CHANGED`). MI-D14 holds under either reading; MI assumes the audit row plus a `Notify` message and asks SECURITY, ARCHITECTURE and DEPLOYMENT_DESKTOP (DP-PG7) to settle both | SECURITY and ARCHITECTURE review |
| A-MI-07 | USER DEPARTURE 2026-10-09 (RD-Q-37): superseded; the candidate pool is every eligible symbol. Earlier text: The top 25 USDT perpetuals by 24h quote volume plus Held, leave-hold and pinned symbols is a sufficient candidate pool for the AI; depth snapshots of 25 symbols every 10 minutes fit the IP weight budget (arithmetic in 3.3) | Q-MI-7, MI-P13 |
| A-MI-08 | A REST depth snapshot is a representative sample of displayed depth (RPI orders excluded, V); a spoof that persists across `intel.admit.depth_samples` samples is not detected | accepted, residual risk 2 |
| A-MI-09 | The admission gate runs at acceptance of the call (and again at every ENTRY decision, MI-U7); an addition stays PENDING for `sec.gov.loosen_effect_delay_s` (1800 s by default) and is not re-checked at activation, because SC-D04 verifies the content hash and a dropped symbol would be a different version. SECURITY may add an activation-time re-check that cancels the addition (audit row) if it prefers. Also open: whether the `admission` summary is the SC-D04 rule 4 "feasibility record" (RV-TL-10, MI-U9) | SECURITY review; accepted meanwhile, residual risk 2 |
| A-MI-10 | REST `klines` paging reaches `intel.history.min_days` of 15m bars with two pages per symbol (arithmetic in 5.1); per-symbol depth of REST history is RV (MI-P11), and a symbol whose history cannot be loaded stays WARMUP and is not admissible | MI-P11 |

## Open questions for the user

STATUS: ANSWERED 2026-10-09 (`spec/readme-answers.md`). Q-MI-1: USER DEPARTURE (RD-Q-36), all listed external sources allowed, including Coin Metrics and a FRED key. Q-MI-2: USER DEPARTURE (RD-Q-37), superseded: the universe is every eligible USD-M perpetual under fixed, code-owned gates. Q-MI-3: USER DEPARTURE (RD-Q-36), YES to a FRED key entered locally (the default was No). Q-MI-4: default adopted (RD-Q-38, two table classes in one file). Q-MI-5: default adopted (the spread and depth gates are not AI-owned; RD-Q-37 states that the AI cannot loosen the gates; review DA-11, 2026-10-09: the gate values are class C constants of `universe.eligible.*` and the class H keys can only tighten them, MI-D15). Q-MI-6: default adopted (spot basis and spot volume with the spot adapter). Q-MI-7: superseded by RD-Q-37 (M is every eligible symbol). Q-MI-8: the default (no cap) stands and is moot while A is computed by code. Open follow-ups: README RD-Q-51 (monitoring depth at this size), RD-Q-52 (AI removals versus automatic inclusion), RD-Q-54 (sources beyond the three groups, Coin Metrics key). The rows are kept as the record of what was asked.

| Id | Question | Recommended default |
|---|---|---|
| Q-MI-1 | Which external context sources may be contacted (CoinGecko, DefiLlama, alternative.me, Coin Metrics, Binance announcements)? | Binance announcements after MI-P09, plus the static FOMC calendar; CoinGecko, DefiLlama and alternative.me ON after you confirm in setup (CoinGecko keyless access is RV, MI-P08); the rest OFF |
| Q-MI-2 | Monitor the top 25 USDT perpetuals while the AI trades only the active set (seed 5)? | Yes |
| Q-MI-3 | Add a FRED API key for the macro calendar? | No in v1; FOMC dates only |
| Q-MI-4 | `market.db` gets RECORDED tables that cannot be rebuilt and are backed up, which differs from GL 1.10 "rebuildable"; or a third file? | Same file, two table classes |
| Q-MI-5 | Should spread and depth gates (MI-Q04) and the admission gate (MI-D15, same thresholds) become AI-owned limits? | No: class H data-quality preconditions (M§55) |
| Q-MI-6 | Spot-perp basis and spot volume now or with the spot adapter? | With the spot adapter |
| Q-MI-7 | May the AI nominate a symbol outside M, so that sampling starts and it becomes addable once history and samples pass? | No in v1: its pool is the top K plus your pins (`intel.universe.pinned`); revisit with evidence from the MONITORED opportunities |
| Q-MI-8 | Cap the number of symbols one `set_active_universe` change may add? | No cap (magnitude is not capped, Q-SC-02, UD-17); the admission gate, the LOOSEN interval and the `ADMIT_BULK` flag stay |


## Amendments 2026-10-09

Source: `spec/readme-answers.md` (the user's answers, 2026-10-09). Each line is answer id -> section changed. Edits only; nothing was executed.

| Answer id | Sections changed |
|---|---|
| RD-Q-37 (universe: every eligible USD-M crypto perpetual under fixed, code-owned gates; USER DEPARTURE) | Header paragraph; 1 (MI-D12, MI-D15); 3.3 (new paragraph with the budget arithmetic at scale); 4 (tier table rows E, M, A; paragraph after the table); 4.1 (MI-U3, MI-U6, MI-U7); 13 (MI-P12, MI-P13); 14 (residual risk 2); Assumptions (A-MI-04, A-MI-07); Open questions (status for Q-MI-2, Q-MI-5, Q-MI-7, Q-MI-8); Spec coverage (M§12 row) |
| RD-Q-36 (external sources: all listed groups, keyed ones with a key entered locally; USER DEPARTURE from the default) | Header paragraph; 1 (MI-D10); 3.4 (heading and the new state-of-each-source paragraph); Open questions (Q-MI-1, Q-MI-3) |
| RD-Q-38 (two table classes; default adopted) | Open questions (Q-MI-4 status); 12 unchanged (it already defines REBUILDABLE and RECORDED) |
| RD-Q-21 (default adopted explicitly: money data to external providers only as fractions and R multiples) | No text change: MI facts reach AI episodes as Facts without absolute equity; recorded here as confirmed |
| RD-Q-29 (no Binance demo account; USER DEPARTURE) | Header paragraph (this document uses no demo account and none of its probes needs one; MI-P01 to MI-P13 read public data or the dumps) |
| ALL OTHER RD-Q (defaults) | Open questions (Q-MI-5, Q-MI-6, Q-MI-8 status) |
| Review F4 (2026-10-09; no user answer): names the Step 1b configuration schema introduced | 8 (new MI-W8: the optional session filter keys `trigger.session_filter.enabled` and `trigger.session_filter.windows_utc`, UD-03; class H, AI reach NEVER; names, format and semantics PROPOSED); GL 2.14 gains the rows `phase.*` and `setup.*` |
| Review DA-11 (2026-10-09; no user answer): the reading of "fixed, code-owned gates" | 1 (MI-D15: gate values are class C constants of `universe.eligible.*`, the class H keys can only tighten them; PROPOSED); 4 (tier A row: interim rule for AI removals until README RD-Q-52 is answered); 4.1 (MI-U7: the gate is re-evaluated at every ENTRY decision); Assumptions (A-MI-09); Open questions (status of Q-MI-5) |

Kept unchanged because the user did not change them: facts, features, regimes, detectors and scores are deterministic code and the AI never computes a market fact (MI-D01); closed bars only (MI-D02); inputs are CRITICAL or CONTEXT and missing critical data blocks entries (MI-D05, INV-10); every datum reaching an AI is a Fact with source, as-of and age (MI-D06); latency is stated and the system is not low-latency (MI-D07); news and exchange strings are untrusted text and unverified rumors never wake a trade cycle (MI-D11, MI-N2, M§74); detector, regime and quality thresholds are class H and the AI cannot loosen data-quality gates (MI-D12); no mandatory trading session window (UD-03).

Not settled by the answers and therefore not decided here: how deep monitoring goes for the full universe (README RD-Q-51); how an AI removal from the active set interacts with automatic inclusion, and the use of `ADMIT_BELOW_TIER_RANK` (README RD-Q-52); whether "everything available" includes sources outside the three named groups and whether the user holds a Coin Metrics key (README RD-Q-54).

## Amendments 2026-11-26

Source: `spec/readme-answers.md` (the user's decisions of 2026-11-26). Each line is decision id -> sections changed. Edits only; nothing was executed.

| Decision id | Sections changed |
|---|---|
| HOT-TAPE-KEPT-20261126 (core keeps the hot depth20 tape and scout kline_1m unless the standalone recorder has it; nothing the standalone recorder writes is written or polled twice; retention by the storage governor and the NVMe free-space floor) and ALL-TRADES-ALL-VENUES-20261126 with ALL-TRADES-SCOPE-PERPETUALS-20261126 and COIN-M-REMOVED-20261127 (the standalone recorder records the live trades of every listed USDT- and USDC-margined perpetual contract on Binance USD-M, Bybit, OKX and Kraken, so core no longer tapes aggTrade) | Header; 3.1 (the Tape row becomes Trades: read live for A and Held, no core trade tape); 12 (RECORDED holds only what core alone sees; no series the recorders write; retention by the storage governor and the NVMe free-space floor instead of fixed days per class) |
