# FV internal change map: every product built on all four venues, OFF until he switches it on

Researcher: internal change map for the FV plan (.cache/fv-design/PLAN.md, being written 2026-10-23).
Read-only run. Nothing tracked was edited; this file is the only file written.

Decision being mapped (user, 2026-10-23; readme-answers section "2026-10-23 — Every product on
Binance, Bybit, OKX and Kraken" and its clarification; RULES-PRECEDENCE "User amendment of the
product scope (2026-10-23)"):
- Binance, Bybit, OKX and Kraken are BUILT completely, with every trading product each offers
  (spot, margin, perpetual and dated futures, linear and inverse, options, any other trading product).
- The bot TRADES FUTURES ONLY by default. Every other product is built and stays OFF.
- Only he turns a product ON or OFF, per exchange, in the portal. It is a HUMAN switch the AI can
  never change (like the existing per-exchange START/STOP switches).
- The bot trades only what he switched on, and only after that product's own checks and gates pass.
- Unchanged: withdrawals HUMAN; no DeFi/MEV; one Risk Engine; his SAFE BOX ceilings over
  everything; nothing trades without the brains; every phase gate; GO LIVE.
- All four venues are allowed for him in Saudi Arabia; no availability research (none was done).

Where the evidence comes from:
- Code: the session worktree C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f
  (branch claude/project-status-remaining-dd262f, head ae16e26d plus the uncommitted R11 batch-3
  edits). Code paths below are relative to that worktree. Line numbers are of the working tree on
  2026-10-23.
- Plans: C:/Users/NSDAA/CRYPTO/.cache/<x>-design/PLAN.md (the original checkout's cache), cited as
  MV:716, KR:817, P4:1306, P5:438, SI:626, P17:340, BR:1516, LX:645, P12:1534, ROADMAP:28.
- Router checkers: C:/Users/NSDAA/CRYPTO/.cache/okx-check/{binance,okx,kraken}_key_check.py.
- Decisions: docs/spec/readme-answers.md rows cited as RA:<line>.
- Tags: REPO = read in the file; DERIVED = my reasoning from the code; VERIFY = a venue fact the
  four venue researchers must confirm from the official docs before it is used.

Owner column. Existing tasks keep their names (MV0-MV29, KR0-KR25, SI0-SI*, P4 R*, P5 E0-E19,
BR-B*, FN*, BT*, LE*). Where no existing task fits, a PROPOSED FV slot is named by function; the
architect gives the final numbers:

| Slot | What it owns |
|---|---|
| FV-PINS | static pins and tripwires for the new products (scope words, deny lists, grant tables `scope_fv.py`, the replacement of MV law 5's "no spot path" test) |
| FV-VOCAB | L0 product vocabulary: product kind, listing segments, families, quantity units, margin models, Kraken VenueId (with KR), classify rules, coin-map rows |
| FV-SWITCH | the per-venue product switch: SAFE BOX record, GuardFacts field, G3 rule, safe-box page control, wire parity, e-mails |
| FV-KEYS | key-permission verdicts per product (core L0 and sbox) and the three router key checkers |
| FV-RISK-SPOT / FV-RISK-MARGIN / FV-RISK-OPT | the Phase 4 risk model of each product (L0 + engine wiring) |
| FV-GUARD | GR-1 per product in the safe box and its L0 mirror (fences, VALID_STOP forms, A_v, G4/G7/G15) |
| FV-READ-<venue> | public and signed read adapters per venue and product |
| FV-MD | market-data hubs and the recorder for spot books, borrow rates, option chains, IV and Greeks |
| FV-TRADE-<venue> | trade faces, request builders and allow-list rows per venue and product |
| FV-RECON | reconciliation per product, bot-owned inventory and liability ledger |
| FV-PAPER | PaperVenue, SimExchange and the lab fill model per product |
| FV-BRAIN | charter, evidence-pack sections, decision schema product dimension |
| FV-ROUTE | routing over (venue, product) |
| FV-LAB | lab history, cost models, validation per product |
| FV-PORTAL | product switches page, Markets list and Trade page per product |

---------------------------------------------------------------------------------------------------

## 1. Cross-cutting findings (read these first)

1. **Every product gate today is the CONTRACT FAMILY, and the family default is "all known
   families".** `risk.limits.allowed_families` defaults to `RISK_FAMILIES = every known member of
   ContractFamily` (src/trader/config/keys.py:1311-1316, 1407-1418), the limit set requires one
   `FamilyLimits` per known member (src/trader_domain/risk_limits.py:97-100, 301), and the per-family
   default tables are keyed by the five members (keys.py:1449-1496). Appending SPOT or OPTION to
   `ContractFamily` would therefore (a) silently ADD it to the default allow-list, and (b) break the
   totality of the family tables. The OFF-by-default rule must not depend on that list: the
   default of `allowed_families` must become an explicit futures tuple, and the new product switch
   (finding 2) must be a separate HUMAN gate ANDed with it. DERIVED.
2. **There is no product switch anywhere.** The only HUMAN switch per venue is
   `VenueSwitch {STARTED, STOPPED}` (src/trader_domain/guard_wire.py:435-437, 277-281; SI:2829-2850,
   SI:2019). It is per venue, not per product. A new record `ProductSwitch {venue, product, ON|OFF,
   actor, ts}` belongs in the SAFE BOX consent store beside `venue_switch` (SI:433), published in
   `GuardFacts` and refused by G3 for RISK_INCREASING requests of an OFF product; risk-reducing
   requests of an OFF product must always pass (positions stay protected and managed, like a
   venue STOP). Defaults: FUTURES ON (as today), every other product OFF. Owner FV-SWITCH (SAFE BOX
   class: needs his tap per the SAFE BOX rule, RA:173).
3. **"No spot, ever" is written as a LAW in four places and as a refusal in the safe box.** MV:716
   (law 5), MV:222 and MV:544, MV:1356 (MV13 Must NOT), KR:196, KR:817 (law 4, api.kraken.com),
   KR:826 (law 7), P5:438-441 (no Spot, Margin or Options code), P5:2131 and SI:774 / SI:2820
   ("every spot path or category" refused by name), SI:393 (SG2 "There is no spot path"),
   SI:1830 (mutation "Bybit category spot"). Each must be replaced, not deleted: "no write path of
   a product OUTSIDE that product's granted module, and no write of an OFF product reaches the
   wire". Owner FV-PINS for the laws; FV-GUARD/SI2 for the safe-box deny list.
4. **A non-futures permission on any key currently stops ALL trading.** SI:2831: "A withdrawal,
   transfer or non-futures write permission SEEN ON any key refuses every risk-increasing write
   on every venue". MV:965 requires the Bybit Spot and Options groups empty; MV:966 and
   okx_key_check.py:70-74 require OKX acctLv "2". Once he switches spot or options on, his key
   NEEDS those permissions, so these rules must become per product: permission present and product
   ON = PASS; present and OFF = WARN (the allow-list still refuses the paths); absent and ON =
   that product NOT_READY only; withdraw (and transfer, unless he decides otherwise, finding 5) =
   FAIL as now. Owner FV-KEYS (core) and FV-GUARD (sbox G2).
5. **Margin and some product wallets need INTERNAL transfers, which every plan forbids.**
   MV:717 law 6, KR:826 law 7, P5:438-440, SI:775 ("every path containing withdraw, transfer,
   convert, ... lending, earn, loan"). Binance spot, cross margin, isolated margin, options and
   futures are separate wallets (VERIFY); Kraken spot and the derivatives flex wallet are separate
   (KR:83-84, KR:190); Bybit UTA and OKX's trading account hold several products in one wallet
   (VERIFY). Either he funds each wallet himself (default proposed: yes, no transfer verb), or he
   decides that transfers between his OWN wallets of one account become a HUMAN-approved verb.
   Borrow and repay are a separate class of write (margin) and must not be confused with transfer
   or withdrawal. Decision for the user (Q-FV). Owner FV-PINS + FV-GUARD.
6. **The scope scanner has a hole for funds-movement names.** The SCOPE-TRADE docstring says it
   catches "a withdrawal or transfer (INV-03, INV-15)" (tests/architecture/rules/scope.py:46-53), but
   `FUNDS_MOVEMENT` holds only withdraw words (scope.py:173): `transfer_to_margin`, `borrow_usdt`,
   `repay_loan` are NOT findings today. With margin built, `borrow`, `repay`, `loan` must become
   trade words granted only to the margin trade face, and `transfer` a never-granted word. Owner
   FV-PINS. REPO.
7. **The risk engine's arithmetic is delta-one and linear in quantity.** The candidate row "is
   linear in the quantity, which cap_headroom relies on" (src/trader_domain/risk_book.py:966-970,
   1378); per-trade risk is `q x (|P - S| + fees + slippage)` (risk_ceilings.py:284-316, SI:577);
   stress is `min(|N| s, |N|/L) + fees` (risk_stats.py:1441-1462); CVaR is linear in signed delta
   (risk_stats.py:1088-1165). Spot fits this; margin needs a liability and interest term; options
   do NOT fit (non-linear payoff, vega, theta, expiry). Section 3.
8. **"No hedge credit anywhere" (risk_book.py:50) is right for futures and wrong for a defined-risk
   option spread**, whose risk is bounded only as a STRUCTURE. Options need a structure-level risk
   object that is valid only while every leg is held (legging rules), never per-leg hedge credit
   in the book. Owner FV-RISK-OPT + MV15/MV23 (two-leg primitive generalised to N legs).
9. **The determinism ban blocks textbook option pricing.** RSK-3 forbids math.exp, math.log*,
   math.pow in the decision path (tests/architecture/test_risk_static.py:24, rule text lines 20-33;
   risk_stats.py header). Black-Scholes needs exp, log and the normal CDF. Options must be risked
   with (a) exact piecewise-linear payoffs at expiry (rational arithmetic) and (b) a Taylor bound
   from the VENUE's mark Greeks (delta, gamma, vega, theta: only + - x /), never an in-engine
   pricer. Owner FV-RISK-OPT. DERIVED.
10. **ISOLATED-only is a hard invariant that options and margin may break.** P4:1306
    (allowed_margin_types [ISOLATED]), P4:1743 ("CROSSED is never chosen"), risk_evaluate.py:1824-1830,
    risk_ceilings.py:204-220 (G4 ISOLATED_REQUIRED), SI:626 (G4), SI:639 (G15), MV:2021 (Q7 never
    cross). Spot has no margin type; spot margin may be cross or isolated; options on unified
    accounts are cross/portfolio-margined (VERIFY). The invariant must become "per product, the
    loss-bounding mode" (futures ISOLATED; spot margin ISOLATED pair by default; long options =
    premium-bounded; short options refused by default), and switching options ON must not put
    futures margin into a shared cross pool without his explicit decision. Q-FV.
11. **The user's own holdings can sit in the same spot wallet.** Today a coin left in a USD-M wallet
    is counted as long exposure (risk_book.py:36-43). With spot ON, the bot must keep a bot-owned
    inventory ledger and never sell or pledge more than it bought (DERIVED; his savings advice,
    RA:147 (5)). Owner FV-RECON + FV-GUARD (sbox caps every spot SELL at the bot-owned quantity).
12. **Kraken spot needs a second host and a second key.** KR:196 "the product never contacts
    api.kraken.com"; egress refuses it (src/trader_safebox/data/egress.toml:34-42). Kraken spot and
    margin live on api.kraken.com with its own key and signing (VERIFY), while `VenueId` is "one
    key, one wallet" (src/trader_domain/venues.py:3-8, MV:254). Either Kraken gets two account
    identities (KRAKEN_DERIV, KRAKEN_SPOT) or a venue may hold more than one key. Q-FV. Owner
    FV-VOCAB + KR3/KR15 + FV-GUARD.

---------------------------------------------------------------------------------------------------

## 2. The change map (path:line, what it assumes today, what must change, owner)

### 2.1 Static pins and tripwires (tests/architecture)

| Where | Assumes today | Must change | Owner |
|---|---|---|---|
| tests/architecture/rules/scope.py:173 `FUNDS_MOVEMENT` | only withdraw words are funds movement | add `transfer`, `transfers`, `borrow`, `repay`, `loan`, `loans` as scanned words; `borrow`/`repay` grantable only to the margin trade face (exact rows), `transfer`/`withdraw` never granted (finding 6) | FV-PINS |
| scope.py:166-200 `TRADE_VERBS`, `TRADE_NOUNS`, `SETTING_PHRASES` | trade nouns are order/position/trade/intent; settings are leverage, margin type/mode, position mode/side, multi-assets | add nouns or phrases for `exercise`, `borrow`, `repay`, `spot margin` mode, `auto borrow`, option `mmp` (market-maker protection, VERIFY) and `collateral` switch (`set_collateral_coin`), so new write names are found and need exact grants | FV-PINS |
| scope.py:206-216 `LATER_PHASE_CLASSES` | reserves the futures components of MV12-MV23 | reserve the new product components (spot trade face, margin ledger, option chain hub, structure coordinator) so they appear only with their owning task | FV-PINS |
| scope.py:159-165 `_PROVIDER_HOST` | names binance, bybit, bytick, okx hosts; no `kraken` | add `kraken` (futures.kraken.com and, if decided, api.kraken.com); test_risk_static.py:100 already lists kraken | FV-PINS + KR0/KR3 |
| scope.py:239-242 `_STREAM_WRITE_PATH` | REST write paths `v\d+/(order|batchorders|...)` | keeps finding Binance spot `/api/v3/order` and options `/eapi/v1/order` (good); add margin paths (`/sapi/v1/margin/order`, borrow-repay, VERIFY) to the named list so each needs its exact grant | FV-PINS |
| scope.py:256-306 `VENUE_READ_GROUPS`, `VENUE_READS` | deny-by-default Bybit/OKX V5; reads granted are futures account reads | add the exact READ rows each product needs (Bybit spot-margin state and borrow history, OKX max-loan, interest-accrued, option summary; VERIFY), each by its owning task; writes stay findings until their exact grants | FV-READ-Bybit, FV-READ-OKX |
| scope.py:581 `RESTRICTED_GRANT_RULES`; tests/architecture/test_tripwires.py:326-342 | MV and SB grant tables pinned (`PINNED_MV_RESTRICTED` empty) | a third table `scope_fv.py` (FV_PACKAGES, FV_GRANTS, PINNED_FV_RESTRICTED) on the same mechanism; tripwire tests for it | FV-PINS |
| tests/architecture/rules/scope_mv.py:23 `MV_PACKAGES` | only `trader.adapters.bybit`, `trader.adapters.okx` | Kraken and any spot/options sub-packages added by their tasks, never by widening | FV-PINS + KR0 |
| tests/unit/boundary/test_scope_mv_rule.py:200-252 (review examples incl. `/api/v5/account/spot-manual-borrow-repay`, `/v5/spot-margin-trade/set-leverage`) | every margin path is a finding (correct today) | stays a finding; the margin task adds exact grants for the few rows it owns and the test asserts the rest stay denied | FV-PINS |
| tests/unit/boundary/test_scope_rule.py:107 (`/api/v3/order` is a finding) | spot write path is never written | unchanged as a scanner test; the spot trade face gets one exact grant | FV-TRADE-Binance |
| tests/unit/binance_read/test_scope_law.py:310-312 | the only spot-host row is apiRestrictions | spot read rows (exchangeInfo, account, myTrades, VERIFY) added by the spot read task; test re-pinned to the new exact list | FV-READ-Binance |
| tests/architecture/test_venue_static.py:829 `SEGMENTS_OF[BINANCE] == BINANCE_SEGMENTS`; :831-832 every segment has a MarginModel and QuantityUnit | Binance has exactly the two futures segments | `BINANCE_SEGMENTS` keeps meaning "Binance FUTURES segments" (members never renamed; doc and test say so); new test: SEGMENTS_OF[BINANCE] = futures + spot + margin + options segments; a spot segment's margin model is an explicit "none/cash" row, not a missing row | FV-VOCAB |
| tests/architecture/test_venue_static.py VEN-1..VEN-4 (lines 1-40) | guards two-way branches over 4 segments | applies unchanged to the new members (good); the guarded-branch table grows only by the tasks that add branches | FV-VOCAB |
| tests/architecture/test_risk_static.py:20-33 RSK-3 (no exp, log, pow) | statistics need only + - x / sqrt fsum | keep the ban; options risk uses payoff and venue-Greek Taylor bounds (finding 9). A pricer, if ever wanted, lives outside the decision path and only feeds data | FV-RISK-OPT |
| MV:716 law 5 "No spot orders, ever ... static test forbids /api/v3/order, Bybit category=spot writes, OKX tdMode cash" (also MV:222, MV:544, MV:1348, MV:1356) | spot is never traded | replace by: "a product's write paths exist only in that product's granted modules; an OFF product's writes are refused by sbox G1/G3; the static test lists every product path and its owning module" | FV-PINS (amends MV13) |
| MV:717 law 6 and KR:826 law 7 (no transfers, account-level writes) | no funds movement and no account setting writes | keep withdrawals and sub-account writes forbidden; add the exact margin-mode and borrow/repay rows as their own class; transfers per Q-FV (finding 5) | FV-PINS |
| P5:438-441 "No withdrawal, transfer, wallet, Spot, Margin or Options code" and P5:442 names rule | Phase 5 has no other-product code | becomes "only in the files of the FV tasks, each with exact grants"; withdrawal/transfer/wallet part kept | P5 E0 amendment (FV-PINS) |

### 2.2 L0 vocabulary (src/trader_domain)

| Where | Assumes today | Must change | Owner |
|---|---|---|---|
| src/trader_domain/contract_family.py:1, 16-46 (module doc "The four Binance futures families") | every listed instrument is a futures contract | the module becomes the instrument vocabulary of every product, or a sibling module holds the non-futures kinds; the "a name never decides" rule stays | FV-VOCAB |
| contract_family.py:90-105 `ContractVenue` {USD_M, COIN_M, BYBIT_LINEAR, OKX_SWAP} | listing segments are futures segments | append (never rename) segments per venue and product, e.g. Binance SPOT, MARGIN (cross, isolated), OPTIONS (eapi); Bybit SPOT, INVERSE, OPTION, and LINEAR dated futures; OKX SPOT, MARGIN, FUTURES (dated), inverse SWAP, OPTION; Kraken PF_ (exists in KR), FF_/FI_/PI_ if still listed, SPOT (VERIFY each with the researchers) | FV-VOCAB |
| contract_family.py:108-142 `QuantityUnit` {BASE, CONTRACT_INVERSE, CONTRACT_LINEAR} | three units of a futures quantity | spot is BASE with a QUOTE-order variant (quote-quantity market buys); options need CONTRACT with a multiplier in the underlying (VERIFY per venue); an option premium unit (quote or coin) | FV-VOCAB |
| contract_family.py:145-188 `ContractFamily`, `_USER_GROUPS`, `_DELIVERY_FAMILIES` | five futures families + UNKNOWN; "delivery" = quarterly | append SPOT, SPOT_MARGIN, OPTION (call/put is an instrument field, not a family), and dated linear/inverse futures families of the other venues; `is_delivery` true for dated futures only; a new `has_funding` / `has_expiry` / `is_option` property set instead of family name checks | FV-VOCAB |
| contract_family.py:305-350 `_RULES` (segment, contractType) -> family | Bybit and OKX rows are crypto perpetuals only (Q1) | total rows for every new segment and its venue words (Bybit `category`, OKX `instType`, Kraken `type`, Binance options `side`/`strikePrice`/`expiryDate`, VERIFY); TradFi rows on Bybit/OKX stay UNKNOWN unless he decides (Q-FV) | FV-VOCAB |
| contract_family.py:432-446 `_SEGMENT_SIZES`; ContractRecord :571-580 `is_inverse`, `is_delivery`, notional :383-425 | contract size or value only for futures | option multiplier, strike, expiry, settle asset, call/put; spot base/quote assets and their two precisions | FV-VOCAB |
| src/trader_domain/exchange_models.py:253-264 `ContractType` | Binance futures contract types | spot and option instruments have no contractType; parse per venue product, UNKNOWN fails closed | FV-VOCAB |
| exchange_models.py:160-196 `Side`, `PositionSide`, `PositionDirection`, `OrderType` | futures order types incl. STOP_MARKET, TRAILING_STOP_MARKET | spot types (STOP_LOSS, STOP_LOSS_LIMIT, TAKE_PROFIT_LIMIT, OCO/OTO lists, LIMIT_MAKER; VERIFY), option order fields; `PositionDirection` for spot = holding; option position side BUY/SELL (long/short premium) | FV-VOCAB |
| exchange_models.py:245-250 `MarginType` {ISOLATED, CROSSED} | futures margin type | a product-level margin mode: NONE (cash spot), MARGIN_ISOLATED, MARGIN_CROSS, PREMIUM_PAID (long option), OPTION_MARGIN (short option); finding 10 | FV-VOCAB |
| exchange_models.py:621-666 `ApiRestrictions.trading_scope_clean` | "clean" = spot, margin and PM explicitly False | a per-product verdict function (needed products ON must be True, PM stays False, withdrawals/transfers False); `trading_scope_clean` kept for the futures-only model | FV-KEYS |
| src/trader_domain/key_model.py:19-34 `ExchangeKeyModel` | SINGLE_KEY_FUTURES = spot/margin/transfer off; FULL_TRADING holds them as WARN | a model (or a product-aware stance) where each product's permission is judged by HIS product switch: ON -> needed, OFF -> WARN, withdrawals/internal transfer/PM FAIL | FV-KEYS |
| src/trader_domain/venues.py:86-95 `VenueId` {BINANCE, BYBIT, OKX} | three venues; account identity = one key, one wallet (:3-8) | KRAKEN appended (KR task); if Kraken spot needs a second key, decide two identities or multi-key venue (finding 12); "one wallet" becomes "one account, several pools/wallets" | FV-VOCAB + KR |
| venues.py:98-118 `_VENUE_OF_SEGMENT`, `SEGMENTS_OF`, `BINANCE_SEGMENTS` | Binance = two futures segments | total rows for new segments; `BINANCE_SEGMENTS` stays the futures pair; a new `BINANCE_FUTURES_SEGMENTS` alias is NOT needed if the doc and test say so | FV-VOCAB |
| venues.py:136-153 `require_binance_segment` (message "belongs to ... not to Binance") | every non-futures-Binance segment is another venue | message and contract: "not a Binance FUTURES segment"; a Binance spot segment must be refused by futures-only paths too (it is, because it is not in BINANCE_SEGMENTS) | FV-VOCAB |
| venues.py:261-303 `MarginModel`, `_MARGIN_MODELS` | margin arithmetic of four futures segments, ISOLATED formulas | rows for spot (CASH: no liquidation), spot margin per venue (margin level formula, VERIFY), option (premium / venue option margin), Kraken flex (KR) | FV-RISK-MARGIN, FV-RISK-OPT |
| venues.py:306-376 `CredentialKind`, `VenueDescriptor`, `VENUE_DESCRIPTORS` | one credential set per venue; descriptor segments == SEGMENTS_OF | Kraken HMAC-SHA512 kinds (KR); a second Kraken key if decided | KR + FV-VOCAB |
| src/trader_domain/coin_map.py:218-232 `_REFERENCE_RULES`, `_REFERENCE_FAMILIES` (perpetuals only) | the reference instrument of a coin is a perpetual | new segments get explicit rows (spot never a reference while a perpetual exists; a spot-only coin needs a spot reference or stays untradable for stats, Q-FV); coin fields for spot (`baseAsset`, `baseCoin`, OKX `baseCcy`) and options (underlying `uly`, VERIFY) | FV-VOCAB |
| src/trader_domain/risk_intent.py:160-171 `IntentAction` {ENTER_LONG, ENTER_SHORT, ADD, REDUCE, CLOSE, ...} | an entry is a directional futures position | spot BUY is ENTER_LONG; spot ENTER_SHORT is legal only with MARGIN ON (borrow); options need an instrument-and-structure intent (BUY_OPTION, SELL_OPTION, STRUCTURE with legs) or a `structure` block; new actions appended only | FV-RISK-OPT + FV-RISK-SPOT |
| risk_intent.py:88 `MAX_LEVERAGE_REQUEST = 125`; :725-726 `leverage_request`, `margin_type_pref` | every entry has a leverage and a margin type | null for cash spot and long options; spot margin leverage from the venue's margin tiers | FV-RISK-SPOT/MARGIN |
| risk_intent.py:504-518 `AuthorityScope.families`, `.sides` (LONG/SHORT) | brain authority covers futures families and two sides | families include the new ones; option authorities need a structure kind and a max-loss bound; the authority covers the coin and product, never a free strike choice by the AI (code chooses strike/expiry, Q-FV) | FV-BRAIN + FV-RISK-OPT |
| risk_intent.py:560-626 `_SHAPES` | every entry has order + sizing + protection (stop) | shape per product: long option entry has no stop (premium is the bound), a structure has legs; spot entry stop optional but sized as if absent when missing (W = notional x stress) | FV-RISK-* |
| src/trader_domain/risk_inputs.py:375-452 `_SegmentRule`, `_SEGMENT_RULES` (total over segments) | four futures segments, families of each | rows for every new segment (families, size fields, min notional rules) | FV-VOCAB |
| risk_inputs.py:858-872 `PoolBalance`; :874-909 `HeldPosition` (one-way, isolated wallet, leverage, liquidation price) | a position is a one-way futures position | spot holdings are pool balances with a bot-owned quantity; margin adds a liability record (asset, borrowed, interest accrued, rate, as_of); options add an option position record (contract, qty, side, avg premium, mark, Greeks, IV, expiry) | FV-RISK-SPOT/MARGIN/OPT |
| risk_inputs.py:968-1002 `AccountModes` {one_way, single_asset_ok, trading_locked} | three futures account modes | per-product modes: spot margin mode on/off and cross/isolated, Bybit UTA margin mode, OKX acctLv, Kraken unified wallet, option margin mode (VERIFY); unknown refuses | FV-RISK-MARGIN |
| src/trader_domain/risk_limits.py:97-100 `LIMIT_FAMILIES = every known family`; :199-216 `FamilyLimits`; :263 `allowed_families`; :275 `allowed_margin_types`; :289 `min_time_to_delivery_s` | the limit set has exactly one entry per known (futures) family | new families get limits with the strictest defaults; `allowed_families` default explicit futures tuple; new keys: option min time to expiry, max premium fraction, max vega, max short-option exposure (0), borrow interest cap, max borrow fraction, spot max inventory fraction | FV-RISK-* + R-keys task |
| src/trader_domain/risk_codes.py (catalogue, append-only) | futures codes (FAMILY_NOT_ALLOWED, DELIVERY_TOO_CLOSE, ACCOUNT_MODE_UNSUPPORTED, UNDERLYING_HELD_ON_OTHER_VENUE, ...) | append: PRODUCT_OFF, PRODUCT_NOT_READY, BORROW_UNAVAILABLE, BORROW_RATE_TOO_HIGH, LIMIT_LIABILITY, EXPIRY_TOO_CLOSE, LIMIT_VEGA, SHORT_OPTION_REFUSED, STRUCTURE_INCOMPLETE, INVENTORY_NOT_OWNED (names for the architect) | FV-RISK-* |
| src/trader_domain/guard_wire.py:16-17 and :117-176 `GuardCode`; :215-227 `CeilingKey` (closed ten); :230-234 `MarginMode`; :261-265 `AuthoritySide` | futures guard vocabulary; Kraken not yet a VenueId | new GUARD codes (PRODUCT_OFF, INVENTORY, BORROW, PREMIUM, STRUCTURE); CeilingKey stays closed: product ceilings are new class-H numbers carried in CeilingView, not new keys unless he wants them in the ten (Q-FV); MarginMode per product | FV-GUARD |
| guard_wire.py:405-420 `CeilingView.allowed_families`; :490-520 `VenueGuardFacts` (venue_switch, leverage_in_force, withdrawal_permission); :541-550 `RegisteredAuthority.families/sides`; :596-607 `GateEnvelope` (declared_stop, target_leverage, margin_type) ; :616-621 `WriteRequest.segment: str` | the guard sees futures facts; an envelope always has a stop, a leverage and a margin type | GuardFacts gains product switches per venue and per-product permission states; GateEnvelope gains product, structure id, max-loss (premium or structure width) and borrow fields; parity with trader_safebox/wire.py | FV-SWITCH + FV-GUARD |
| src/trader_safebox/wire.py:73-89 `Venue`, `Family`; :288 `allowed_families` | mirror of the futures enums | same appends as L0 (parity test tests/safebox/test_wire_parity.py); SAFE_BOX bundle (his tap) | FV-SWITCH |

### 2.3 Risk engine (Phase 4 code)

| Where | Assumes today | Must change | Owner |
|---|---|---|---|
| src/trader_domain/risk_evaluate.py:1094-1108 `instrument()`: `spec.family in limits.allowed_families` | the family allow-list is the only product gate | AND the product switch from GuardFacts (PRODUCT_OFF) and the product readiness (PRODUCT_NOT_READY) | FV-SWITCH |
| risk_evaluate.py:1146-1152 (perpetual families require a funding rate) and :1921-1945 (every non-delivery family requires funding samples) | "not delivery" means "perpetual" | use a `has_funding` property: spot, margin and options have no funding; margin has an interest carry instead; options a theta carry | FV-RISK-* |
| risk_evaluate.py:1161-1167 `DELIVERY_TOO_CLOSE` for quarterly families | only quarterlies expire | the same rule for every dated future of every venue and for options (min time to expiry; the last window reduce-only) | FV-RISK-OPT |
| risk_evaluate.py:1824-1830 `_book_context`: ISOLATED required, else ACCOUNT_MODE_UNSUPPORTED | every entry is isolated futures | per product loss-bounding mode (finding 10) | FV-RISK-* |
| risk_evaluate.py:2061 guard view `allowed_families`; :2121-2125 and :2372 `fence_form(... margin_type=ISOLATED)` | the guard fence is futures-shaped | product-specific fences (section 3) | FV-GUARD |
| risk_evaluate.py:1568-1584, :3306 `POSITION_CONFLICT`; risk_codes `UNDERLYING_HELD_ON_OTHER_VENUE` (one bet per coin, MV:2024 Q10) | one position per coin across venues | a spot holding and a perp short on the same coin are one bet unless declared as a TWO_LEG (cash-and-carry); a covered call is a structure over the spot inventory; defaults keep one bet per coin | FV-RISK-SPOT + MV15 |
| src/trader_domain/risk_book.py:34-60 (COIN-M collateral row; no hedge credit; one underlying bucket) | exposure rows are futures positions, entries, reservations, collateral | spot holdings reuse the COLLATERAL-style long delta row (bot-owned and foreign quantities apart); margin adds a LIABILITY row (short delta of the borrowed asset); options add rows with delta-equivalent notional and a structure max-loss | FV-RISK-* |
| risk_book.py:955-1010 candidate row (`stress = min(size*move, size/lever) + taker*size`; margin = size/lever; "linear in the quantity") | candidates are delta-one and linear | spot: stress = size x move + fees (no 1/L bound), margin 0; margin trade: + liability interest; options: per-structure loss linear in the number of structures (OK for cap_headroom), but book-level stress needs grid revaluation | FV-RISK-* |
| risk_book.py:1378 `cap_headroom` | linear search over one quantity | keeps working per structure unit; new caps (vega, premium, liability) added to the clip chain | FV-RISK-OPT/MARGIN |
| src/trader_domain/risk_money.py:11-41, :126-135 `VENUE_ROWS`, :709 `liquidation_price`, :818 `initial_margin`, :867 `cost_to_open` (refuses Bybit/OKX), :942 `funding_estimate` | margin math of linear/inverse futures | new rows: spot cost to open = notional + fee (no leverage); margin liquidation by margin level; option cost = premium + fee; interest estimate function | FV-RISK-SPOT/MARGIN/OPT |
| src/trader_domain/venue_liquidation.py:1-40, :82, :97 | Bybit/OKX isolated futures lines only | spot-margin liquidation lines per venue (VERIFY formulas) | FV-RISK-MARGIN |
| src/trader_domain/risk_stats.py:552-563 `sigma_floor`, :774-785 `correlation_group`, :1363-1379 `stress_floor` | family is crypto or TradFi | new families map to the crypto group (spot = same coin bucket); IV-based stress for options | FV-RISK-* |
| risk_stats.py:107-128 `CRASH_DAYS`, :1407-1427 `stress_move` | adverse 1-day move per coin and side | reused for spot and margin; options add an IV shock and the time to expiry | FV-RISK-OPT |
| risk_stats.py:1430-1470 `StressPosition`, `position_stress_loss` (ISOLATED or CROSSED only; "a stress loss is ISOLATED or CROSSED") | every position has a margin type and leverage | a stress function per product kind (cash, margin, long option, structure, short option) | FV-RISK-* |
| src/trader_domain/risk_sizing.py:747 `liquidation_requirement`, :782-860 `LeverageCase`/leverage choice | leverage is an engine output for futures | not applied to cash spot or long options; margin uses its own margin-level buffer requirement | FV-RISK-SPOT/MARGIN |
| src/trader_domain/risk_ceilings.py:99-100 `_HARD_LEVERAGE_MAX 50`, `_MIN_MAINTENANCE_RATE`; :166-220 `fence_form` (LIMIT_REQUIRED, ISOLATED_REQUIRED, stop sides); :223-316 `FenceLeg`/`fence_risk` (linear/inverse W); :381 `fence_leverage` | GR-1 is futures | L0 mirror of the per-product GR-1 (section 3); spot SELL capped by bot-owned inventory; long option W = premium + fee | FV-GUARD |
| risk_ceilings.py:536-760 `PaperPool`, `PaperPosition`, `PaperVenueAccount`, `paper_guard_facts` | paper guard over futures positions | per-product paper facts (FV-PAPER) | FV-PAPER |
| src/trader/risk/paper_guard.py:322-335 (families tuple, the five futures families hard-coded) and :360-366 (`VenueId.BINANCE`, `MarginMode.ISOLATED`) | paper guard profile = Binance futures, isolated | built from the family/product tables, not literals; product switches in the paper profile | R11 follow-up / FV-PAPER |
| src/trader/risk/paper_leverage.py:47-51 `LEVERAGE_MAX`, `FEE_IN_MAINTENANCE = {OKX}` ("Kraken joins when it is a VenueId") | futures leverage bound | n/a for cash spot and long options; Kraken row with KR | FV-PAPER + KR |
| src/trader/risk/inputs.py:1739 (`venue_of(key.segment) is not VenueId.BINANCE` -> no instrument) | the paper source is Binance futures only | product-aware native sources per venue | FV-PAPER |
| src/trader/risk/virtual_account.py:132, :147, :247; src/trader_domain/virtual_account.py:3 ("One scalar funds one Binance USD-M USDT pool") | the virtual book is one Binance USD-M pool | one pool per product wallet when its product is ON in PAPER | FV-PAPER |
| src/trader_domain/paper_config.py:34, :842-878, :1157-1161, :1323 (`LIMIT_FAMILIES` totality) | paper limits cover the five families | follows the new family list | FV-PAPER |

### 2.4 Configuration registry (src/trader/config/keys.py)

| Where | Assumes today | Must change | Owner |
|---|---|---|---|
| keys.py:518-545 `universe.eligible.contract_types` {PERPETUAL}, `quote_assets` {USDT} (class C) | the scanner universe is USDT perpetuals | per product eligibility keys (spot quote assets, option underlyings and expiries), OFF products excluded from the active universe | FV-MD |
| keys.py:1311-1316 `RISK_FAMILIES` (every known family), :1407-1418 `risk.limits.allowed_families` default = all | appending a family enables it | explicit futures default (finding 1); test tests/unit/config/test_risk_keys.py:104 (`ALL_FAMILY_NAMES`) re-pinned | FV-VOCAB |
| keys.py:1449-1496 `_FAMILY_RISK`, `_FAMILY_LEVERAGE`, `_FAMILY_SPREAD_BPS` (total over five) | per-family defaults for futures | rows for every new family, strictest (proposed default, not financial advice) | FV-RISK-* |
| keys.py:1316 `RISK_MARGIN_TYPES`, :1544-1553 `risk.limits.allowed_margin_types` [ISOLATED] | futures margin types | per-product modes (finding 10) | FV-RISK-* |
| keys.py:683-696 `sec.exchange_key.model` | Binance key model only | per venue and product permission policy (FV-KEYS) | FV-KEYS |

### 2.5 Key permissions (core preflight, plans, router checkers)

| Where | Assumes today | Must change | Owner |
|---|---|---|---|
| src/trader/sys/preflight/checks.py:1364-1418 (`_SPOT_AND_MARGIN`, `_MARGIN`, `_PORTFOLIO_MARGIN`, `_VANILLA_OPTIONS`, `_FIX_API_TRADE`, `_SCOPE_FLAGS`, `_stances`, `_STANCES`) | spot/margin/options are FAIL (futures model) or held WARN (full model) | stance by HIS product switch: ON -> must be ON (else that product NOT_READY), OFF -> WARN; PM, withdrawals, internal transfer FAIL; universal transfer per Q-FV | FV-KEYS |
| checks.py:1695-1720 `check_key_trading_scope` (title "API key has no spot, margin or portfolio-margin trading") | the clean scope is futures-only | per product lines | FV-KEYS |
| checks.py:430-505 `check_position_mode` (one-way), `check_asset_mode` (single-asset; multi-assets FAIL); :1096 `check_coinm_flat` | futures account modes | unchanged for futures; spot/margin/options account checks added per product | FV-KEYS |
| checks.py:1836-1850 `_KEY_MODEL_CAPABILITIES` ("capabilities that this software never uses") | software has no spot/margin code | text changes once the products exist (they are used when ON) | FV-KEYS |
| src/trader/admin/ctl/exchange.py:28-46; src/trader/admin/ctl/render.py:383, :664-680; src/trader/admin/vault/commands.py:92-101 (PERMISSION_NOTE) | "the product trades futures only"; options/FIX "named by no decision" | texts: futures by default, other products by his switch; options/FIX now decided (options a product; FIX still unused) | FV-KEYS |
| MV:965 Bybit verdict (Spot, Options, Exchange, Earn groups must be empty; uta 1) | futures-only key | Spot and Options groups judged by his product switches; Exchange (convert) and Earn stay FAIL; Wallet groups FAIL (VERIFY group names) | MV2 amendment (FV-KEYS) |
| MV:966 OKX verdict (acctLv must be "2"; posMode net; ctIsoMode automatic) | futures mode account only | allowed acctLv set by the products ON (spot margin and options may need a different level, VERIFY); PM level per Q-FV | MV2 amendment (FV-KEYS) |
| C:/Users/NSDAA/CRYPTO/.cache/okx-check/binance_key_check.py:64-87 (`want_on` Reading+Futures; spot/margin/options NOTE "not needed") | futures-only advice | per-product advice (router deploy through sync_state deploy, manifest row exists for kraken only) | FV-KEYS |
| .cache/okx-check/okx_key_check.py:24, :70-74 (acctLv != "2" is PROBLEM) | Futures mode required | per-product account level advice | FV-KEYS |
| .cache/okx-check/kraken_key_check.py:79-82, :648 ("a Spot key does not work here"), :778-818 (USDT/USD only), :897 (Unified Wallet refused) | Kraken = derivatives flex wallet only | a spot key check on api.kraken.com if decided; unified wallet policy (Q-FV) | KR3 amendment (FV-KEYS) |
| SI:2831 (non-futures write permission seen on any key refuses everything) | any spot/options permission is a breach | finding 4 | FV-GUARD |
| P17:337-341, :1287, :1760; LX:644-645; ROADMAP:28; RA:76, RA:84, RA:103 | the new router key is "Reading + Futures only", options and FIX off | still the default while only futures are ON; the portal tells him which permission each product needs when he switches it ON | FV-PORTAL + FV-KEYS |

### 2.6 SAFE BOX (guard, allow-list, egress) and the per-exchange switches

| Where | Assumes today | Must change | Owner |
|---|---|---|---|
| SI:2829-2850 (venue switches, withdrawal lock), SI:2019 (`venue_switch` record), src/trader_domain/guard_wire.py:435-437 | one switch per venue | add the product switch (finding 2); first value OFF for every non-futures product; set only on the safe-box page; e-mail on every change; GO LIVE does not change it | FV-SWITCH |
| SI:626 G4 FORM (LIMIT, never MARKET, never conditional entry, ISOLATED, stop strictly on the loss side) | futures entry | per product: spot BUY LIMIT, stop optional but W counts the gap to the stress level; long option LIMIT on premium, no stop; spot-margin ISOLATED pair; short option refused by default | FV-GUARD |
| SI:577 per-order W (linear and inverse formulas) | delta-one W | spot W as linear; margin W + interest reserve over the max hold; option W = premium x qty x multiplier + fees; structure W = max loss of the structure | FV-GUARD |
| SI:631 G7 LEVERAGE (L <= 50 and the liquidation-buffer line) | futures leverage | n/a for cash spot and long options; margin leverage <= his ceiling with a margin-level buffer | FV-GUARD |
| SI:639 G15 SETTINGS (marginType ISOLATED only; modes only toward one-way/net/isolated while flat) | futures settings | spot-margin isolated mode, Bybit spot-margin toggle, OKX auto-borrow off, option MMP (VERIFY) as exact SETTING rows while flat | FV-GUARD |
| SI:582-594 VALID_STOP forms (Binance STOP_MARKET algo, Bybit Market+MarkPrice, OKX conditional, Kraken stp reduceOnly) | protection = reduce-only futures stop | spot protection forms (a stop-loss order that sells at most the bot-owned quantity; VERIFY trigger price kinds per venue); options: none (premium-bounded) or the structure's own legs | FV-GUARD |
| SI:595-600 A_v (worst fall of E_v if stops fill) | futures positions and coin pools | spot inventory (to the stop or the crash level), liabilities with interest, option premiums and structure max losses | FV-GUARD |
| SI:774-775 and P5:2131 refused by name ("every spot path or category"; "withdraw, transfer, convert, ..., lending, earn, loan") | no spot, no loan | spot/margin/options paths become exact WRITE rows per product, refused while the product is OFF; `loan`/borrow rows only the exact margin rows; withdraw, transfer, convert, earn, sub-account, copy trading, trading bots stay refused | FV-GUARD (SI2 amendment) |
| SI:1830 mutation "Bybit category spot" accepted | spot category is always a refusal | mutation becomes "Bybit category spot accepted while SPOT is OFF" | FV-GUARD |
| SI:393 SG2 "There is no spot path" | safety goal | "no path of an OFF product" | FV-GUARD |
| src/trader_safebox/data/egress.toml:11-17 (Binance hosts; api.binance.com "apiRestrictions only"), :34-42 (Kraken futures host only; api.kraken.com refused) | futures hosts | Binance spot/margin REST and streams, options REST and streams (VERIFY hosts); Kraken spot host if decided; each a SAFE_BOX change with NEEDS_ROUTER_ACT | FV-GUARD |
| src/trader_safebox/data/MANIFEST.toml; src/trader_safebox/si/data/paths.toml:9-40 (CORE_PREFIXES incl. `trader.adapters.*.trade_*`, `trader_domain.risk_*`) | core classification of futures modules | new product modules under the same prefixes (no change if names follow them); new L0 product modules added to CORE_PREFIXES | FV-PINS |
| P5:2125-2131 (allow-list: Binance marginType ISOLATED only, risk-increasing LIMIT, MARKET only reduce-only) | futures allow rows | per-product allow rows (P5 AMENDMENT 5 text amended) | FV-TRADE-* |
| P4:1648 (CeilingView carries allowed families), P4:1655-1665 (his values: ISOLATED only, leverage 50, liquidation 3 stop distances beyond the stop) | ceilings are futures numbers | product ceilings he owns (max premium at risk, borrow fraction, spot inventory share); defaults strict; shown on GO LIVE page per product ON | FV-SWITCH |

### 2.7 Adapters, market data, execution, reconciliation (Phases 2, 3, 5 and MV/KR tasks)

| Where | Assumes today | Must change | Owner |
|---|---|---|---|
| src/trader/adapters/binance/endpoints.py:33-37 `HostKind` {FUTURES, SPOT, COIN_M}; :267 (the one SPOT row: apiRestrictions); client.py:89, :303-307 (`RULE_NO_SPOT_ORIGIN`); settings.py:65, :83; budget.py:144-146 | the spot host serves one permission read | spot/margin/options read rows and their weight pools (VERIFY weights) | FV-READ-Binance |
| src/trader/admin/ctl/real_wiring.py:78, :153, :267; market_real_wiring.py:106-116 (`spot_origin=None`); scope.py:475-478 grant reason "the host of apiRestrictions" | spot host only for permissions | new exact SCOPE-URL grants with new reasons when spot/options adapters land | FV-READ-Binance |
| src/trader/adapters/base/capabilities.py:18-40 (`AdapterAccess.READ_ONLY`); interface.py:108-190 (`ExchangeAdapter`: positions, open_orders, account_config, symbol_config, api_permissions) | futures read face | product-aware read faces (balances per wallet, liabilities, option positions, settlement history) | FV-READ-* |
| src/trader/adapters/bybit/__init__.py, okx/__init__.py (docstring only); MV7-MV10 (category=linear, instType SWAP) | linear perpetual adapters | spot, inverse, dated, option categories (Bybit `category` spot/inverse/option; OKX instType SPOT/MARGIN/FUTURES/OPTION) | MV7-MV10 amendments / FV-READ-* |
| src/trader/marketdata/universe.py:136-195 (reference roles: perpetuals and one quarterly); src/trader/marketdata/* (Binance fstream/dstream hub) | the hub is Binance futures | spot books and trades, option chains with mark IV and Greeks, borrow rates; a product's data run only when its product is ON or recording is decided (Q-FV) | FV-MD |
| src/trader_domain/market_models.py:326-395 `MarkPriceTick` (funding fields), brain_pack.py:335-338 `FundingSection` | every instrument has mark and funding | spot has no mark/funding (last/mid), options have mark price + mark IV + Greeks | FV-MD + FV-BRAIN |
| P5:612-628 WRITE_TABLE (USD-M and COIN-M order and algoOrder rows), P5:2048 (per venue), tests/security/test_write_path_confinement.py (planned) | futures write table | per product tables, pinned as subsets of the sbox allow-list | FV-TRADE-* |
| P5:1421 `RISK.POSITION_CONFLICT` (one-way: one ENTER per symbol), P5:1463 (marginType only when flat), P5:978-979 (paper liquidation at isolated price) | futures order manager and paper | spot inventory lots, margin borrow/repay lifecycle (repay is RISK_REDUCING and never blocked), option lifecycle including expiry settlement events | FV-TRADE-*, FV-RECON, FV-PAPER |
| P5:857 protection join (positionRisk + openAlgoOrders + openOrders) and E13 recon | futures recon | spot balance recon against the bot-owned ledger; liability and interest recon; option positions and settlement recon | FV-RECON |
| MV:1328-1356 MV13 announcements reader (spot exchangeInfo read only; "create any spot order code" forbidden) | spot is data only | reader unchanged; the "no spot order code" Must NOT is replaced by FV-PINS | MV13 amendment |
| MV:509-531 4.7 two-leg primitive; MV:2032 Q18 (perpetual vs quarterly; cross-venue carry; each leg <= 2x) | two futures legs | spot-perp cash-and-carry (RA:147 deferred "spot leg of funding delta-neutral" becomes buildable) and N-leg option structures; legging order rule (buy protection first) | MV15/MV23 amendment + FV-RISK-OPT |
| MV:331-409 4.4 (one book view; margin cannot move between venues; ISOLATED liquidation estimates) | futures pools per venue | pools per product wallet; "margin cannot move between wallets" unless transfers decided | FV-RISK-* |
| MV:2015 Q1 (crypto only on Bybit and OKX), KR:2886 Q-KR1 (crypto PF_ only), KR:2887 Q-KR2 (USDT collateral only), KR:2890 Q-KR5 (no spot key), KR:1320 (only PF_ flexible futures admitted), KR:2539 KR-W1 (sendorder symbol ^PF_...USD$, no PI_/FI_/FF_), KR:2552 (options-mm, rfqs, assignmentprogram refused), KR:2568 (SPOT-SIDE ledger rows refuse RISK_INCREASING), KR:1751 and SI:2606 (unified_balances true refuses Kraken) | Kraken = crypto linear perpetuals on a separate flex wallet | revisit each under "every product, OFF by default": dated/inverse Kraken futures if still listed (KR K6 says inverse delisted, VERIFY), spot via api.kraken.com, unified wallet policy; TradFi perpetuals stay UNKNOWN unless he decides | KR amendments (FV-READ-Kraken, FV-TRADE-Kraken) |

### 2.8 Brains, tools, lab, portal

| Where | Assumes today | Must change | Owner |
|---|---|---|---|
| BR:1516 charter line "Binance futures only (the four families)"; BR:1555 (Brain AMENDMENT 5: "Binance, Bybit and OKX USDT-margined futures") | the brains decide futures only | human-owned charter bump: the products ON per venue (taken from the switches, data not prose), still futures by default; Kraken added | FV-BRAIN (BR-B8) |
| src/trader_domain/brain_outputs.py:224-229 `PlanSide`, :298-303 `DecisionAction` {ENTER_LONG, ENTER_SHORT, NO_TRADE}, :849-893 `DecisionV1` (leverage_request 0..MAX, stop, take_profits) | a decision is a directional futures plan | add a product/structure dimension: a view (direction, horizon, volatility view) that code maps to a product; options only as closed structure kinds (long call/put, debit/credit vertical) with a max-loss; schema version bump (v2) | FV-BRAIN |
| src/trader_domain/brain_pack.py:416-430 `SymbolFacts` (family, venue, funding section mandatory) | every symbol has funding | product sections: spot (no funding), borrow rate, option chain summary (IV term, skew, OI) | FV-BRAIN |
| docs/TOOLS.md:302, :305, :308, :366, :375, :560, :574 (get_market_data funding, get_funding_rate, get_positions leverage and liquidation, submit_order ENTER_LONG/ENTER_SHORT/ADD with leverage_request >= 1, decision_type, sch.manage) | the tool surface is futures | product-aware tool schemas; leverage nullable; option and borrow fields | FV-BRAIN |
| P12:69-71, :200-216, :272-277, :407-416 (FM2 fill model with funding and liquidation), P17:730 (archive keys only data/futures/(um|cm)) | lab history and fills are futures | spot klines and trades archives, option chain recording from now (no option history means no option strategy can pass the lab gates), borrow-rate history, spot/option fill models | FV-LAB + FV-MD |
| P12:1534, RA:147 (2) SL-C2 "FUTURES-ONLY variant", RA:147 (3) "DEFERRED: the spot leg of funding delta-neutral" | spot leg needs his decision | his 2026-10-23 decision makes the spot leg BUILDABLE; it trades only when SPOT is ON for that venue and the lineage passes the gates | FV-LAB |
| docs/MARKET_INTELLIGENCE.md:401 Q-MI-6 ("Spot-perp basis and spot volume with the spot adapter"); docs/EXECUTION.md:579 EX-RV-07 ("Bybit and spot capabilities are not researched") | spot data waits for a spot adapter | spot data comes with FV-READ-*; research now done by the venue researchers | FV-MD |
| RA:136 and LX:774 (Trade page = Binance futures layout), P17 FN5/FN7 (P17:993, :1082), MV:760 MV28 (Exchanges page, per-venue switches), KR:870 (five start and five stop buttons) | the portal trades futures | Markets list and Trade page per product; the product switch matrix on the SAFE-BOX page (not core's portal, so no core code can flip it); each switch shows which key permission it needs and its readiness checks | FV-PORTAL + FV-SWITCH |
| P17:392 C14 "Unsupported Binance options. WINNER: P5 refused-by-name list" | options unsupported | supported and OFF by default | FV-PORTAL |
| MV:710 law 3 and KR:820, KR:2412 (no learning layer writes a venue switch, route rule, key or mode) | venue switches are human | extend the same sentence to product switches and product ceilings (no learning layer, no brain, no setting tool) | FV-PINS + LE |

---------------------------------------------------------------------------------------------------

## 3. The Phase 4 risk model today, and what each new product adds

### 3.1 Today (file:line)

Families and instruments
- `ContractFamily` has five known members and UNKNOWN (contract_family.py:145-158), decided from the
  exchange's words by the (segment, contractType) table `_RULES` (:305-350); `is_delivery` for the
  two quarterly families (:186-188). Segment rules (families, size fields, min notional) are one
  total table (risk_inputs.py:390-440).
- Per-family limits: `max_risk_fraction`, `max_leverage`, `max_spread_bps` (risk_limits.py:97-100,
  199-216). Defaults: risk 0.015/0.005/0.0075/0.0075/0.005, leverage 5/5/3/3/3, spread
  15/25/30/20/20 bps (keys.py:1449-1496; P4:1279-1300). `allowed_families` = all five (keys.py:1407-1418).
- Gates: family allowed (risk_evaluate.py:1099-1102, 1597, guard view 2061); perpetuals need a
  funding rate (:1146-1152); quarterlies need min_time_to_delivery 172,800 s (:1161-1167; P4:1323);
  TradFi sessions (:1205, :1785).

Margin
- `MarginModel` per segment: BINANCE_USDM (VERIFIED liquidation formula), BINANCE_COINM (DERIVED),
  BYBIT_LINEAR and OKX_SWAP (ESTIMATE, isolated) (venues.py:261-303; risk_money.py:11-41).
- Maintenance margin on bracket tiers (risk_money.py:497), initial margin (:818), cost to open
  (:867; refuses Bybit/OKX, fail closed), funding estimate (:942).
- Equity for sizing E = sum over pools of min(wallet, margin balance); stables 1:1; coin pools at the
  index; COIN-M collateral is one long delta row (risk_book.py:21-43).
- ISOLATED only: limits [ISOLATED] (P4:1306), engine requires it (risk_evaluate.py:1824-1830), guard
  G4/G15 (SI:626, 639; risk_ceilings.py:204-220). Account modes: one-way, single asset, API lock
  (risk_inputs.py:968-1002). Margin budget cap 0.60 of E (P4:1284).

Liquidation
- `liquidation_price` iterates tiers on the row of the margin model (risk_money.py:709-815;
  venue_liquidation.py:82, 97 for Bybit/OKX lines).
- Requirement: liquidation at least (B + 1) stop distances from the entry, B = 3
  (risk_sizing.py:747; P4:1661; SI:631). Leverage bound L <= min(50, floor((1 - (B+1) d) /
  ((B+1) d + m_eff))), m_eff = max(0.005, MMR_t + c_v) (risk_ceilings.py:381;
  src/trader/risk/paper_leverage.py:1-51).

Stress, CVaR and per-trade risk
- Stress move s = max(worst 1-day adverse move over cvar_max_days, crash constant of the coin
  (2020-03-12, 2021-05-19 and one more day), family floor) (risk_stats.py:107-128, 1363-1427).
- Position stress W_i = min(|N| s, |N| / L) + fees under ISOLATED, |N| s + fees under CROSSED
  (risk_stats.py:1441-1462); book caps: stress 0.12 E, one position 0.03 E (P4:1282-1283).
- FHS CVaR at alpha 0.975 over aligned scenario days, linear in each coin's signed delta
  (risk_stats.py:925-1139); missing correlation 1 within a group (risk_stats.py:774-785, P4:743).
- Per-trade risk W = q (|P - S| + fees (P + S) + slippage S), inverse W = n CS (|P - S| / min(P, S) +
  2 f + a) (risk_ceilings.py:284-316; SI:577); a position with no known stop counts |N| s
  (risk_book.py:44-49). No hedge credit anywhere (risk_book.py:50). Candidate rows are linear in
  quantity (risk_book.py:955-1010, cap_headroom :1378).

### 3.2 (a) Spot inventory: what a correct model adds

- Instrument: family SPOT; quantity BASE; base and quote precisions; min notional filter of the
  venue; no leverage, no funding, no liquidation, no expiry; fees may be charged in the received
  asset (the quantity after fee is what is owned) or in a fee coin (VERIFY per venue).
- Holding, not position: a spot "position" is the bot-owned quantity of the base asset in that
  product's wallet. Exposure row = long delta |q| x price (the COLLATERAL-style row of
  risk_book.py:36-43, reused), counted in net, underlying (one bet per coin with any perp on the same
  coin), cluster, sector, CVaR and stress. Pre-existing and manual balances are FOREIGN rows: they
  count as exposure (he may hold coins) but the bot never sells or pledges them; a bot SELL is capped
  at the bot-owned lot quantity, in core AND in sbox (finding 11).
- Per-trade risk W: with a stop, q (|P - S| + fees + slippage S) as for linear futures; without a
  verified stop, W = q P s (the stress move; s <= 1 because a long cash holding cannot lose more than
  its value). Gap budget: a spot stop can gap to the crash level, so G9g uses q x (S - P_crash).
- Stress: |N| s + fees (no 1/L bound: cash has no isolated margin cap).
- Cost to open: notional + fee; margin 0; "margin budget" replaced by a max inventory share of E
  (new class-H key, strict default).
- Equity: stable balances of the spot wallet are cash in that pool; coin balances are valued at a
  fresh spot price (mid or last, freshness like the mark rule); a non-stable quote (ETHBTC) gives two
  coin legs (long ETH, short BTC delta) -> default: stable-quoted pairs only (Q-FV).
- Protection: a venue stop-loss order on the held quantity; it reserves (locks) that quantity; it is
  not "reduce-only"; VALID_STOP must be redefined for spot (trigger price kind, market or a far
  limit, VERIFY per venue). A short in spot is impossible without margin: ENTER_SHORT on SPOT is
  refused unless MARGIN is ON (then it is a margin trade, 3.3).
- Data quality: spot book, trades and price freshness; listing age; the AMENDMENT 1 liquidity limits
  per product.

### 3.3 (b) Margin borrowing with interest and liquidation: what a correct model adds

- Account kinds (VERIFY all): Binance cross margin and isolated margin accounts (own wallets, borrow
  and repay as writes); Bybit UTA spot margin (a mode switch, auto borrow on order); OKX trading
  account spot margin (cross or isolated `tdMode`, auto-borrow or manual borrow-repay); Kraken spot
  margin (leverage on the spot order, rollover fees, VERIFY).
- State: assets A (per coin) and liabilities B (per coin) with accrued interest I(t); interest rate
  r(t) per hour from the venue, variable; borrow limit (max loanable) per coin and tier; the pool may
  be empty (borrow unavailable -> refuse, fail closed).
- Exposure rows: long margin = long base delta (bought with borrowed quote: quote liability);
  short margin = short base delta (borrowed base sold: base liability, which is a SHORT exposure
  on that coin that grows with price). Liabilities are rows of their own in net, underlying,
  stress and CVaR; no hedge credit between an asset and a liability of different coins.
- Liquidation: by MARGIN LEVEL ML = total asset value / (total liabilities + interest); the venue
  liquidates at its threshold (VERIFY per venue and tier). For an isolated pair:
  long (base Q bought, quote debt D): ML(P) = (Q P + C) / (D + I) -> P_liq = (ML* (D + I) - C) / Q;
  short (base debt Q_b, quote cash C): ML(P) = C / ((Q_b + I_b) P) -> P_liq = C / (ML* (Q_b + I_b)).
  Interest raises the debt over time, so the liquidation price moves toward the entry: the estimate
  must use the debt at the end of the maximum holding horizon at the worst published rate.
- Requirement: the same buffer law as futures (liquidation at least (B + 1) stop distances from the
  entry, B = his LIQ_BUFFER_MULT), on the interest-loaded liquidation price.
- Per-trade risk W = q (|P - S| + fees + slippage) + interest reserve (rate x debt x max hold,
  the analogue of the funding reserve G6F with the larger adverse of the current and predicted rate)
  + borrow fee if any. Shorts have unbounded upside: a verified stop is mandatory, and without one W
  = q P s_up (the upward stress move).
- Cross vs isolated: cross margin lets one wick take every asset of the margin account (the reason
  ISOLATED is his rule for futures); default isolated pair only, cross only by his decision (Q-FV).
- Lifecycle: borrow, then trade, then repay; repay is RISK_REDUCING and is never refused by latches
  or authority; auto-repay on close; liabilities reconciled every cycle; interest is a COST (PnL),
  never a NAV flow; a venue liquidation is the HUMAN-only "liquidation of our position" trip.
- Guard mirror: A_v includes debt growth and the liability's adverse move; G15 rows for margin mode
  writes while flat; no transfer row unless decided (finding 5).

### 3.4 (c) Options: what a correct model adds

- Instrument facts per contract (VERIFY per venue): underlying (index), call or put, strike K,
  expiry T (exact timestamp), European exercise, cash settlement against the venue's settlement
  price (an index average), contract multiplier m, premium tick and unit, settlement and premium
  asset (USDT/USDC linear, or coin-margined: premium in BTC/ETH, like COIN-M collateral), min size,
  venue mark price, mark IV and Greeks (delta, gamma, vega, theta), bid/ask IV, open interest.
- Long premium (buy call or put): max loss = premium x qty x m + fees, known at entry; no stop, no
  liquidation (VERIFY on unified accounts that a long option never adds margin). W = that premium.
  Exposure for the book = delta-equivalent notional (delta x qty x m x S) in net, underlying and
  cluster; the one-bet rule applies on the coin.
- Defined-risk spreads (vertical, butterfly, condor): max loss computed EXACTLY from the
  piecewise-linear payoff at expiry (rational arithmetic, no exp/log), e.g. a debit vertical =
  net debit, a credit vertical = width x m x qty - net credit; valid only while every leg is held:
  the structure is entered as a venue combo order or legged long-first (buy the protecting leg,
  then sell), never short-first; a partial fill that leaves a naked short leg triggers an immediate
  close of that leg (RISK_REDUCING). Same expiry and same settlement price keep the bound at
  expiry (VERIFY that every venue settles all strikes of one expiry at one price).
- Short options with undefined risk (naked short call, short put, short strangle): loss up to
  unbounded (call) or K x qty x m - premium (put); venue option margin and liquidation; gamma near
  expiry; vol spikes. Proposed default: REFUSED (not only OFF): no switch turns them on without a
  separate decision of his; covered forms (a call against bot-owned spot, a put with the full strike
  cash reserved) are structures with an exact bound and could be allowed under the SPOT and OPTIONS
  switches together (Q-FV).
- Greeks and IV in the risk engine (deterministic, RSK-3 compliant): use the VENUE's mark IV and
  Greeks as inputs with freshness rules; interim mark-to-market stress by a conservative Taylor bound
  dV ~ delta dS + 1/2 gamma dS^2 + vega dSigma + theta dt over a grid of dS in [-s_down, +s_up] and
  dSigma in [-x, +y] (IV shock), and the exact expiry payoff; for long premium the loss is capped at
  the premium. New caps: book vega per coin, gamma near expiry, total premium at risk, IV bid/ask
  spread as the options liquidity limit, share of open interest.
- Expiry, exercise and assignment: min time to expiry for entries (like min_time_to_delivery_s);
  the last window before expiry reduce-only; automatic cash settlement at expiry is a recon event,
  not an order; assignment risk exists only for short legs and is cash (VERIFY no physical delivery
  on all four venues); settlement windows block trading.
- Settlement asset: premiums and payoffs in a coin create coin collateral exposure (the COIN-M
  collateral rule, risk_book.py:36-43) and need the coin index; USDT/USDC settlement counts 1:1 as
  today.
- Brains and routing: the brains state a view; code chooses strike and expiry from a closed rule
  set (delta band, min liquidity, min time to expiry), so no AI picks a contract freely; every option
  entry carries a brain authority whose scope names the coin, the structure kind and the max loss.
- Lab: no option history exists in the archive today; option chains and IV must be recorded from
  the day the recorder gains them, and no option lineage can pass the lab gates before enough
  recorded history exists (honest statement for him).

---------------------------------------------------------------------------------------------------

## 4. Decisions to put to him (each with the default this map recommends)

| # | Question | Recommended default |
|---|---|---|
| Q-FV-a | Which products are ON at start? | FUTURES ON on every venue (as today); every other product OFF |
| Q-FV-b | New FUTURES products of the other venues (Bybit inverse and dated, OKX dated and inverse swaps, Kraken dated/inverse if listed): ON by default as "futures"? | ON only after that product's checks and gates pass; the switch shows NOT_READY until then |
| Q-FV-c | TradFi perpetuals on Bybit, OKX and Kraken (MV Q1, Q-KR1 said no) | stay UNKNOWN (watched, not traded) unless he decides |
| Q-FV-d | Transfers between his own wallets of one account (spot, margin, futures, options) | none; he funds each wallet himself; withdrawals stay HUMAN |
| Q-FV-e | Margin: isolated pair or cross margin | isolated only |
| Q-FV-f | Short options with undefined risk | refused, whatever the switch |
| Q-FV-g | Portfolio margin / unified-margin modes that couple futures with options or spot | refused (keeps futures ISOLATED) |
| Q-FV-h | Kraken spot: second key on api.kraken.com | built, OFF; the second key only when he switches Kraken spot on |
| Q-FV-i | Key permissions for an OFF product present on the key | WARN (not blocking); ON product without its permission = NOT_READY for that product only |
| Q-FV-j | Who picks the product for a directional view when both spot and perp are ON? | code (cost and risk rule), the brains state the view; options only as closed structure kinds |
| Q-FV-k | Spot pairs quoted in a coin (ETHBTC) | not traded; stable-quoted pairs only |
| Q-FV-l | Record option chains and spot books now (disk and CPU on the router) even while OFF | yes for the top coins, so the lab has history when he switches on |
