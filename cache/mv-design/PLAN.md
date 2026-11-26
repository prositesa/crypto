# MULTI-VENUE PLAN: Binance USD-M/COIN-M plus Bybit and OKX USDT linear perpetuals, built now

Planner, 2026-10-16 (about 00:45 local). This was a read-only run: this file is the only write outside scratch. No product file, git state, gate slot, router or account was touched. No exchange request was sent: no Bybit or OKX request, no Binance request, and no signed request. Web reading covered two official Bybit doc pages and one Bybit announcement doc page.

Inputs:
- the five investigator reports (architecture, bybit-v5, okx-v5, risk-routing, portal-security-test);
- docs/spec/readme-answers.md, rows at lines 135-175;
- docs/spec/RULES-PRECEDENCE.md;
- .cache/ROADMAP.md;
- the existing plans P4, P5, brain, learning, LX, P10, P12 and P17, including every amendment;
- the tree at HEAD 6ef8fe1 plus the uncommitted P4 R0-R3 files.

Evidence tags:
- DOC: an official page, with the URL or a line in the saved copy;
- REPO: path:line;
- LIVE: a recorded measurement;
- COMPUTED: my arithmetic on a LIVE file;
- ESTIMATE: arithmetic on assumptions;
- UNVERIFIED: not confirmed, with the reason.

Task ids are MV0..MV29. The hardening round is HX-MV1..HX-MV7. The verifiers are MV-V-BN, MV-V-BY and MV-V-OK. Lead actions are LA-MV1..LA-MV6.

=====================================================================================================
## 1. ملخص للمستخدم
=====================================================================================================

1. البرنامج يُبنى من الآن للمنصات الثلاث: Binance (العقود بالدولار وبالعملة) وBybit وOKX (العقود الدائمة بـ USDT). كل الأجزاء تُبنى الآن: محرك المخاطر والعقول وتوجيه الصفقات والمطابقة والبوابة والتنبيهات واختبار الربط. الشيء الوحيد اللي عليك لكل منصة: تربط مفتاحها من صفحة "المنصات" في البوابة.
2. بعد ضغطة GO LIVE الواحدة، أي منصة تربطها تبدأ التداول وحدها بعد ثلاثة فحوص:
   - المفتاح للتداول فقط والسحب مقفل؛
   - مطابقة نظيفة للحساب؛
   - اختبار صغير بأقل كمية، توافق عليه العقول، ويثبت أن وقف الخسارة موجود على المنصة نفسها.
3. Binance يبقى الأول ويجهز أولاً. Bybit وOKX تصير "جاهزة للربط" أول ما ينجح كودها في الفحوص، ولا يتأخر Binance بسببها.
4. كل شيء يشتغل على الراوتر. مفتاح Binance ومفتاح Bybit يُصنعان داخل الراوتر، ولا يخرج منهما إلا الجزء العام اللي تنسخه للمنصة.
5. OKX لا يسمح بهذا النوع. لذلك تكتب مفتاحه وسرّه وعبارة المرور في نموذج محمي في البوابة: جوالك يشفّرها قبل الإرسال، والبوابة نفسها لا تراها مكشوفة. لا في المحادثة ولا عند أي ذكاء اصطناعي أبداً.
6. محرك مخاطر واحد يرى المنصات الثلاث كمحفظة واحدة:
   - نفس العملة على منصتين تُحسب رهاناً واحداً، والبرنامج لا يفتح مركزين على نفس العملة في منصتين؛
   - حدودك (0.5% للصفقة، 2% يومياً، 10% تراجع ثم إغلاق، 30% خسارة كلية تنتظرك) تطبَّق على كل منصة وحدها وعلى المجموع.
7. كل قرار من العقول يروح لمنصة واحدة فقط، وهي الأرخص صافياً: رسومك الحقيقية، وفرق سعري الشراء والبيع، والعمق، والتمويل خلال مدة الصفقة. لا شيء يتداول بدون العقول.
8. صفحة "المنصات" فيها:
   - بطاقة لكل منصة: حالتها (غير متصلة / متصلة / تتداول / موقوفة / تحتاجك) ورصيدها؛
   - مفتاح تشغيل وإيقاف لكل منصة؛
   - زر "أغلق كل شيء على هذه المنصة"؛
   - زر ربط المفتاح أو تجديده؛
   - في الأعلى "تداول على الكل" و"أوقف الكل".
   الإيقاف والتشغيل لا يحتاجان GO LIVE من جديد.
9. يجيك بريد لكل منصة: المفتاح قرب ينتهي، السحب انفتح، المنصة واقفة ومعك مراكز عليها، تصفية، تراجع، وغيرها.
10. الصدق في السرعة:
    - من البيت كل منصة تبعد نحو 0.2 إلى 0.5 ثانية؛
    - لا توجد مراجحة أسعار بين المنصات، ولا تنفيذ ساقين في نفس اللحظة، ولا نقل فلوس بين المنصات (المفاتيح بلا سحب ولا تحويل).
11. الصدق في الربح:
    - فرق التكلفة بين المنصات صغير، تقديراً 0 إلى 2 نقطة أساس للصفقة؛
    - الفائدة الحقيقية: توزيع خطر المنصات، وأزواج إضافية، وأحجام أصغر، ومنصة بديلة إذا توقفت واحدة.
12. تصحيح مهم لما سجلناه سابقاً:
    - بحساب 200 دولار وحدودك الحالية، BTC لا يمكن تداوله على Binance ولا على Bybit، لأن أقل كمية تساوي نحو 81 دولاراً وسقف الصفقة 50 دولاراً؛
    - BTC ممكن على OKX (نحو 49 دولاراً)، وETH ممكن على الثلاث؛
    - لو تبي BTC على Binance يلزم نحو 330 دولاراً في تلك المنصة، ونحو 550 خلال أول 50 صفقة.
13. المنفّذ ذو الساقين يُبنى الآن. تستخدمه استراتيجية التمويل بين منصتين، واستراتيجية الدائم مقابل الربعي. لكنهما لا تتداولان إلا إذا نجحتا في المختبر مثل أي استراتيجية، وبـ 200 دولار ربح التمويل سنتات.
14. خطواتك لكل من Bybit وOKX:
    - تأكد أن العقود متاحة للمقيمين في السعودية، وأكمل التحقق من الهوية؛
    - في OKX اختر "وضع العقود" (Futures mode). حساب Bybit موحّد أصلاً؛
    - أنشئ المفتاح بصلاحية التداول فقط، بلا سحب ولا تحويل؛
    - اشحن نحو 200 USDT وانقله لحساب التداول؛
    - اضغط "ربط" في البوابة.
15. أسئلة، والافتراض المقترح يؤخذ إلا إذا قلت غير ذلك:
    - (أ) على Bybit وOKX نتداول العملات الرقمية فقط، بلا أسهم ولا سلع: نعم.
    - (ب) البرنامج يضبط وضع الحساب مرة واحدة وقت التفعيل والحساب فارغ (اتجاه واحد وهامش معزول): نعم.
    - (ج) إذا انفتح السحب في منصة واحدة، يتوقف الدخول الجديد في كل المنصات حتى تؤكد: نعم.
    - (د) نفس الحدود لكل منصة وللمجموع: نعم.
    - (هـ) عنوان IP ثابت من مزود الإنترنت: مستحسن جداً. بدونه ينتهي مفتاح Bybit كل 90 يوماً، ويُحذف مفتاح OKX إذا لم يُستخدم 14 يوماً، والبرنامج يذكّرك بالبريد.

=====================================================================================================
## 2. WHAT I CHECKED MYSELF (with evidence)
=====================================================================================================

| # | Check | Evidence | Consequence for the plan |
|---|---|---|---|
| K1 | ContractVenue has exactly USD_M and COIN_M. src holds 21 lines that compare against a member: 14 BINARY branches of the form `X if venue is ContractVenue.USD_M else Y` (or `is COIN_M`) in Binance-only code, 2 iterations (the only sites the architect counted), 3 in contract_family.py (replaced by the rule table) and 2 in risk_inputs.py (MV1). Appending a member would silently send BYBIT_LINEAR and OKX_SWAP to COIN-M hosts and paths. | REPO grep: adapters/binance/market_endpoints.py:253,287,292,297; parse_instrument_risk.py:180; parse_market_rest.py:248; admin/ctl/market_render_history.py:144; market_render_observe.py:348,435; marketdata/restmeter.py:95,103; sys/marketcheck/checks_hub.py:126, checks_listing.py:291, facts.py:336,340; trader_domain/contract_family.py:397,399,447; market_models.py:150; risk_inputs.py:302,339 | MV0 guards every one with `require_binance_segment` (fail closed). A new static test forbids new binary branches outside an allow-list (C1). |
| K2 | P4 R3 keys every lookup by a bare symbol: RiskInputs._one_per_symbol and its accessors, AccountState._one_of_each, position(). Also, _FAMILIES_OF_VENUE has no row for a new member, and `coin_m = venue is COIN_M` decides the contract-size and min-notional rules. | REPO src/trader_domain/risk_inputs.py:224-241, 300-307, 700-718, 1250-1285 | MV1 rekeys them by InstrumentKey before R4 builds on them. |
| K3 | P4 R3 is in its first gate run. The architect's "hand-off to the running R3 engineer" is too late. | REPO .cache/p4-impl/R3/gate-run1.log (00:36); .cache/linux-gate/P4-R3 (00:36) | MV0 and MV1 run as tasks between R3 and R4 (C2). |
| K4 | P5 cid = role3 + book + 2 digits + "-" + 26 base32 = 33 characters. The ownership regex has the dash. | REPO .cache/p5-design/PLAN.md:89-90, :786 | It is invalid on OKX: DOC okx-docs-v5-en.txt:10777 allows case-sensitive alphanumerics of at most 32 characters. One dash-free 32-character grammar is used on all three venues (C3). |
| K5 | The current tripwires let both Bybit and OKX through in parts. Tested with the exact regexes:<br>- bare hosts api.bybit.com, openapi.okx.com and www.okx.com escape _PROVIDER_HOST;<br>- "/v5/order/create" IS caught, but so are the READS "/v5/order/realtime" and "/v5/order/history";<br>- "/api/v5/trade/order", "/api/v5/trade/order-algo", "/v5/position/set-leverage", "/api/v5/account/set-leverage" and "/v5/asset/withdraw/create" are NOT caught;<br>- "order.create" (Bybit trade WS) is not caught;<br>- "/v5/private" and "/ws/v5/private" are caught. | REPO tests/architecture/rules/scope.py:154-156, :216-232; my run of those regexes | MV0 tightens the regexes. The Bybit recon-reads file needs exact grant rows for its order reads. |
| K6 | Minimum sizes. Binance: BTCUSDT min qty 0.001, MIN_NOTIONAL 50; ETHUSDT 0.001 and 20. Bybit: BTCUSDT minOrderQty 0.001, ETHUSDT 0.01, minNotionalValue 5. OKX: BTC-USDT-SWAP ctVal 0.01, minSz 0.01 (= 0.0001 BTC); ETH ctVal 0.1. | LIVE .cache/p4-design/binance-risk-mechanics/fapi_exchangeInfo.json; .cache/mv-design/bybit-v5/instruments_linear.json; .cache/venues/okx-evidence/instruments_swap.json | COMPUTED with P4 caps 0.25 (REPO p4 PLAN:1272-1273) and the BTC mark 81,220.95 (LIVE pi_BTCUSDT.json): at 200 USD per venue BTC is SIZE_BELOW_MINIMUM on Binance AND on Bybit (81.22 > 50 USD); OKX allows 0.0006 BTC = 48.73 USD. Readme :159 ("BTC and ETH tradeable at the exchange minimum") is wrong for BTC on two venues (C20). |
| K7 | Liquidity floor of 5,000,000 USD per 24 h (P4 AMENDMENT 1). Bybit: 115 of its 521 crypto plus innovation USDT perpetuals pass. OKX: 106 of its 286 crypto USDT swaps pass. For comparison, about 390 of Binance's 823 pass (readme :162). | COMPUTED from LIVE .cache/mv-design/bybit-v5/tickers_linear.json (2026-10-16) and .cache/mv-design/okx-v5/live/tickers_swap.json (2026-10-15), one snapshot each | Bybit and OKX add few liquid pairs. Their value is availability, size granularity and funding timing, not breadth. |
| K8 | Liquid coins that only Bybit or OKX lists are few, about 6 on Bybit (for example MNTUSDT) and about 3 on OKX (for example OKB). Bybit writes SHIB1000USDT where Binance writes 1000SHIBUSDT: a SUFFIX multiplier. Different tickers may also name one token (PUMPFUN, RAYDIUM). | COMPUTED: name match against the 924 Binance rows of .cache/t5_fapi_rows.json | The coin map grammar must accept prefix AND suffix multipliers. A name never decides alone: an alias check by price ratio and 1-minute return correlation blocks suspected duplicates (MV2, C16). |
| K9 | The OKX docs contradict themselves on isolated SWAP:<br>- the REST place-order text says "isolated is only applicable to spot margin isolated", and Futures mode lists only "Cross FUTURES/SWAP/OPTION: cross";<br>- the WebSocket place-order text lists "Isolated FUTURES/SWAP/OPTION: isolated";<br>- set-leverage scenario 10 covers SWAP isolated;<br>- the changelog has error 54025 for "perpetual futures ... in isolated margin mode" and 54005 for pre-market futures in isolated mode. | DOC saved copy .cache/mv-design/okx-v5/okx-docs-v5-en.txt:10773, :10896-10911, :15362-15372, :4640; okx-changelog-en.txt:6361, :8183 | Strong evidence that isolated SWAP works in Futures mode. It is settled by the first isolated order of the OKX drill. OKX stays disarmed until then (U-1). |
| K10 | Bybit set-margin-mode takes ISOLATED_MARGIN, REGULAR_MARGIN (cross, the default) or PORTFOLIO_MARGIN. The "Equity needs to be equal to or greater than 1000 USDC" text appears ONLY in the example error, and the page states no general switching requirement. GET /v5/account/info returns marginMode with the same three values. | DOC https://bybit-exchange.github.io/docs/v5/account/set-margin-mode and .../account/account-info (WebFetch today) | The risk designer's fear (isolated needs 1000 USDC) is most likely about portfolio margin. It is UNVERIFIED and settled by the activation write. On failure Bybit goes to BLOCKED_MODE and he is told; it never trades cross (Q7). |
| K11 | Official keyless announcement sources:<br>- Bybit GET /v5/announcements/index (locale, type, tag, page, limit; title, type.key, tags, url, dateTimestamp, publishTime);<br>- OKX GET /api/v5/support/announcements (public endpoint limited per IP, 5 requests per 2 s, pTime and businessPTime) plus announcement-types;<br>- Binance has none that is official. | DOC https://bybit-exchange.github.io/docs/v5/announcement (WebFetch today); okx-docs-v5-en.txt:53952-54050; REPO .cache/p10-design/PLAN.md:376-380 (K32) | MV13 builds the three-venue reader of readme :158 item 3. For Binance it uses official listing diffs (futures plus spot exchangeInfo), not an unofficial announcement API. |
| K12 | Readme :158 pulls the TWO-LEG order primitive "in the multi-venue design" and the cross-venue announcements reader into the current build. The risk designer kept carry "lab only, no primitive", and P10 K34 says "P5 has no two-leg primitive". | REPO docs/spec/readme-answers.md:158; .cache/p10-design/PLAN.md:387-388 | The user's later decision wins: MV15 and MV23 build the primitive. Strategies using it still pass the lab gates (C6). |
| K13 | The P17 plan already decided that the automatic drill runs "under nothing trades without the brains". It also says a key fingerprint change voids the lva_, secrets are typed only at the shell, and no portal page holds a secret input. | REPO .cache/p17-design/PLAN.md:1915, :1290, :659, :649, :1595 | Drill: brain consent wins (C5). The other three conflict with readme :156-157 and are amended (C12, C13). |
| K14 | Vault entry names ^[a-z][a-z0-9_]{1,40}$; key labels of 2-24 characters; KeyAlgorithm has ED25519 and RSA_2048; MIN_MASKED_BYTES = 8. | REPO src/trader/admin/vault/vault.py:25; keypairs.py:104-123; scrub.py:46 | key_bybit_private (RSA-2048) and the OKX HMAC entries fit with no format change. The 8-byte masking floor equals OKX's minimum passphrase length. |
| K15 | The gate accepts the label MV<n>. Its legs are tools plus pytest A and B; arm64 is a separate subcommand; the ledger is set-exact. | REPO scripts/linux_gate.py:1-60, :242 (_LABEL_RE) | Section 5.2. |
| K16 | OKX API answers carry "x-routed-to: TKY", the same region as Binance's origin. The cold RTT from the PC was 480 ms via Cloudflare JED. Bybit's origin is AWS Singapore (DOC faq). | LIVE .cache/mv-design/okx-v5/live/probe-log.json; bybit-v5 report | Router RTTs stay UNVERIFIED until LA-MV3 measures them. |
| K17 | Captured response sizes: Bybit linear tickers 678,136 bytes on the wire (912 rows); OKX SWAP tickers 149,406 bytes; OKX funding-rate?instId=ANY 367,213 bytes. | LIVE bybit-v5 probe_log; okx-v5/live | The REST scan tier is polled every 60 s by default, not every 1-2 s (C10, section 8). |
| K18 | No amendment for other venues exists yet. RULES-PRECEDENCE still says other exchanges are out of scope and "Binance futures only". P4 PLAN:1574 already carries a short MULTI-VENUE note. | REPO docs/spec/RULES-PRECEDENCE.md:49, :53; .cache/p4-design/PLAN.md:1574 | LA-MV5 adds the amendment lines. |
| K19 | The brain pack symbol grammar is ^[A-Z0-9]{2,32}$, and SymbolFacts carries venue: ContractVenue. Its B2 gate has run. | REPO C:/Users/NSDAA/CRYPTO-brain/src/trader_domain/brain_pack.py:83, :421; .cache/linux-gate/BR-B2 there | Dash-free reference symbols keep B2 unchanged. Appending ContractVenue members (MV0) reaches the brain worktree at MERGE-A, and its tests do not iterate the enum (UNVERIFIED; checked at MERGE-A). |

=====================================================================================================
## 3. CONFLICTS AND HOW THEY ARE RESOLVED
=====================================================================================================

Rule: the existing designs win, unless a later decision of the user says otherwise. Each line names the winner.

C1. Vocabulary.
- Architect: extend ContractVenue (the listing segment) with BYBIT_LINEAR and OKX_SWAP, and add VenueId.
- Risk designer: keep ContractVenue Binance-only, and add ExchangeId, VenueSegment and VenueKey, because market_endpoints.py:253 would misroute.
- WINNER: the architect's shape. ContractVenue is already threaded through:
  - the P4 L0 types (PoolBalance, HeldPosition, WorkingEntry, ReservationView, ApprovedOrderIntent);
  - the Phase 3 ContractRecord, MarketView and state store, which the venue hubs reuse;
  - the brain pack (K19).
  A parallel enum would duplicate all of that.
- The risk designer's concern is real and wider than either report said (K1: 14 binary branches). MV0 guards each site, and a static test keeps it so.
- "VenueKey" in the risk report equals the segment, because venue_of(segment) is total.

C2. When P4 gets the venue key.
- Architect: hand-off to the running R3 engineer.
- Risk designer: inside chunk A or B.
- R3 is already gating (K3), so neither works as stated.
- RESOLUTION: MV0 and MV1 run as their own tasks between P4 R3 and P4 R4. The lead stops P4 chunk A at the R3 boundary and resumes it after MV1.
- If chunk A has already passed R4, MV1 also rekeys whatever R4..R7 files exist. The cost grows, but nothing is persisted yet.

C3. Client order id.
- Architect: one 32-character dash-free grammar for all venues.
- Portal and risk designers: a per-venue encoding.
- WINNER: one grammar, because P5 is not coded yet. One encoder means one ownership regex and no per-venue bijection bugs.
- It is valid on Binance (DOC regex ^[\.A-Z\:/a-z0-9_-]{1,36}$), on Bybit (36 characters of [A-Za-z0-9_-]) and on OKX (32 alphanumerics).
- This amends P5 C-01 (P5 AMENDMENT 4).

C4. Account and position modes.
- Architect: never write them; use the account's mode or refuse.
- Bybit, risk and portal designers: write once while flat.
- Existing P5 U10: never write (Binance).
- WINNER for Bybit and OKX: readme :156 (his only act is connecting the key). The program writes ONCE, at activation, after the live lock is open, only while that account is flat with zero open orders. It is audited and read back:
  - Bybit: one-way (switch-mode 0 for USDT) and margin mode ISOLATED_MARGIN;
  - OKX: posMode net_mode and ctIsoMode automatic.
- The account level is never written (OKX acctLv 2, the Bybit unified account): the first OKX switch must be made on the Web or App anyway (DOC L2229).
- Binance keeps U10 unchanged. Question Q6.

C5. Who authorises the drill entry.
- Risk designer: his connect press plus GO LIVE.
- Portal designer: a brain DRILL consent.
- WINNER: brain consent. The existing P17 AMENDMENT 1 (REPO :1915) already put the automatic drill "under nothing trades without the brains", and readme :151 lists exactly two exceptions. The drill is not one of them.

C6. Two-leg trades.
- Risk designer and P10 K34: lab or SIMULATION only, because no primitive exists.
- WINNER: readme :158, which is later. The primitive is built now: MV15 adds the risk side and MV23 the executor.
- SL-C2 (perpetual against quarterly) and SL-C7 (cross-venue carry) stay Strategy Lab candidates and trade only after passing LE12 and P12 gates like any lineage.

C7. Per-venue sub-limits.
- Architect: new risk.limits.venue.<v>.* keys.
- Risk designer: the same fractions applied per venue.
- WINNER: the same fractions per venue, plus the aggregate layer. This avoids duplicate knobs that drift from the global ones (Q8).

C8. A second bet on the same coin.
- Architect: reject only an OPPOSITE bet on another venue.
- Risk designer: reject ANY second position, working entry or reservation in that coin on another venue; an ADD routes to the holding venue.
- WINNER: the stricter rule, RISK.UNDERLYING_HELD_ON_OTHER_VENUE. It makes "two longs on BTC on two venues are one bet" structural.

C9. Where the route decision is journaled.
- Architect: an fsync BEFORE the intent.
- Risk designer: inside the P5 tx1 RESERVE transaction.
- WINNER: the existing P10 law L-1 (exactly 2 fsyncs from trigger to dispatch). The RouteRecord goes inside tx1.

C10. Venue market data.
- Architect: a hub in core, REST tickers every 1-2 s.
- Risk designer: a separate keyless process.
- Bybit designer: subscribe to all 798 symbols.
- RESOLUTION:
  - The watch and routing set (at most 40 per venue) runs in core with conflation: tickers at 100 ms, plus depth for at most 10 armed or held symbols.
  - The REST all-tickers scan tier runs every 60 s (K17: 678 KB per Bybit call).
  - Full-universe WebSockets are not used.
  - The scan poller is a component that the P10 OP8 scout process can host later (MV26) without code change.

C11. State names.
- Three reports gave three state machines.
- RESOLUTION: ONE L0 VenueState machine (MV3), plus a pure projection card_state onto his five words of readme :157, plus NOT_BUILT.

C12. Authorization records.
- Names proposed: vva_, vac_ and vau_.
- WINNER: vau_ (VenueAuthorization). SYSTEM mints it after the venue's gates pass; its origin is his connect act on a paired device.
- The lva_ becomes GLOBAL consent. This amends P5 E16 and P5 AMENDMENT 3 "a key change voids the lva_" (REPO p5 PLAN:2027) and P17 FN16 (REPO :1290).
- A renewal done through the portal re-mints only that venue's vau_. Readme :157 ("never needs GO LIVE again") wins.

C13. Secrets.
- Existing laws:
  - secrets typed only at the shell (P17 :659);
  - no secret input on any portal page (P17 :1595);
  - no credential verb (P5 :605-607).
- WINNER: readme :156-157 (connect and renew from the portal).
- RESOLUTION: a SEALED intake. The browser encrypts to a one-time core key, and the portal relays ciphertext only.
- "No plaintext-credential verb" stays a law. The shell path remains as the fallback.

C14. Bybit key lifetime.
- The architect said "3 months"; the Bybit designer said 90 days (DOC faq).
- The program READS expiredAt and deadlineDay and never assumes a number.

C15. Bybit isolated margin and 1000 USDC: settled by K10 as above.

C16. Coin map grammar.
- Architect: a prefix-only grammar.
- K8 shows suffix forms. RESOLUTION: prefix and suffix, plus an alias check; a conflict blocks entries.

C17. Coins listed only on Bybit or OKX.
- Architect: tradable when the coin map is clean.
- Risk designer: scan them later, after measurement.
- WINNER: readme :158 (build everything now). MV26 builds the scan. Such coins are tradable only with a clean coin map, enough history for the P4 statistics, and the liquidity limits. K8 shows they are few.

C18. Routing tie-break.
- RESOLUTION:
  1. A hysteresis of 2 bps in favour of the venue that holds the coin. It is moot for entries because of C8 and matters only for the fallback.
  2. Then the fixed order BINANCE > BYBIT > OKX.
  3. Exact ties: the lower measured ack latency, then the fixed order.

C19. Fallback.
- Architect: "one venue per decision". Risk designer: one fallback.
- They are compatible. Exactly ONE dispatch per fire; at most one re-route BEFORE dispatch, and only after a VENUE-layer rejection.

C20. Readme :159 says "BTC and ETH tradeable at the exchange minimum" at 200 USD.
- The facts win (K6). LA-MV5 adds a correction note, and Q19 tells him.

C21. Announcements.
- P10 K32: SL-C4 is SPEC only until a spot read adapter exists.
- WINNER: readme :158 item 3. Keyless official reads of all three venues' listing information and announcements. No spot ORDER path ever exists.

C22. Lanes.
- Architect: worktree Lanes V and W.
- This run: one engineer after another on one tree.
- RESOLUTION: the default is sequential on the main tree. Tasks marked "worktree-eligible" touch new files only, and the lead MAY run them in a worktree seeded with a byte-identical copy of the main tree's state.

C23. RULES-PRECEDENCE :49 and :53 say "Binance futures only" and "other exchanges out of scope".
- WINNER: readme :156. LA-MV5 adds the amendment.
- Price arbitrage across exchanges stays NOT adopted.

C24. The OKX dead-man switch (cancel-all-after) exists, and Bybit's DCP is for institutions only.
- WINNER: the existing P5 U9, dead-man OFF on every venue.
- OKX cancel-all-after is never wired, because whether it cancels algo stops is UNVERIFIED.

C25. Readme :135, "the portal shows only his real Binance account".
- WINNER: readme :157, which is later and has a card with a balance per exchange. Widened to "his real accounts on every connected venue"; nothing simulated is ever shown.

C26. Withdrawal permission found ON at one venue.
- Risk designer: that venue HALTED only.
- Portal designer: pause entries everywhere.
- RESOLUTION, Q14 with the stricter default: new entries pause on ALL venues, because it is an account-takeover signal. Protection continues everywhere. That venue is HUMAN-only. The others resume on his one tap "the other exchanges are fine".

C27. The REST scan cadence. The architect said 1-2 s; the default here is 60 s (K17, section 8).
- The watch set gets WebSocket tickers, so the 60 s cadence only governs eligibility, 24 h volume, funding and the coin-map checks.

=====================================================================================================
## 4. ARCHITECTURE SUMMARY
=====================================================================================================

### 4.1 Identity

- VenueId (StrEnum, appended only): BINANCE, BYBIT, OKX.
  - It is the ACCOUNT identity: one key, one wallet, one reconciliation, one clock estimator, one rate-pool family, one kill or pause state and one NAV ledger.
- ContractVenue is the LISTING SEGMENT (one host family of one venue): USD_M, COIN_M, BYBIT_LINEAR, OKX_SWAP. The tables are total:
  - venue_of: USD_M and COIN_M go to BINANCE, BYBIT_LINEAR to BYBIT, OKX_SWAP to OKX;
  - SEGMENTS_OF is its inverse;
  - BINANCE_SEGMENTS = (USD_M, COIN_M).
- InstrumentKey(segment, symbol) is frozen. Its text form is "BYBIT_LINEAR:BTCUSDT". It is the only key of any per-instrument fact, in L0 and in the Store.
- QuantityUnit per segment:
  - USD_M and BYBIT_LINEAR: BASE;
  - COIN_M: CONTRACT_INVERSE (contract_size USD per contract);
  - OKX_SWAP: CONTRACT_LINEAR, with contract_value = ctVal x ctMult coin per contract (LIVE: ctMult 1 on all 489).
- CoinKey: the underlying coin, ^[A-Z0-9]{1,20}$. Sources:
  - Binance baseAsset;
  - Bybit baseCoin, with any multiplier stripped;
  - OKX ctValCcy.
- Reference instrument per coin:
  - the Binance USD-M USDT perpetual if listed;
  - else Bybit;
  - else OKX, written "<COIN>USDT".
  Its symbol (dash-free, ^[A-Z0-9]{2,32}$) is what brains, plans, armings, authority scopes and the portal's coin rows use. OKX instIds never reach a prompt.
- MarginModel: BINANCE_USDM, BINANCE_COINM, BYBIT_LINEAR, OKX_SWAP (for liquidation, cost and funding math).

### 4.2 Packages and files

L0 (src/trader_domain; pure, no I/O, Decimal with Fraction oracles in tests):

| File | Content | Task |
|---|---|---|
| venues.py | VenueId, segment tables, InstrumentKey, QuantityUnit, CoinKey, MarginModel, CredentialKind, VenueDescriptor, require_binance_segment | MV0 |
| contract_family.py (edit) | segments appended; per-segment rule table; contract_value; unit-aware notional and coin_value | MV0 |
| risk_inputs.py, risk_intent.py, risk_codes.py (edit) | InstrumentKey keying, per-venue accounts and facts, VenueAuthorization, segment and reference symbol in intents, new codes | MV1 |
| coin_map.py | CoinMap, multiplier grammar, confirmation, alias check, reference resolution, unit translation | MV2 |
| venue_keys.py | KeyPermissions and AccountModes verdicts, with truth tables for the three venues | MV2 |
| venue_state.py | VenueState machine and actor matrix | MV3 |
| venue_status.py | card_state, CardView, VENUE_LINKS | MV3 |
| venue_routing.py | VenueCandidate, CostBreakdown, choose_venue, reanchor_levels, RouteRecord, NoRoute | MV4 |
| ws_book.py | BybitBookSync, OkxBookSync producing the shared BookView | MV6 |
| venue_liquidation.py | Bybit and OKX isolated formulas (the R4 MarginModel rows) | P4 R4 via AMENDMENT 5 |
| risk_aggregate.py | aggregate layer, one-bet rule, scoped trips, NavLedger flows across venues | MV14 |
| two_leg.py | TwoLegIntent, legging-risk arithmetic, coupled-exit rules | MV15 |
| announcements.py | VenueEvent model, merge and dedupe | MV13 |
| venue_profile.py | VenueProfile (fees source, funding interval source, unit, liquidation model, capabilities, bands) | MV20 |

Application layer:

| Package / file | Content | Task |
|---|---|---|
| trader/adapters/base/transport/request_signer.py, hmac_key.py; scrub.py, stream_seam.py (edit) | HttpRequestSigner Protocol, HmacSha256Key, header redaction, ControlDialect and PING, the Bybit and OKX public routes | MV5 |
| trader/adapters/bybit/ | settings, endpoints, budget, signing, outcomes, parse_instruments, parse_market, market_client, stream_catalog, stream_codec, key_reads, announcements | MV7, MV9, MV13 |
| trader/adapters/bybit/ (Phase 5 era) | trade_endpoints, trade_face, recon_reads, user_stream, parse_trade, mode_setup, license row | MV17, MV19, MV22 |
| trader/adapters/okx/ | the same shape as bybit | MV8, MV10, MV13, MV18, MV19, MV22 |
| trader/adapters/binance/ (edit) | guards (MV0); listing-diff and spot exchangeInfo read for announcements (MV13) | MV0, MV13 |
| trader/marketdata/venue/ | LinearVenueHub (session, state, scan poller, verdicts), VenueMarkets | MV12 |
| trader/sys/venues/ | VenueRegistry, VenueSupervisor (state runtime, polls, countdown, keepalive, mode setup, vau_ minting) | MV21, MV22 |
| trader/admin/vault/intake.py | sealed envelope intake (the only new SCOPE-CRED grant) | MV22 |
| trader/intel/route.py | routing glue at FIRE, VenueCandidate assembly, precomputed scores | MV25 |
| Phase 5 execution package (P5 names) | two-leg coordinator; per-venue recon and start sequence wiring | MV21, MV23 |
| trader/dash pages, static/js/seal.mjs | Exchanges page and connect wizard | MV28 |
| tests/contract/venue/ | FakeBybit and FakeOKX wire truth models, fidelity rows | MV11, MV16 |

### 4.3 What runs where (router CCR2116, trader-vps container unless said)

- Core (one process, uid 1001):
  - the Binance hub (unchanged);
  - two LinearVenueHub instances for the watch set;
  - the REST scan pollers (one request a minute per venue);
  - the RiskEngine with the aggregate layer;
  - routing at FIRE;
  - the ExecEngine with one RateGovernor, Recon, clock estimator and private stream per venue;
  - the VenueSupervisor;
  - the sealed intake;
  - the announcement reader.
- Scout (P10 OP8, keyless, separate uid): later also hosts the venue scan pollers for coins listed only on Bybit or OKX (MV26).
- Portal (uid 1002): the Exchanges page. It relays sealed ciphertext only.
- trader-brain container: no key ever. The egress block is extended to the Bybit and OKX hosts (LA-MV2).
- Nothing new runs off the router. A Tokyo or Singapore server stays his later choice (readme :145).

### 4.4 Risk Engine across venues (binds P4 chunk B through AMENDMENT 5, and MV14)

ONE BOOK VIEW. Exposure is summed per CoinKey over all venues in USD notional (USDT valued at 1).

Two layers for every risk-increasing intent on venue v. The approved quantity is the minimum over both. LimitUse and RiskVerdict gain binding_scope {VENUE, AGGREGATE}.

VENUE layer:
- the P4 engine as designed, applied to venue v's account;
- E = E_v = equity_for_sizing over that venue's pools;
- that venue's positions, entries and reservations (his manual and foreign rows included);
- every P4 cap, the AMENDMENT 1 liquidity limits on THIS venue's 24 h quote volume, spread, depth and listing age, and the leverage and liquidation requirement on THIS venue's tiers.
- With only Binance connected it is byte-identical to P4.

AGGREGATE layer, over the union by CoinKey, cluster, sector and family:
- (a) the same P4 portfolio caps on E_agg = Σ E_v of fresh venues;
- (b) the one-bet rule (C8);
- (c) the manual lock on the coin across venues (Q11);
- (d) the FAST budget of readme :150 counted across venues (at most 2 fast positions; the 0.5% daily fast loss);
- (e) the aggregate and global trips below.

Stale-venue rule MV-0: a venue whose reconciled snapshot is older than recon.account_max_age_ms (10,000 ms, P4), or whose state is UNKNOWN:
- contributes 0 to E_agg;
- still counts its exposure in full, at the last reconciled quantities and the freshest public mark;
- uses r_i = |N| x s_i / E when its stop is unverifiable.
Unknown can only shrink approvals.

Honest statement (DERIVED, for the lead, never to oversell): with equal fractions, every additive or subadditive aggregate cap and every aggregate loss fraction is implied by the venue layer when all venues are fresh. The aggregate layer binds only through:
- stale venues;
- the one-bet rule;
- the manual lock;
- the FAST counts;
- the escalation rule.
It is still built and tested, because that is where GLOBAL stops live. Property MVP-7 pins the identity "aggregate usage = Σ venue usage when all are fresh".

Sizing:
- risk per trade = 0.5% x E_v of the venue that pays;
- margin cannot move between venues;
- "full available balance" (readme :159) = E_v;
- the ladder fraction is 1.0 below 1,000 USD per account.
- Rejected alternative: sizing on E_agg. It would put 1.5% of a 200 USD venue at risk per trade.

NAV ledger per scope (each venue, plus AGGREGATE): units U, NAV = E_mark / U, HWM_NAV, day-start NAV, reference capital R.
- A flow F (deposit, withdrawal, venue activation, venue removal) changes U by F / NAV and R by F, and never changes NAV, drawdown or R − E.
- COMPUTED example: 600 USD falls to 570 (NAV 19/20, drawdown 1/20). A 200 USD venue is then connected: NAV stays 19/20 and the drawdown stays 1/20.

Trip scopes (P4 AMENDMENT 4 actors unchanged; Trip.scope ∈ {VENUE(v), AGGREGATE, GLOBAL}):

| Trip | Scope | Effect | Resume |
|---|---|---|---|
| daily loss 1 − NAV/NAV_daystart ≥ 0.02 | venue v / aggregate | entries on v / everywhere | automatic at 00:00 UTC |
| drawdown 1 − NAV/HWM ≥ 0.10 | v / aggregate | FLATTEN v / all | SYSTEM after 48 h, HWM rebased |
| ESCALATION (new, tightening): 2 venue drawdown trips within 604,800 s | all | becomes an aggregate drawdown | as aggregate drawdown |
| total loss E_mark ≤ 0.70 R | v / aggregate | FLATTEN v (HALTED) / all | HUMAN (per venue / global) |
| loss velocity, consecutive losses | v on its trades / aggregate on all | entries | SYSTEM after 24 h |
| CONTAGION (new, tightening) | the other venues | any venue loss trip applies m_resume 0.5 there for 5 closed trades | automatic |
| data outage of a venue's own feed | v | entries on v | SYSTEM after 15 min clean |
| data outage of the signal data (Binance hub) | plans triggered on Binance data, every venue | entries | SYSTEM after 15 min clean |
| exchange fault, connectivity kind | v | entries on v | SYSTEM after 15 min clean plus clean recon |
| liquidation of our position, unexplained mismatch, durability violation | v | entries on v, HALTED | HUMAN for v |
| withdraw or transfer permission ON, WITHDRAW event, key or account change not made through the portal | v, plus the C26 pause on the others | HALTED v; entries paused everywhere | HUMAN |
| AI fault (no brain), ENGINE_FAULT, STOP LIVE | global | as P4 and P5 | as P4 and P5 |
| his per-venue switch OFF | v | entries on v; positions kept protected and managed | HUMAN |

- The day key comes from one exchange-corrected clock: Binance's while usable, else Bybit's, else OKX's; never the host clock (P4 D-24).
- Estimated equity of a stale venue may set entry latches, but never FLATTEN or a total-loss trip (property MVP-4).

Liquidation estimates (ESTIMATE until P5 compares them with the venue's own liqPrice / liqPx within 0.5% after every fill, P5 H5-07). EP = entry price, Q = position size, L = leverage, f = taker fee, n = contracts:

- Bybit isolated (DOC help centre, bybit.kz mirror):
  - Long LP = [EP·Q − EP·Q/L − Extra/(1−f) − MMded] / [Q − Q·MMR];
  - Short LP = [EP·Q + EP·Q/L + Extra/(1+f) + MMded] / [Q + Q·MMR];
  - tiers from /v5/market/risk-limit, notional basis.
- OKX isolated (DOC help "futures-pnl-calculation-rules"):
  - Long = (margin − ctVal·n·avgPx) / (ctVal·n·(mmr + f − 1));
  - Short = (margin + ctVal·n·avgPx) / (ctVal·n·(mmr + f + 1));
  - tiers from /api/v5/public/position-tiers, QUANTITY basis in contracts, with no maintenance deduction.
- Until those comparisons pass, the per-family leverage cap stays 5x and the conservative stress loss decides.

### 4.5 Routing a brain decision (MV4 L0, MV25 glue)

- Brains decide WHAT and WHEN on a COIN (the reference symbol). Code decides WHERE. The router never creates an intent.
- Triggers evaluate on the signal venue's data: Binance for every coin it lists (P10 OP11 unchanged); the coin's own venue otherwise.
- At FIRE, between OP11 step 1 (journal TRIGGERED) and step 2 (intent_of_plan):
  - choose_venue(candidates) returns a RouteDecision or NoRoute(reasons per venue);
  - intent_of_plan builds a venue-specific TradeIntent with the segment, the venue symbol and re-anchored levels;
  - RiskGate evaluates ONCE.

Eligibility (fail closed; each failure is a MissedLedger reason NO_ROUTE(venue, code)):
- E1: venue ACTIVE; his switch ON; lva_ and vau_ valid.
- E2: instrument MATCHED in the coin map, TRADING, not pre-listing, outside any delivery cutoff.
- E3: fresh prices:
  - top of book no older than exec.entry.max_touch_age_ms (250, P10 OP3);
  - depth no older than data.max_age_ms.partial_depth (1000);
  - dislocation |mid_v/mid_sig − 1| ≤ route.max_cross_venue_dev_bps (30), else RISK.ROUTE_DISLOCATED.
- E4: the P4 AMENDMENT 1 liquidity limits pass on this venue (evaluated by the caller with P4's own functions; never re-implemented).
- E5: the venue minimum fits min(q_risk_v, q_notional_cap_v).
- E6: the liquidation requirement holds with this venue's tiers. A missing tier table means not eligible on LIVE.
- E7: the venue's EXEC rate lane has room for entry, stop and TP, and the PROTECT reserve is untouched.
- E8: the plan or arming exclude_venues allows the venue, and so does the manual lock.
- E9: the one-bet rule. For an ADD, only the holding venue; for an ENTER while the coin is held elsewhere, nothing is eligible.
- E10, FAST plans only: the venue's measured ack latency p90 ≤ route.fast.max_ack_ms (600).

Cost in bps of the planned notional (Decimal):
- C_v = fee_in + fee_out + 2·half_spread + impact_in + impact_out + funding_paid(H) + premium + latency;
- fees are his real tier, read from Binance /fapi/v1/commissionRate, Bybit /v5/account/fee-rate and OKX /api/v5/account/trade-fee (the OKX sign is UNVERIFIED and checked against the first fill);
- funding_paid is the sum over the venue's own funding times in the planned hold (intervals come from data: Bybit fundingInterval in minutes; OKX nextFundingTime − fundingTime; Binance fundingInfo). Receipts count 0;
- premium = max(0, side·(P_v/P_sig − 1)), never a credit;
- latency (FAST only) = z·σ60·sqrt(lat_p50/60 s).

Choice:
- the minimum cost;
- the C18 tie rules;
- at most one fallback after a VENUE-layer rejection (never after an aggregate, validity or authority rejection);
- exactly one dispatch.

Re-anchoring:
- the stop and targets keep their RELATIVE distance from the venue's own touch at fire;
- they are rounded toward the entry on the venue tick;
- price checks use the venue's own mark, top and tick.

Speed:
- scores of armed coins are precomputed every 1 s;
- at FIRE only a lookup plus the chosen venue's freshness check runs (part of the < 1 ms p99 local budget of readme :150).

The RouteRecord (every cost component, the eligibility codes, the choice, the runner-up) is written inside tx1, so no extra fsync is added.

Honest expectation: at entry-tier fees (taker 5.0 / 5.5 / 5.0 bps for Binance, Bybit and OKX) the routing gain is about 0-2 bps a trade (ESTIMATE). The real value comes from:
- minimum sizes (BTC on OKX);
- funding timing;
- altcoin spreads and depth;
- availability.

### 4.6 Keys, intake, venue state, authorization and licence

Key types:
- Binance: Ed25519, generated in core. This is the existing L9 path, and the portal reuses it.
- Bybit: a self-generated RSA-2048 key (DOC v5/guide: only the public key goes to Bybit). Signing is PKCS#1 v1.5, SHA-256, base64, as RsaSigningKey already does (REPO signing.py:187-233). The fallback is a system HMAC key through the sealed form.
- OKX: HMAC with key, secret and passphrase, which is the only kind OKX offers (DOC L1796). It goes through the sealed form.

Vault entries:
- key_binance_private and key_binance_meta;
- key_bybit_private and key_bybit_meta (or hmac_bybit_secret);
- venue_okx_api_key, venue_okx_secret and venue_okx_passphrase.
- Pending entries carry the suffix _next. Activation is ONE vault batch under the flock (needs LX L6 batch mutation, LA-MV4).
- Meta records hold no secret: the credential kind, the masked key id, the fingerprint, creation time and the audit id.

Sealed intake:
- WebCrypto ECDH P-256, HKDF-SHA256 (salt = intake id; info "trader-venue-key-v1|<venue>|<purpose>") and AES-256-GCM;
- the AAD binds {v, intake_id, venue, purpose}; the envelope is at most 8 KiB;
- core marks the session CONSUMED before decrypting, so there is no oracle; TTL 600 s; single use; bound to the paired device;
- values are validated without echo, registered with the masker, wiped, and stored as _next.
- Honest limit: this defends against portal logs and passive compromise, not against an ACTIVE portal compromise serving altered JavaScript (T-MV-03). The fallback is the root wrapper `trader-vault venue connect <venue>` at RouterOS /container/shell.

VenueState (L0, core is the only writer):
- main path: CODE_LOCKED → NOT_CONNECTED → KEY_PENDING → CHECKING → READY → DRILL → ACTIVE;
- side states:
  - PAUSED (his switch);
  - ENTRY_BLOCKED (automatic gates and latches);
  - UNKNOWN (reads failing: equity 0, protection on);
  - BLOCKED_MODE (clears itself before ACTIVE when his fix passes; HUMAN after);
  - BLOCKED_PERMISSION (HUMAN);
  - KEY_INVALID;
  - HALTED (HUMAN);
  - DISCONNECTED.
- KEY_EXPIRING is a flag with a countdown, not a state.
- card_state maps the state onto his words: غير متصلة / متصلة / تتداول / موقوفة / تحتاجك, plus قيد البناء for CODE_LOCKED.

Authorization:
- lva_ = the one global GO LIVE consent. It binds the package hash, the limit-set hash and the press.
- vau_ = per venue, SYSTEM-minted after A1-A9 (MV22 builds it, MV29 adds the drill A9). It binds the lva_ id, venue, account fingerprint, key fingerprint, signing algorithm, limit-set hash and drill evidence hash.
- LiveGate requires both.
- A renewal through the portal re-mints the vau_ with no new drill, unless the account or the algorithm changed.

Licence:
- VenueLicence(v) is minted only in trader/adapters/base/license.py from phase_gate.live_lock_open (phases 1-19) AND that venue's verifier row (MV-V-BN, MV-V-BY, MV-V-OK).
- Without it, that venue's write_targets are empty and every write is NOT_SENT ("VENUE_LOCKED") before any I/O.
- The card shows قيد البناء while the row is absent.

### 4.7 Two-leg primitive (readme :158 item 1)

- TwoLegIntent: one trade_ref and two legs {segment, symbol, side, qty_coin}, either on the same venue (SL-C2) or on two venues (SL-C7).
- Authority: plan kind TWO_LEG covering both legs. "Nothing trades without the brains" holds for both legs.
- Risk:
  - each leg passes BOTH layers as an independent directional position (no hedge credit; legs count gross, P4 AMENDMENT 2);
  - the legging exposure, Q·P·(4·σ1s over two_leg.leg_timeout_ms + the unwind slippage cap), must fit the first leg's per-trade risk;
  - each leg runs at most two_leg.max_leverage (2), with a liquidation distance of at least max(P4 requirement, 0.40);
  - the exception to C8 holds only within one TwoLegIntent.
- Execution (MV23):
  - the thinner venue's leg goes first as a capped IOC;
  - the second leg follows for exactly the filled quantity within two_leg.leg_timeout_ms (2000);
  - any shortfall is unwound at once (role lgu, reduce-only, SYSTEM; it never waits for a brain);
  - each leg has its own exchange-side stop on its venue's mark;
  - if either leg stops, is liquidated or ADL'd, or is closed, the other leg closes at once;
  - divergence |P_L/P_S − 1| ≥ two_leg.max_divergence (0.01) closes both;
  - if one venue goes UNKNOWN, the healthy leg is held up to two_leg.unknown_hold_s (900), then he is alerted;
  - a margin ratio below 2x the venue's maintenance closes both;
  - a funding interval or cap change triggers a re-evaluation at the next funding time.
- Honest:
  - margin is ring-fenced per venue and the bot cannot transfer funds, so a squeeze can liquidate one leg while the other profits on another account;
  - at 50 USD per leg the carry earns cents. COMPUTED by the risk designer: about 0.59 USD gross against 0.10 USD of fees for 13 bps per 8 h over 72 h.

### 4.8 Announcements and listings reader (readme :158 item 3)

Keyless, read-only. One VenueEvent feed: venue, coin (via the coin map), type, title, publication time, URL as text.

Sources:
- Bybit GET /v5/announcements/index (K11);
- OKX GET /api/v5/support/announcements (public, by IP, 5 requests per 2 s);
- the instrument-list diffs of every segment of all three venues;
- the spot exchangeInfo of all three venues (listing information only).

Rules:
- an event on any venue is shown to the brains for that coin on every venue (SL-C4 becomes cross-venue);
- no spot order path exists or may exist (a static test);
- URLs are data and are never fetched by an AI or the program.

### 4.9 Interfaces consumed

| From | Interface | Used by |
|---|---|---|
| Phase 3 | HttpTransport, HttpRequest with Secret headers, transport factory, TLS; StreamTransport, StreamSession, StreamTarget, ControlRateLimiter, DecodedFrame; MarketView, Waiter, MarketEventSink; BookTopView, BookView, DepthBand, WalkResult; MarketStateStore, MarketViewImpl, publisher, candle_store, clock_sync (reuse candidates); ClockOffsetEstimator; OutcomeClass; ContractRecord | MV5-MV12 |
| Phase 4 | RiskGate.evaluate; RiskInputs and its parts; InstrumentRiskSpec; BracketTable (NOTIONAL and QUANTITY bases); the AMENDMENT 1 liquidity functions; liquidation_price, choose_leverage, cost_to_open, funding_estimate (MarginModel rows); AuthorityScope.covers; ReservationLedger (H-1, risk_reservations.py); risk codes | MV1, MV4, MV14, MV15, MV25 |
| Phase 5 | VenueReads, VenueWrites, VenueEvents; VenueCapabilities; DispatchToken; write_targets and the licence; RateGovernor; the recon model; the start sequence; VenueCore, SimExchange, PaperVenue; ExecEngine tx1; LiveGate, lva_; AdminApi | MV16-MV24 |
| Brain | brain_pack SymbolFacts and the pack builder (B8); the plan and arming schemas (authority, exclude_venues); the charter (B8); egress (B10); a DRILL consent template | MV2, MV13, MV25, MV29 |
| P10 | the TriggerEngine fire path (OP11); PreparedEntries and FastLane (OP13); MissedLedger (OP14); the scout process (OP8); the G8 cost gate | MV25, MV26 |
| P12 and LE | BT-5/BT-6 import; BT-9 cost and latency models; BT-10 LabVenue; BT-12 runner; BT-16 cross-venue confirmation; LE L8 COST_MODEL, L7 throttles, TrainingExample; LE12 promotion | MV27 |
| LX | L6 file vault (batch mutation); L8 core.sock and the service; L9 wrappers and the egress allow-list; L10 release bundles; L12 early portal | MV12, MV21, MV22, MV28 |
| P17 | FN4 GO LIVE page; FN12 notifier; FN13 system pages; FN16 key gate; FN22 threat table; FN28 dead-man view; FN29 drill kit; FN34 wizard; FN35 rehearsal | MV28, MV29 |

### 4.10 Interfaces handed to later phases

- VenueMarkets = Mapping[VenueId, MarketView] plus reference resolution. Used by P4 R11, P10 OP9/OP11/OP13, brain B8 and the portal.
- VenueRegistry = Mapping[VenueId, VenueBundle(market, reads, writes, events, permissions, clock, rate, capabilities, state)]. Used by engines through ports only.
- CoinMap and reference symbols (all layers); choose_venue and RouteRecord (P10, the portal's "why this venue", LE L8).
- VenueProfile (P5 E10/E15 VenueCore, PaperVenue; P12 BT-10 LabVenue).
- KeyPermissions and AccountModes verdicts (FN16, MV22); VenueState and card_state (FN4, MV28); vau_ (LiveGate).
- The VenueEvent feed (brain pack, OP9 candidates, SL-C4).
- TwoLegIntent and the two-leg coordinator (P10 OP12 lineages SL-C2 and SL-C7, P12 backtests, LE12).
- Per-venue latency, slippage and fee ledgers (BT-19 fill calibration per venue, LE L8).

### 4.11 Hand-offs and amendments the lead appends now (LA-MV4; minutes each; no gate)

**P4 AMENDMENT 5 (binds R4-R14, H1-H4).** "ONE RISK ENGINE OVER THREE VENUES (readme :156-159; .cache/mv-design/PLAN.md 4.4, MV0, MV1, MV14)":
- MV0 and MV1 run between R3 and R4. From R4 on, nothing is keyed by a bare symbol.
- Every R4-R11 function that reads equity, positions, pools, reservations or the risk state takes a RiskScope (VENUE(v) or AGGREGATE) and its inputs explicitly. There is no module-level singleton state. The venue layer is the P4 design applied to one venue's account with E = E_v.
- R4:
  - liquidation_price, cost_to_open and funding_estimate take a MarginModel;
  - R4 implements the Binance rows as planned and the Bybit and OKX rows of 4.4, marked ESTIMATE;
  - CONTRACT_LINEAR notional = qty x contract_value x price;
  - the funding interval always comes from data, never a constant 8 h.
- R5: statistics per CoinKey from the reference instrument's bars. A venue-only coin uses its own venue's bars, and fewer than 720 complete 1 h bars gives STATS_UNAVAILABLE.
- R7: metrics are pure functions over a set of venues with a scope filter (per venue, and summed per CoinKey).
- R8:
  - the risk state per scope uses the NavLedger (units, NAV, HWM, day-start NAV, R) and flows never change NAV, drawdown or R − E;
  - Trip.scope;
  - the day key from one exchange-corrected clock (Binance, else Bybit, else OKX).
- R9:
  - sizing on E_v of the venue that pays;
  - venue minimums give SIZE_BELOW_MINIMUM (Binance min qty and notional; Bybit minOrderQty, qtyStep and minNotionalValue; OKX minSz x contract_value);
  - a margin pool per venue.
- R10:
  - gates RISK.VENUE_NOT_ACTIVE, RISK.VENUE_MISMATCH and RISK.INSTRUMENT_UNMAPPED;
  - authority is checked on reference_symbol;
  - the benchmark-invariance test is extended to venue_routing.
- R11: AccountReader and market sources come per venue through the VenueRegistry ports. RiskGate assembles RiskInputs from every connected venue, and stale venues follow rule MV-0.
- MV14 (between R11 and R12) adds the AGGREGATE layer.
- H1 adds split attacks across venues; H4 adds the MV mutation list.

**P5 AMENDMENT 4 (before E0).**
- E1:
  - no Venue {FAPI, DAPI}; use ContractVenue (segment) plus VenueId;
  - cid = role3 + book + attempt2 + 26 Crockford base32, 32 characters with no dash; OWN_CLIENT_ID_RE = ^(ent|add|rpl|red|cls|stp|tkp|trl|emg|bkp|brc|lqr|xsc|kfl|man|drl|lgu)[LPSB][0-9]{2}[0-9A-HJKMNP-TV-Z]{26}$, with drl (drill) and lgu (leg unwind) appended;
  - venue order and algo ids are strings;
  - VenueCapabilities gains margin_mode_scope {PER_SYMBOL, PER_ORDER, ACCOUNT}, ack_semantics {SYNC_STATE, ASYNC_ACCEPT}, attached_stop, conditional_store {SEPARATE_ALGO, SAME_STORE}, qty_unit, price_band, gtd, post_only_tif and dead_man;
  - each adapter has its own write-outcome classifier returning the L0 OutcomeClass;
  - exchange-generated ownership (liquidation, ADL, settlement) is set by each adapter from venue fields.
- E2: the order machine gains ACCEPTED_PENDING for ASYNC_ACCEPT venues. E3: the recon model is keyed by VenueId, and OKX ABSENT is decided by fills (2 h retention, DOC L12481).
- E4: rows carry venue_id; locks are per (venue_id, symbol).
- E7: HttpRequest gains a body (bytes plus content type; JSON for Bybit and OKX); write_targets (method, origin, path) are per venue; signing goes through the HttpRequestSigner Protocol (MV5).
- E8: license.py lives in trader/adapters/base/; WRITE_TABLE is per venue; tests/security/test_write_path_confinement.py pins the union.
- E9: one user stream per venue behind VenueEvents. E10: VenueCore takes a VenueProfile (MV20).
- E11: the RateGovernor and the K3 clock gate are per VenueId; tx1 holds the RouteRecord.
- E12: settings writes per venue. E13: S5-S8 run per venue in parallel. E15: PaperVenue per VenueId, keyless.
- E16: lva_ is global and vau_ is per venue (C12); the GO LIVE package keeps its 8 items with per-venue sub-rows. E17: VenueRegistry composition (MV21) and the venue.* verbs (MV22).
- U10 is amended for Bybit and OKX only (C4). U9 stays off on all venues (C24).
- "No credential verb" becomes "no plaintext-credential verb; sealed intake only".

**Brain AMENDMENT 5 (B8, B10, OP-10).**
- The pack `symbol` is always the reference symbol; the grammar is unchanged.
- An optional per-venue quotes section (venue, spread bps, next funding, 24 h volume, state) and a VenueEvent section.
- The charter line "Binance futures only" (brain PLAN:1516) becomes "Binance, Bybit and OKX USDT-margined futures; you decide WHAT and WHEN on a coin, code chooses the venue". This is a human-owned charter version bump.
- Plans and armings gain an optional `exclude_venues`, append-only, which can only exclude.
- Plan kind TWO_LEG.
- One DRILL consent template: yes or no; scope = symbol, both sides, venue minimum size, 15 min.
- B10 egress also blocks the Bybit and OKX hosts.

**P10 AMENDMENT 2.**
- Routing at FIRE (MV25), with the RouteRecord in tx1.
- PreparedEntries per (reference symbol, venue).
- MissedLedger NO_ROUTE.
- OP8 scout over three venues (MV26).
- G8 uses the chosen venue's cost.
- K32: SL-C4 is cross-venue from official keyless sources (MV13).
- K34: the two-leg primitive exists (MV15, MV23).
- P10-M0 adds keyless time-endpoint RTT and offset probes to Bybit and OKX.
- Triggers evaluate on the signal venue.

**P12 and LE amendment.**
- BT-5 and BT-6 import the Bybit and OKX mirrors.
- BT-9 builds cost and latency models per venue; BT-10 LabVenue takes a VenueProfile.
- BT-16: an OTHER_VENUE_CANDIDATE becomes promotable with venue_scope = the venues where it passed (P12 PLAN:1532 updated).
- SL-C7 spec.
- LE:
  - TrainingExample carries segment and venue_id;
  - L8 COST_MODEL is keyed by (venue_id, family, tercile) and L7 throttles by (venue_id, symbol);
  - the routing formula is code and is never learned.

**P17 AMENDMENT 2.**
- The Exchanges page (MV28).
- Laws 4 and 5 amended per C13. Mode setup at activation is core's act, not a verb.
- FN4: per-venue sub-rows. FN12: per-venue events. FN13: per-venue archive and security.
- FN15: canaries for the new secret shapes. FN16: the per-venue key gate (C12). FN17: the peer matrix with venue.key.*.
- FN22: threat rows T-MV-01..19 and the egress hosts. FN28: the per-venue guard table.
- FN29: DR-9 is replaced by DR-9-V (MV29). FN34: wizard step "exchanges". FN35: rehearsal with three venues.

**LX AMENDMENT 5.**
- L6 exposes an atomic multi-entry mutation under the flock.
- L9 adds the wrappers `trader-vault venue connect <venue>` and `trader-vault key generate bybit` (RSA-2048), and the core egress allow-list for:
  - api.bybit.com, api.bytick.com, stream.bybit.com;
  - openapi.okx.com, www.okx.com, ws.okx.com, on port 443 only (8443 ends on 2026-10-31, DOC changelog).
- L12: the early portal shows the three venue cards read-only.

### 4.12 Slotting into .cache/ROADMAP.md (numbers are its rows)

| MV task | Slot | Lane | On the Binance critical path? |
|---|---|---|---|
| MV0, MV1 | between #3 P4-R3 and #5 P4-R4 | main tree | yes (about 2 tasks) |
| MV2, MV3, MV4 | after MV1; default S3 beside LE-1/BT-1, merged at #45 MERGE-B | worktree-eligible | MV4 yes (needed by MV25) |
| MV5 | S2 after #26 MERGE-A | main tree | no |
| MV6-MV11 | S3, after MV5 | worktree-eligible (new files) | no |
| MV12, MV13 | S5 after #44 LX-V, beside #62 OP-4 | main tree | no |
| MV14 | between #17 P4-R11 and #18 P4-R12 | main tree | yes |
| MV15 | S2 after MERGE-A, beside LE-0/BT-0 | main tree | no |
| MV16 | after #74 P5-E6 | main tree | no |
| MV17, MV18 | after #76 P5-E8 | main tree | no |
| MV19 | after #77 P5-E9 | main tree | no |
| MV20 | after #78 P5-E10 | main tree | no |
| MV21, MV22, MV23 | after #89 P5-E17 | main tree | MV21 and MV22 yes |
| MV24 | after #92 P5-E19, before #93 P5-H1 | main tree | no (it feeds P5 H1-H5) |
| MV25 | after #118 OP-11, before #121 OP-13 | main tree | yes |
| MV26 | after #115 OP-8 and MV25 | main tree | no |
| MV27 | after #133 BT-12, before #137 BT-16 | main tree | no |
| MV28 | Phase 17 after FN4, FN12, FN13 | main tree | yes (the Binance card and switch) |
| MV29 | Phase 19 beside FN29 | main tree | yes (replaces DR-9) |
| HX-MV1..7, MV-V-* | after MV29 | main tree | HX-MV1, HX-MV2 and MV-V-BN yes |

- Binance path cost: MV0, MV1, MV4, MV14, MV21, MV22, MV25, MV28 and MV29, plus HX-MV1, HX-MV2 and MV-V-BN. That is about 12 task slots, about 10-14 h of agent time (ESTIMATE at 45-60 min per task, the ROADMAP pace). MV28 and MV29 replace parts of FN tasks that would exist anyway.
- The other 18 tasks can run off that path when worktree lanes are used. Serialised on one tree they add about 15-20 h (ESTIMATE).

=====================================================================================================
## 5. STANDING LAWS FOR EVERY TASK, AND THE GATE
=====================================================================================================

### 5.1 Laws

1. Read first:
   - this plan;
   - the task's sections of the owning plans with EVERY amendment at their end;
   - the readme rows cited.
   Engineers work ONE AFTER ANOTHER on the same tree. Never touch C:/Users/NSDAA/CRYPTO-brain. Never touch another phase's uncommitted files except as the task names them.
2. The exchange:
   - read-only for every task;
   - order flow only through the Phase 5 order manager (ExecEngine after RiskEngine and LiveGate), and only in MV17-MV24 and MV29;
   - tests use FakeBinance, FakeBybit, FakeOKX, SimExchange or recorded fixtures ONLY;
   - no test sends a request to a non-loopback origin;
   - the production-wiring transport spy keeps zero non-GET requests to any non-loopback origin until the live lock AND that venue's licence exist.
3. Hard limits:
   - every new key in this plan is class H (HUMAN-owned, AI reach NEVER) or class C (code constant, configurable by him, AI reach NEVER);
   - no task adds an AI path to any verb;
   - no learning layer may write a route rule, a venue switch, a venue limit, a key or a mode;
   - "proposed default, not financial advice, to be calibrated" is the label on every numeric limit.
4. Nothing trades without the brains (readme :151):
   - every entry, add or two-leg entry on any venue carries a valid authority on its reference symbol;
   - the drill needs a brain DRILL consent;
   - risk-reducing actions and his manual book are the only exceptions.
5. No spot orders, ever (readme :158). Reading public listing information is allowed. A static test forbids spot order paths (Binance /api/v3/order, Bybit category=spot writes, OKX tdMode cash).
6. No transfers, withdrawals, account-level writes, cancel-all, mass-cancel, cancel-all-after or disconnected-cancel-all paths. Each is a never-granted SCOPE name. Mode setup writes exist only in */mode_setup.py with exact grants (MV22).
7. Secrets:
   - never in code, tests, logs, portal JSON, SSE, e-mail or prompts; tests use canaries;
   - intake only by the sealed envelope or the shell wrapper;
   - commands that print secret material are labelled SECRET OUTPUT and run alone (MEM "Isolate secret output").
8. No downloads of packages, wheels, images, fonts or JS libraries. No new Python dependency: RSA comes from the existing cryptography, HMAC from stdlib hmac. The browser uses built-in WebCrypto only.
9. Static pins (verb lists, key registry, code catalogue, SCOPE rows, import-linter contracts, MV_GRANTS) change only in the task that names them. Never widen a table to make a test pass.
10. Git: engineers make no git writes. The lead commits only when the user asks.
11. RouterOS commands (LA-MV2, LA-MV3):
    - labelled "run" or "do not run";
    - syntax-checked with /console/inspect;
    - he runs them himself.
12. Honesty in the portal: real accounts only; every number with its age; "—" with a reason when missing; the benchmark is display only and never an input to routing or risk (P4 benchmark invariance extended).
13. UNVERIFIED facts:
    - stay behind a capability flag that defaults to the conservative branch;
    - each flag names the step that will settle it (section 10);
    - no task may flip one without the evidence row.

### 5.2 THE GATE (every task leaves it GREEN)

- (a) `C:/Python314/python.exe -I scripts/linux_gate.py gate --label MV<n>`
  - tools (ruff check, ruff format --check, mypy --strict, lint-imports, lock verify) plus the full pytest suite in legs A and B;
  - ledger-exact while scripts/linux_ledger.json exists (set equality, fingerprints, skip ceilings); strict once LX L7 deletes it.
- (b) `C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label MV<n>` for tasks marked arm64 (signing, timing, CPU, books, routing perf). The task extends ARM64_SPOT_TESTS where it says so.
- (c) `C:/Python314/python.exe -I scripts/linux_gate.py container --label MV<n>` (available from LX L9) for tasks marked container.

Mutation discipline:
- each listed mutation is applied by a scratch script under C:/Users/NSDAA/CRYPTO/.cache/mv-impl/MV<n>/, one at a time;
- the named test must go RED, then the tree is restored and the gate re-run GREEN;
- the verifiers re-run every list twice;
- a surviving mutation is a finding to fix, never a test to delete.

Do not:
- retry a failure away;
- raise a skip ceiling;
- add a ledger entry.
A failure that does not reproduce is root-caused. Run the full gate ONCE per task, with targeted leg-B runs while working (ROADMAP saver).

### 5.3 User decisions bound (docs/spec/readme-answers.md line numbers)

| Row | Decision | Where bound |
|---|---|---|
| :156 | all three built now; his only act is connecting the key; one GO LIVE; permission check, clean recon and drill | whole plan; MV22, MV29 |
| :157 | Exchanges page, per-venue switches, close-all, 3-step connect and renew, switch on after connect, no new GO LIVE | MV3, MV22, MV28; C12 |
| :158 | build everything now: the two-leg primitive, the three-venue announcements reader, no spot | MV15, MV23, MV13; law 5 |
| :159 | full available balance; about 200 USD per venue; the ladder only above 1,000 USD | 4.4 sizing; C20 correction |
| :160 | thousands of trades and 200% a day not achievable; benchmarks display only | 4.5 honesty; law 12 |
| :161 | live from the first day | no paper gate per venue; only the drill |
| :150, :144, :145 | fast path armed by the brains; pumps in fractions of a second; two speeds | FAST budget across venues; precomputed routing < 1 ms; E10 |
| :151 | nothing trades without the brains | law 4; C5; TWO_LEG authority |
| :154 | Bybit and OKX history for cross-venue confirmation | MV27 |
| :162 | P10 defaults (40 watched; BTC shock blocks altcoin shorts; avoid paying funding) | watch set 40 per venue; the Binance BTC state applies to all venues; per-venue funding schedules |
| :163, :164, :165, :166 | forget for months; automatic ladder; one GO LIVE; e-mail alerts | key countdown and keepalive (MV22); per-account ladder; vau_; per-venue e-mails (MV28) |
| :167, :168 | P17 and P5 defaults (Q5 drill automatic, U2, U7, U9, U10, U11) | MV29 drill; resting entries per venue after its drill; liquidation gives HUMAN for that venue; U9 off; C4; slippage caps per venue |
| :169 | brain container: no key, egress blocks | LA-MV2 hosts |
| :170 | a brain that is down must not cost the opportunity | routing fallback; per-venue fault isolation |
| :172, :135, :136 | every pair; real account display; manual Trade page with symbol lock | per-venue universes with their own liquidity limits; real cards per venue (C25); the Trade page names its venue, lock scope = coin (Q11) |
| :147 | SL-C1..SL-C6, cross-exchange arbitrage rejected | SL-C7 added as a lab candidate; price arbitrage stays rejected |
| :139, :141 | self-adjustment, learning defaults | L8 and L7 per venue; never limits or routing rules |

=====================================================================================================
## 6. TASKS (dependency order; one engineer at a time on the same tree)
=====================================================================================================

Sizes: S = up to 1 day, M = 1-3 days, L = 3-6 days (plan convention; agents measured about 45-60 min per task).

Every task ends with:
- its gate legs;
- its mutations killed;
- a short note in .cache/mv-impl/MV<n>/;
- its "Must NOT" honoured.

The lead actions before MV0 (no gate):
- LA-MV1: fixture capture, keyless, paced at 1 request per second or less, at most 300 KB per venue, preferably from the router;
- LA-MV2: RouterOS egress rows, which he runs;
- LA-MV3: P10-M0 extension, keyless;
- LA-MV4: amendments, section 4.11;
- LA-MV5: RULES-PRECEDENCE amendment and readme correction notes;
- LA-MV6: stop P4 chunk A at the R3 boundary, run MV0 and MV1, then resume.

---------------------------------------------------------------------------------------------------
### MV0 Venue vocabulary, listing segments, Binance guards, tripwires and contracts (M; gate a; main tree)
Slot: after P4 R3 GREEN, before P4 R4 (LA-MV6).

Goal: one venue vocabulary in L0, with every Binance-only code path refusing a non-Binance segment. Binance behaviour stays byte-identical.

Files:
- NEW src/trader_domain/venues.py.
- src/trader_domain/contract_family.py:
  - ContractVenue += BYBIT_LINEAR, OKX_SWAP (appended);
  - the docstring says "listing segment";
  - the _RULES rows;
  - ContractRecord.contract_value: PositiveDecimal | None;
  - _consistent becomes a TOTAL per-segment rule table:
    - USD_M: no contract_size, no contract_value;
    - COIN_M: contract_size required;
    - BYBIT_LINEAR: neither;
    - OKX_SWAP: contract_value required;
  - notional() and coin_value() branch on quantity_unit_of(segment);
  - is_inverse.
- The 14 binary-branch sites of K1 (all but the contract_family.py and risk_inputs.py lines) each call require_binance_segment(venue) first. Iterations use BINANCE_SEGMENTS (market_render_observe.py:435, checks_hub.py:126).
- Tests: test_market_endpoints.py:89, :121, :127, :134; test_market_client_loopback.py:97; the member pin test_contract_family.py:412 (now four members).
- NEW tests/architecture/test_venue_static.py.
- tests/architecture/rules/scope.py:
  - _PROVIDER_HOST adds `bybit|bytick|okx`;
  - _STREAM_STRING adds `\border\.(create|amend|create-batch|amend-batch|cancel-batch)\b`;
  - (AMENDED 2026-10-16 by the fix of mutation finding MUT-MV-01; the enumerated list below let 117 of the 142 "POST /api/v5/..." paths of the saved OKX doc copy through: sub-account transfers, fiat withdrawals, convert, loans, spread and bot orders, API key changes.) The venue rule DENIES BY DEFAULT. Every constant without white space that holds a path of the two V5 APIs, `(?i)(?<![\w.-])(?:(?:api|ws)/)?v5(?:/[\w.-]*)*` (Bybit `v5/...`, OKX REST `api/v5/...`, OKX WebSocket `ws/v5/...`; also inside a full URL, in upper case or with a query string), is a SCOPE-STREAM finding unless it is a listed READ: a read group (Bybit market, public; OKX REST public, market, support; OKX WebSocket public) or an exact read endpoint (Bybit announcements/index, system/status, position/list, account/wallet-balance, account/fee-rate, account/info, user/query-api; OKX system/status, account/balance, account/positions, account/config, account/trade-fee, trade/orders-pending, trade/orders-history, trade/orders-algo-pending, trade/fills, asset/balances). A bare base path (/api/v5, /v5/), a `..` segment and ws/v5/business (it carries the private algo-order channels too) are findings. The tables are scope.py VENUE_READ_GROUPS and VENUE_READS. A later task adds a read row only when this plan names that read for it (for example MV10 api/v5/account/subtypes), never a write. The reads that share a path with a write (v5/order/realtime, v5/order/history, GET api/v5/trade/order) stay flagged and need exact grants. The earlier enumerated write paths (Bybit v5/order/..., v5/position/set-leverage and the rest; OKX api/v5/trade/order and the rest) are all covered by the default and are no longer listed in _STREAM_WRITE_PATH. tests/unit/boundary/test_scope_mv_rule.py checks each of the 142 OKX doc POST paths (tests/unit/boundary/data, README there) and a property over any unlisted path. No Bybit doc copy exists in .cache, so the Bybit side was not checked against a doc list: when one is saved, its POST paths are added to that test the same way;
  - _STREAM_WRITE_NAME adds cancel-all, mass-cancel, cancel-all-after, disconnected-cancel-all, create-batch, batch-orders;
  - LATER_PHASE_CLASSES reserves VenueRouter, VenueRegistry, VenueSupervisor, LinearVenueHub, BybitTradeFace, OkxTradeFace, TwoLegCoordinator and VenueEventReader.
- NEW tests/architecture/rules/scope_mv.py:
  - MV_PACKAGES = {"trader.adapters.bybit", "trader.adapters.okx"};
  - MV_GRANTS = () (EMPTY);
  - PINNED_MV_RESTRICTED = ().
- tests/architecture/test_tripwires.py:
  - CODE_PACKAGES |= MV_PACKAGES;
  - ALL_GRANTS += MV_GRANTS;
  - new_restricted_grants(...) == PINNED_MV_RESTRICTED;
  - MV_PACKAGES is disjoint from every earlier phase set;
  - every MV grant names an existing file and ".cache/mv-design";
  - the package docstrings name this plan.
- pyproject.toml plus tests/architecture/rules/contracts.py (ContractSpec plus a breaking fixture each):
  - AR-D-06-SEAM-MV: sources trader.adapters.bybit and .okx; forbidden list = AR-D-06-SEAM's;
  - AR-D-06-WS-MV: forbidden list = AR-D-06-WS's;
  - AR-MV-INDEP: an independence contract over trader.adapters.binance, .bybit and .okx.
  - The pinned AR-D-06-SEAM and AR-D-06-WS stay untouched.
- NEW src/trader/adapters/bybit/__init__.py and src/trader/adapters/okx/__init__.py, docstring only.
- docs/GLOSSARY.md rows.

Public names:
- VenueId; ContractVenue.BYBIT_LINEAR and .OKX_SWAP; venue_of; SEGMENTS_OF; BINANCE_SEGMENTS; require_binance_segment;
- InstrumentKey (text form, parse); QuantityUnit; quantity_unit_of;
- CoinKey (^[A-Z0-9]{1,20}$); MarginModel; margin_model_of;
- CredentialKind {KEYPAIR_ED25519, KEYPAIR_RSA2048, HMAC, HMAC_PASSPHRASE}; VenueDescriptor; VENUE_DESCRIPTORS.

Behaviour:
- Every USD_M and COIN_M result and golden is unchanged.
- A BYBIT_LINEAR or OKX_SWAP segment passed to any Binance-only function raises ValueError before any I/O.

test_venue_static:
- every Mapping keyed by ContractVenue in src is total, or Binance-scoped through BINANCE_SEGMENTS;
- `in ContractVenue` iteration appears only in allowed files;
- no new binary branch over ContractVenue outside the guarded allow-list;
- the VenueId and segment tables are total;
- no "fapi", "dapi" or "binance" text in risk_*.py, venue*.py, coin_map.py or two_leg.py.

Keys: none.

Tests:
- totality and round-trip of the tables;
- per-segment validators;
- OKX notional = qty x contract_value x price against a Fraction oracle;
- one test per guarded site (BYBIT_LINEAR gives ValueError);
- regex fixtures for every host and path above, including the reads that must still need exact grants (v5/order/realtime, v5/order/history, GET api/v5/trade/order);
- breaking fixtures for the three contracts.

Mutations, each killed:
- M0-1 drop the guard at market_endpoints.py:253;
- M0-2 venue_of(OKX_SWAP) = BINANCE;
- M0-3 notional ignores contract_value;
- M0-4 USD_M accepts a contract_value;
- M0-5 drop `bybit` from _PROVIDER_HOST;
- M0-6 drop the OKX trade/order path from the write regex (AMENDED by MUT-MV-01: put trade/order on the OKX read list VENUE_READS["api/"], or let the venue rule allow every path; test_scope_mv_rule must go red);
- M0-7 delete AR-MV-INDEP;
- M0-8 an unguarded new binary branch in a scratch file passes test_venue_static (AMENDED by MUT-MV-02: also by a value string `venue == "USD_M"`, through an alias `segment = ContractVenue`, and by `match venue.value: case "USD_M"`; test_venue_static treats every spelling of a member as a member).

Acceptance: GATE (a) GREEN; no Binance golden changed; MV_GRANTS empty.

Must NOT:
- add a grant row;
- edit any P4 risk file (that is MV1);
- touch the brain worktree;
- rename a ContractVenue member.

---------------------------------------------------------------------------------------------------
### MV1 Risk L0 across venues: instrument keys, per-venue accounts and facts, intent segment and reference symbol, VenueAuthorization, new codes (M; gate a; main tree)
Slot: right after MV0, before P4 R4. LA-MV4 appends P4 AMENDMENT 5 at the same time.

Files: src/trader_domain/risk_inputs.py, risk_intent.py, risk_codes.py, risk_verdict.py, risk_ports.py; tests/unit/risk/*; tests/architecture/test_risk_static.py.

Behaviour:
- InstrumentRiskSpec gains quantity_unit and contract_value. _FAMILIES_OF_VENUE and the contract-size and min-notional rules become one TOTAL per-segment table:
  - BYBIT_LINEAR families {CRYPTO_PERPETUAL, UNKNOWN} with a min notional;
  - OKX_SWAP families {CRYPTO_PERPETUAL, UNKNOWN} with contract_value and no min notional (the minimum is minSz x contract_value).
- FeeRates, MarketFacts, SymbolQuality and BracketTable carry the segment. Every _distinct uses (segment, symbol). Accessors take an InstrumentKey.
- AccountState:
  - gains venue_id, and its pools, positions and entries must belong to that venue's segments;
  - RiskInputs.account becomes accounts: tuple[AccountState, ...], distinct by venue_id, with account(venue_id).
- AccountModes replaces the Binance-only flags. Each of one_way, single_asset_ok and trading_locked is bool | None:
  - Binance maps not dual_side, not multi_assets and api_trading_locked;
  - Bybit and OKX are mapped in MV9 and MV10.
- OperatingFacts splits into global facts (ai_available, db_ok, audit_ok, malformed_ai_response) and VenueOperatingFacts per venue_id (network_down, exchange_degraded, exchange_inconsistent, reconciliation, unknown_position_symbols, clock_usable, withdrawal_permission_detected, live_lock_passed).
- VenueAuthorization (vau_ id) {venue_id, lva_id, account_fingerprint, key_fingerprint, signing_algorithm, permissions_hash, limit_set_hash, recon_clean_utc_ns, drill_evidence_hash | None, issued_utc_ns}. RiskInputs gains venue_authorizations.
- TradeIntent and IntentKey gain `venue: ContractVenue` (segment) and `reference_symbol: Symbol`:
  - trade_intent_id canonical object v2 adds "venue";
  - AuthorityScope.covers() is called with reference_symbol;
  - a trade_ref binds to one segment at its first reservation; another segment gives RISK.VENUE_MISMATCH.
- Codes appended (the regex ^(RISK|NTC|MODE|SYS)\. is unchanged):
  - RISK.UNDERLYING_HELD_ON_OTHER_VENUE, RISK.VENUE_NOT_ACTIVE, RISK.VENUE_HALTED, RISK.VENUE_MISMATCH;
  - RISK.INSTRUMENT_UNMAPPED, RISK.ROUTE_NO_ELIGIBLE_VENUE, RISK.ROUTE_DISLOCATED, RISK.ACCOUNT_MODE_UNSUPPORTED;
  - NTC.VENUE_STATE_UNKNOWN.

Keys: none.

Tests:
- BTCUSDT on USD_M and on BYBIT_LINEAR coexist, and a duplicate (segment, symbol) is refused;
- the per-segment rule table is total;
- an account cannot hold another venue's pool;
- the trade_intent_id v2 golden is re-pinned once (the old vector is recorded in the run note);
- covers() on the reference symbol;
- the VENUE_MISMATCH golden.

Mutations:
- M1-1 _distinct by symbol only;
- M1-2 covers() on the venue symbol;
- M1-3 the segment dropped from the intent id;
- M1-4 a missing segment row raises KeyError instead of a refusal;
- M1-5 accounts not distinct by venue.

Acceptance: GATE (a). P4 R0-R3 goldens unchanged except the documented id vector.

Must NOT:
- change the meaning of an existing code;
- add a Binance word to L0 risk files;
- implement the aggregate layer (MV14).

---------------------------------------------------------------------------------------------------
### MV2 L0 coin map and key-permission verdicts (M; gate a; new files; worktree-eligible)
Slot: after MV1; needed before MV7.

Files:
- NEW src/trader_domain/coin_map.py and venue_keys.py;
- tests/unit/venues/test_coin_map.py and test_venue_keys.py;
- trimmed LIVE fixtures (the three instrument captures, under 100 KB each).

Public names:
- CoinMap, CoinEntry {key: InstrumentKey, coin: CoinKey, multiplier: Decimal, match: MATCHED | UNMAPPED | CONFLICT | ALIAS_SUSPECT, as_of_ms};
- build_coin_map; reference_of(coin); price_to_reference; qty_to_coin;
- KeyPermissions {trade, read_only, withdraw, transfer, other_groups, ip_bound, expires_at_ms | None, verdict PASS | WARN | FAIL | UNKNOWN, reasons}; AccountModes; judge_binance, judge_bybit, judge_okx.

Behaviour:
- Multiplier grammar, closed: a prefix OR suffix power of ten in {1000000, 100000, 10000, 1000, 100, 10}, or the "1M" prefix.
  - Examples: 1000PEPE, SHIB1000, 1000000MOG (K8).
  - A multiplier counts only when CONFIRMED by the mark ratio between two venues within map.max_price_dev (0.02) on 2 reads at least 60 s apart.
- Alias check: a coin listed only on one venue whose price ratio to any Binance coin sits within 0.02 of a power of ten AND whose 1-minute return correlation over 1,440 bars is at least map.alias_rho (0.95) is ALIAS_SUSPECT, which is not tradable (fail closed: a wrong split under-counts exposure).
- OKX coin from ctValCcy; non-crypto instCategory gives family UNKNOWN. Bybit symbolType "" or innovation is crypto; stock, ETF, commodity and forex give UNKNOWN; ST-tagged symbols are refused for entries (Q2).
- A name never decides alone (contract_family.py:1-12 rule).
- Verdicts:
  - Binance wraps the existing ExchangeKeyModel.
  - Bybit (query-api): readOnly must be 0; ContractTrade ⊇ {Order, Position} or Derivatives ⊇ {DerivativesTrade} (which one is UNVERIFIED, U-3); any Wallet group (Withdraw, AccountTransfer, SubMemberTransfer) is FAIL (Withdraw is HUMAN); Spot, Options, Exchange, Earn and the other groups must be empty; isFixApi true is FAIL; uta must be 1; ips empty is WARN; expiry from expiredAt and deadlineDay.
  - OKX (account/config): perm split on "," must contain trade; withdraw is FAIL (HUMAN); an unknown token is FAIL; acctLv must be "2"; posMode net_mode; ctIsoMode automatic; type in {0, 1}; roleType "0"; ip "" is WARN.
- UNKNOWN is never PASS.

Keys (class C): map.max_price_dev 0.02, map.confirm_reads 2, map.confirm_gap_s 60, map.alias_rho 0.95.

Tests:
- Fraction oracles;
- the K8 cases (SHIB1000 against 1000SHIB, MNT and OKB venue-only, PUMPFUN alias suspect on synthetic correlated series);
- truth tables exhaustive over the flags.

Mutations:
- M2-1 suffix multipliers ignored;
- M2-2 a name match without price confirmation;
- M2-3 the alias check skipped;
- M2-4 Bybit Wallet.AccountTransfer passes;
- M2-5 OKX "withdraw" found by substring;
- M2-6 UNKNOWN passes;
- M2-7 readOnly=1 treated as trading.

Acceptance: GATE (a).

Must NOT: perform I/O; read a clock (time comes in as data).

---------------------------------------------------------------------------------------------------
### MV3 L0 venue state machine, card view and venue links (M; gate a; new files; worktree-eligible)
Slot: after MV2.

Files: NEW src/trader_domain/venue_state.py, venue_status.py; tests.

Public names: VenueState, VenueEvent kinds (not the announcements model), Actor {HUMAN, SYSTEM}, next_state, entries_allowed, CardState, CardView, card_state, VENUE_LINKS.

Behaviour:
- The 4.6 machine. Each transition names who may cause it.
- HUMAN-only exits: from HALTED and BLOCKED_PERMISSION, and from BLOCKED_MODE after ACTIVE.
- entries_allowed(v) iff ACTIVE, switch ON, lva_ valid, vau_ valid, no venue latch, and no aggregate or global stop.
- card_state priorities: NEEDS_YOU > NOT_BUILT > NOT_CONNECTED > STOPPED > TRADING > CONNECTED, with ordered reasons and exactly one next action for NEEDS_YOU.
- VENUE_LINKS: three pinned URLs of each venue's API-management help page, read from the official help pages IN THIS TASK (U-15). They are rendered as text plus an anchor with rel="noopener noreferrer". No link ever comes from data or e-mail.

Tests:
- exhaustive truth table: TRADING only on the all-true row; NEEDS_YOU iff a HUMAN reason;
- ar and en goldens per state.

Mutations:
- M3-1 SYSTEM may leave HALTED;
- M3-2 entries allowed without vau_;
- M3-3 a switch ON while NEEDS_YOU gives TRADING;
- M3-4 NOT_BUILT offers connect.

Acceptance: GATE (a).

---------------------------------------------------------------------------------------------------
### MV4 L0 venue routing (L; gate a, b; new files plus one property file; worktree-eligible)
Slot: after MV2. Needed by MV25.

Files:
- NEW src/trader_domain/venue_routing.py;
- NEW tests/unit/route/test_route_properties.py (the one routing property file, at most about 3 s at the dev profile);
- tests/unit/route/test_route_goldens.py.

Public names: VenueCandidate (all eligibility facts precomputed by the caller with P4's own functions), VenueQuote, CostBreakdown, RouteDecision, NoRoute, choose_venue, reanchor_levels, RouteRecord.

Behaviour: 4.5 exactly:
- eligibility E1-E10 with codes;
- the cost C_v (Decimal, explicit context);
- the C18 tie rules;
- the fallback rule;
- re-anchoring rounded toward the entry;
- the RouteRecord canonical form;
- no field named bench, benchmark, target or goal.

Keys:
- class H: route.max_cross_venue_dev_bps 30 (5..200, smaller is tighter); route.max_fallbacks 1 (0..2); route.fast.max_ack_ms 600; venue.routing.order [BINANCE, BYBIT, OKX].
- class C: route.min_cost_advantage_bps 2; route.tie_bps 0.5; route.funding_receive_credit 0; route.fast.latency_z 1.

Tests:
- RP-1 the choice is eligible and is the argmin by the Fraction oracle, invariant under permutation;
- RP-2 monotonicity: a dearer venue never attracts the route, deeper books never repel it;
- RP-3 at most one dispatch, and a fallback only after a venue-layer rejection;
- RP-4 |d_stop_v − d_stop_plan| ≤ tick_v/entry_v;
- RP-5 G8 is evaluated with the chosen C_v;
- RP-6 funding receipts never lower C_v;
- RP-7 determinism, and no benchmark input;
- goldens: the ETH 50 USD routing table (Binance 12.0, Bybit 14.0, OKX 14.0 bps, risk designer's case) and the 200 USD BTC case (Binance and Bybit SIZE_BELOW_MINIMUM; OKX 0.06 contracts).
- The arm64 perf check: choose_venue for 3 venues in ≤ 0.2 ms p99 (part of the 1 ms budget).

Mutations:
- M4-1 funding receipts credited;
- M4-2 a negative premium credited;
- M4-3 tie-break by dict order;
- M4-4 a fallback after an aggregate rejection;
- M4-5 the dislocation check removed;
- M4-6 the stop rounded away from the entry.

Acceptance: GATE (a), (b).

Must NOT: import P4 application code or any adapter; re-implement a P4 limit (eligibility facts come in as data).

---------------------------------------------------------------------------------------------------
### MV5 Transport and stream seam for three venues (M; gate a, b; main tree hot files)
Slot: S2 after MERGE-A (any time after MV0).

Files:
- NEW src/trader/adapters/base/transport/request_signer.py and hmac_key.py;
- scrub.py, stream_seam.py;
- tests/unit/transport/*, tests/unit/stream/*.

Public names:
- HttpRequestSigner Protocol (sign(HttpRequest, now_ms) -> HttpRequest); the Binance RequestSigner satisfies it structurally;
- HmacSha256Key (hex or base64 output, constant-time compare in tests only);
- ControlDialect {BINANCE, BYBIT, OKX}; ControlMethod.PING;
- StreamRoute members BYBIT_LINEAR_PUBLIC (/v5/public/linear), OKX_PUBLIC (/ws/v5/public), OKX_BUSINESS (/ws/v5/business);
- per-dialect bounds: Bybit args at most 21,000 characters per connection, kept at 18,000 or less; OKX args are objects {channel, instId}, at most 64 KB per request and 480 subscribe operations per hour per connection.

Behaviour:
- scrub redacts X-BAPI-API-KEY, X-BAPI-SIGN, OK-ACCESS-KEY, OK-ACCESS-SIGN and OK-ACCESS-PASSPHRASE besides x-mbx-apikey.
- PING is encoded per dialect:
  - Bybit {"op":"ping"} every 20 s;
  - OKX the text "ping" when nothing has arrived for 25 s.
- There is still no raw-send method. Binance encodings are byte-identical.
- Private routes are NOT added here (MV19).

Tests: Binance control frames byte-identical (goldens); per-dialect encode and decode; scrub canaries.

Mutations:
- M5-1 the passphrase header not redacted;
- M5-2 OKX args sent as "channel:instId" strings;
- M5-3 a raw-send method added (static test).

Acceptance: GATE (a), (b).

Must NOT: add HttpMethod members or a request body (P5 E7 owns writes).

---------------------------------------------------------------------------------------------------
### MV6 L0 WebSocket book sync for Bybit and OKX (M; gate a, b; new files; worktree-eligible)
Slot: after MV5.

Files: NEW src/trader_domain/ws_book.py; tests with LA-MV1 frames.

Public names: BybitBookSync, OkxBookSync, BookSyncState {SYNCED, RESET_PENDING, GAP}, apply(frame) -> BookView | Resync.

Behaviour:
- Bybit:
  - a snapshot replaces the book; deltas apply by update id u;
  - a new snapshot or u=1 resets;
  - a non-increasing or skipped u gives GAP and a resubscribe (whether u increases by exactly 1 is UNVERIFIED, U-11; until proven, any inconsistency resyncs).
- OKX:
  - prevSeqId must equal the last seqId;
  - seqId < prevSeqId means reset;
  - the empty heartbeat every 60 s proves liveness;
  - the checksum is ignored (fixed 0 and deprecated since 2026-06-23, DOC L29929).
- last_confirmed_ms = the last frame with continuity proven. Routing freshness uses it (4.5 E3).

Tests: replay of captured frames; property: random delta sequences against a dict oracle.

Mutations:
- M6-1 a gap accepted;
- M6-2 u=1 not treated as a reset;
- M6-3 OKX seqId continuity unchecked.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### MV7 Bybit public read adapter (L; gate a, b; new package files; worktree-eligible)
Slot: after MV5, MV6 and LA-MV1.

Files, src/trader/adapters/bybit/:
- settings.py: origins https://api.bybit.com (primary) and https://api.bytick.com (alternative), wss://stream.bybit.com; category "linear". These are the ONLY SCOPE-URL grants, added to MV_GRANTS.
- endpoints.py: the READ table (GET, path, signed?, rate class):
  - /v5/market/time, instruments-info, tickers, orderbook, kline, mark-price-kline, index-price-kline, funding/history, open-interest, risk-limit, recent-trade;
  - /v5/system/status.
- budget.py: IP pool 600 per 5 s with a product share of 0.5. An HTTP 403 stops every Bybit REST call for 600 s and raises VENUE_DOWN. Rate headers X-Bapi-Limit*.
- outcomes.py: the read retCode table (10002 time, 10006 rate, 10009/10024 region, 10016 server, and so on) mapped to the L0 OutcomeClass.
- parse_instruments.py:
  - output: ContractRecord(BYBIT_LINEAR) plus InstrumentRiskSpec;
  - admit: LinearPerpetual, quote USDT, status Trading, not PreLaunch or isPreListing;
  - exclude: USDC perpetuals and LinearFutures;
  - family per MV2;
  - fundingInterval in minutes; launchTime as onboard_ms; leverageFilter.
- parse_market.py: tickers (mark, index, funding rate, nextFundingTime, fundingIntervalHour, bid1/ask1, turnover24h, openInterest); books; klines; funding history; risk-limit tiers as BracketTable(NOTIONAL, with mmDeduction).
- market_client.py: the public REST port.
- stream_catalog.py and stream_codec.py: topics tickers.{s}, orderbook.{1|50}.{s}, publicTrade.{s}, allLiquidation.{s}, kline.{i}.{s}; decoding to DecodedFrame variants; tickers deltas merged (an omitted field means unchanged).

Tests:
- tests/unit/adapters/bybit/ with LA-MV1 fixtures (README in the Phase 3 T8 style);
- the 798-row admission count on the full capture (scratch-trimmed to rules);
- pagination by cursor.

Mutations:
- M7-1 PreLaunch admitted;
- M7-2 fundingInterval assumed to be 480;
- M7-3 a tickers delta overwrites with null;
- M7-4 a 403 does not stop the pool.

Acceptance: GATE (a), (b). MV_GRANTS gains exactly the settings.py SCOPE-URL rows, pinned.

Must NOT: sign anything; name a write path; open a private route.

---------------------------------------------------------------------------------------------------
### MV8 OKX public read adapter (L; gate a, b; new package files; worktree-eligible)
Slot: after MV7.

Files, src/trader/adapters/okx/: the same shape as MV7.
- settings.py:
  - https://openapi.okx.com (recommended since 2026-05-20, DOC changelog);
  - wss://ws.okx.com:443 /ws/v5/public and /ws/v5/business, never port 8443;
  - instType SWAP.
- endpoints.py:
  - /api/v5/public/time, instruments, funding-rate (instId=ANY), funding-rate-history, open-interest, mark-price, price-limit, position-tiers;
  - /api/v5/market/tickers, books, candles, history-candles, trades;
  - /api/v5/system/status.
- budget.py: 2-second windows per endpoint (tickers 20 per 2 s per IP, and so on); 50011 back-off; 3 WS connects per second per IP.
- parse_instruments.py:
  - admit: settleCcy USDT, ctType linear, state live, ruleType normal;
  - contract_value = ctVal x ctMult; QuantityUnit CONTRACT_LINEAR;
  - lotSz and minSz in contracts; maxMktSz, maxLmtSz, maxLmtAmt;
  - instCategory gives the family (1 = crypto, otherwise UNKNOWN);
  - upcChg (pending tick and lot changes) kept;
  - instIdCode kept for the WS order path later.
- parse_market.py: tickers (volCcy24h x last = 24 h USD volume); funding with interval = nextFundingTime − fundingTime; position tiers as BracketTable(QUANTITY); price limits.
- stream_codec.py: tickers, bbo-tbt, books5, books, trades, mark-price, funding-rate, liquidation-orders (instType SWAP), candles on business.

Tests: LA-MV1 fixtures plus the LIVE okx-evidence captures (trimmed).

Mutations:
- M8-1 sz read as coins;
- M8-2 a pre_market rule admitted;
- M8-3 port 8443 in settings;
- M8-4 funding interval constant.

Acceptance: GATE (a), (b).

Must NOT: sign; name a write path.

---------------------------------------------------------------------------------------------------
### MV9 Bybit signing and key and account reads (M; gate a, b; arm64)
Slot: after MV7 and MV2.

Files: src/trader/adapters/bybit/signing.py and key_reads.py; tests.

Public names: BybitRequestSigner (RSA or HMAC), bybit_sign_payload, read_key_permissions, read_account_modes.

Behaviour:
- Payload = timestamp + apiKey + recv_window + (the sorted query string exactly as sent | the JSON body) (DOC v5/guide; the pybit order rule).
- RSA: PKCS#1 v1.5, SHA-256, base64, plus X-BAPI-SIGN-TYPE 2. HMAC: lower-case hex.
- The timestamp comes from the Bybit ClockOffsetEstimator (/v5/market/time), minus venue.bybit.sign_bias_ms (100). Signing is REFUSED while the offset is unknown, as signing.py already does. Bybit accepts only server − recv_window ≤ ts < server + 1000; the dev PC was measured 1.12 s ahead (LIVE).
- recv_window: venue.bybit.recv_window_ms.read 5000, .write 3000 (class C).
- Key reads: GET /v5/user/query-api gives KeyPermissions; GET /v5/account/info gives unifiedMarginStatus 5 or 6 and marginMode; position mode comes from /v5/position/list (positionIdx).

Tests: DOC-derived known-answer vectors; RSA verify with the public half; clock refusal; MV2 verdict wiring.

Mutations:
- M9-1 the local clock used for signing;
- M9-2 unsorted query;
- M9-3 the hex/base64 swap;
- M9-4 signing allowed with an unknown offset.

Acceptance: GATE (a), (b).

Must NOT: hold a secret outside core's vault path; add a write path.

---------------------------------------------------------------------------------------------------
### MV10 OKX signing and key and account reads (M; gate a, b; arm64)
Slot: after MV8 and MV2.

Files: src/trader/adapters/okx/signing.py and key_reads.py.

Behaviour:
- Signature = Base64(HMAC-SHA256(secret, ts + METHOD + requestPath?query + body)), with ts in ISO-8601 UTC milliseconds (DOC L1824-1877). The headers include OK-ACCESS-PASSPHRASE.
- 30 s tolerance (50102); the time comes from the /api/v5/public/time estimator.
- WS login signs unix-seconds + "GET" + "/users/self/verify" (DOC L2030-2040); it is used only in MV19.
- Key reads: GET /api/v5/account/config gives KeyPermissions and AccountModes. GET /api/v5/account/subtypes pins the funding, fee and liquidation bill codes (U-12).

Mutations:
- M10-1 a non-UTC timestamp;
- M10-2 query omitted from requestPath;
- M10-3 the passphrase unsigned or unchecked.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### MV11 FakeBybit and FakeOKX, read side (L; gate a; tests only)
Slot: after MV10.

Files:
- NEW tests/contract/venue/bybit_venue.py, bybit_server.py, bybit_wire_facts.py;
- the same three for okx;
- faults.py extended;
- test_fake_fidelity_bybit.py and test_fake_fidelity_okx.py (read rows; each row cites a DOC URL and section or a named switch);
- test_fake_determinism.py extended (PYTHONHASHSEED 0, 1, 4242).

Behaviour: independent wire truth models (loopback HTTP/TLS and WS) sharing no code with src except the transport seam types and L0 models.
- FakeBybit:
  - signing and window rules;
  - 10002, 10003, 10004, 10005, 10006 (with headers), 10009, 10010, 33004;
  - the 600 per 5 s IP limit, then 403 and a 10-minute ban;
  - the query-api shape; UTA wallet; public topics, ping, 10-minute idle cut.
- FakeOKX:
  - signing, 50102, 50105, 50111, 50113, 50101, 50110, 50119;
  - the 14-day inactivity expiry (switch INACTIVITY_EXPIRY);
  - the config shape; 30 s idle cut; 480 subscribe operations per hour.
- Every /v5/asset, /v5/user write and /api/v5/asset path is recorded as FORBIDDEN_CALLED.
- Fault names: those of FakeBinance plus KEY_EXPIRE, KEY_INACTIVITY_EXPIRE, REGION_RESTRICT, ACCOUNT_MODE_FLIP, PASSPHRASE_WRONG, MAINTENANCE.

Meta-mutations, killed by the fidelity files:
- FB-05 no IP ban;
- FB-06 expiredAt ignored;
- FB-07 ts = server + 1000 accepted;
- FO-03 a 31 s skew accepted;
- FO-04 the passphrase unchecked;
- FO-06 no inactivity expiry.

Acceptance: GATE (a). About 90 read rows per venue.

---------------------------------------------------------------------------------------------------
### MV12 Venue market hubs and VenueMarkets (L; gate a, b; arm64, perf; main tree)
Slot: S5, after LX-V (core service) and MV11, beside OP-4.

Files:
- NEW src/trader/marketdata/venue/{session.py, state.py, scan.py, verdicts.py, markets.py};
- core wiring in trader.sys.service;
- `ctl market --venue bybit|okx`;
- the early portal hook (three venue cards, public data).

Public names: LinearVenueHub, VenueScanPoller, VenueMarkets, venue_markets(registry).

Behaviour:
- One hub per venue. It reuses MarketStateStore, MarketViewImpl, publisher, candle_store and clock_sync where they fit (the engineer confirms each and records the reuse).
- Watch set at most venue.<v>.watch_max (40): held positions, armed or admitted plans, top of the ranking, and every liquid venue-only coin.
  - Bybit: tickers.{s} (100 ms);
  - OKX: tickers plus bbo-tbt;
  - depth for at most venue.<v>.depth_set_max (10) armed or held symbols (Bybit orderbook.50, OKX books5), synced by MV6;
  - conflated into MarketView at venue.<v>.conflate_hz (5).
- Scan poller: one all-instrument tickers request every venue.<v>.scan_poll_s (60), plus OKX funding-rate?instId=ANY every 60 s. It gives 24 h volume, spread, funding, OI and marks for the coin map and eligibility.
- Instruments refresh daily and on events; tier tables daily.
- Per-venue data-quality verdicts reuse market_quality.py.
- The clock estimator per venue.
- Gzip on the scan responses if the transport supports Accept-Encoding; measured and recorded (U-17).
- Recording: the watch set's tops, funding and marks at 1 Hz, gzip JSONL, pruned after 90 days (readme :152 Q3 rule), for cost calibration.

Keys (class C): venue.<v>.watch_max 40, depth_set_max 10, conflate_hz 5, scan_poll_s 60, record.tops_hz 1.

Tests:
- hub with FakeBybit and FakeOKX streams;
- reconnect;
- coin-map integration;
- arm64 perf: 1,400 messages a second for 60 s with core loop lag p99 ≤ 20 ms (P10 target) and CPU recorded.

Mutations:
- M12-1 conflation off;
- M12-2 a stale top published as fresh;
- M12-3 the scan poller exceeds its budget.

Acceptance:
- GATE (a), (b);
- he runs `ctl market --venue bybit` and `--venue okx` on the router (public data);
- the CPU and memory numbers go into the run note.

Must NOT:
- change the Binance MarketHub (trader/marketdata/session.py and its jobs);
- subscribe the full universe over WebSocket.

---------------------------------------------------------------------------------------------------
### MV13 Announcements and listings reader, three venues (M; gate a, b; main tree)
Slot: after MV12, before OP-9.

Files:
- NEW src/trader_domain/announcements.py;
- src/trader/adapters/bybit/announcements.py and okx/announcements.py;
- src/trader/adapters/binance/listing_reads.py (futures plus spot exchangeInfo diffs, keyless);
- NEW src/trader/intel/venue_events.py.

Public names: VenueEvent {venue, coin | None, kind (LISTING_NEW, DELISTING, PERP_NEW, MAINTENANCE, LAUNCHPOOL, OTHER), title, url_text, published_ms, source}, merge_events, VenueEventReader.

Behaviour:
- Bybit /v5/announcements/index (locale en-US) every venue.events.poll_s (60).
- OKX /api/v5/support/announcements every 60 s (limit 5 per 2 s).
- Instrument-list diffs of every segment, plus spot listing diffs of the three venues.
- Events are deduped, mapped to coins by the coin map, recorded, and given to the brain pack and OP9 candidates. SL-C4 becomes cross-venue and FORWARD_ONLY.
- Binance: official listing diffs only (P10 K32).

Keys (class C): venue.events.poll_s 60.

Tests: fixtures; dedupe; coin mapping; the static rule "no spot order path".

Mutations:
- M13-1 a URL fetched;
- M13-2 an event not mapped across venues.

Acceptance: GATE (a), (b).

Must NOT: follow URLs; use an unofficial Binance announcement API; create any spot order code.

---------------------------------------------------------------------------------------------------
### MV14 Risk across venues: the aggregate layer (M; gate a, b; main tree)
Slot: between P4 R11 and P4 R12. R4-R11 have carried the scope parameter per AMENDMENT 5.

Files:
- NEW src/trader_domain/risk_aggregate.py;
- edits in the decide() composition (risk_engine L0 module per P4 names) and trader/risk (application);
- the P4 property files (the multi-venue properties are APPENDED to P4's three files; no new file).

Behaviour (4.4):
- decide = min(venue layer on E_v, aggregate layer on E_agg);
- the stale-venue rule MV-0;
- the one-bet rule; the manual lock on the coin; the FAST budget across venues;
- scoped trips with ESCALATION and CONTAGION;
- binding_scope in LimitUse and RiskVerdict;
- the C26 pause on a withdraw-permission event;
- NavLedger flows across venue activation and removal.

Keys (class H unless said):
- risk.limits.agg.one_venue_per_underlying true;
- risk.limits.agg.venue_drawdown_escalation 2 (1..3, smaller is tighter), with window risk.inv.agg.escalation_window_s 604800 (C);
- risk.limits.agg.contagion_resume_multiplier 0.5;
- exec.manual.lock_scope UNDERLYING (enum {SYMBOL, UNDERLYING}, UNDERLYING is tighter);
- venue.<binance|bybit|okx>.trading_enabled (bool; the portal switch; new namespace venue.*);
- tighter_or_equal direction rows for each (P4 R2 law).

Tests (Fraction oracles; books built by construction with 1-3 venues, E_v from 10 to 1e6, multiplier coins, stale flags):
- MVP-1 no aggregate or venue cap is ever exceeded by splitting (with a 3-venue x 20-concurrent RK-T06 variant);
- MVP-2 split invariance;
- MVP-3 one bet;
- MVP-4 unknown shrinks and never trips;
- MVP-5 scopes, with the inverse property that risk reduction always passes;
- MVP-6 flow neutrality;
- MVP-7 identity.
- Goldens: venue latch against aggregate latch at the exact boundary; the NAV activation example; one UNKNOWN venue holding BTC (BTC refused everywhere, ETH allowed); escalation at the 2nd trip.

Mutations:
- M14-1 aggregate layer skipped;
- M14-2 stale equity counted;
- M14-3 another venue's reservations ignored;
- M14-4 lock keyed by (book, venue);
- M14-5 FLATTEN on estimated equity;
- M14-6 a venue trip blocks another venue;
- M14-7 NAV ignores flows;
- M14-8 one-bet default false;
- M14-9 escalation off by one;
- M14-10 contagion applied to the tripped venue itself.

Acceptance: GATE (a), (b); P4 R0-R11 goldens unchanged with Binance alone.

Must NOT: size on E_agg; give hedge credit across venues.

---------------------------------------------------------------------------------------------------
### MV15 Two-leg intents in the Risk Engine (M; gate a; main tree)
Slot: after P4-V (committed), S2 beside LE-0/BT-0.

Files: NEW src/trader_domain/two_leg.py; risk_intent.py (append-only TwoLegIntent); risk engine decide_two_leg; tests.

Public names: TwoLegIntent, LegSpec, LeggingRisk, decide_two_leg, TwoLegVerdict.

Behaviour (4.7):
- each leg is judged as an independent intent in both layers;
- legging risk must fit the first leg's per-trade risk;
- per-leg leverage cap and liquidation distance;
- the C8 exception only inside one TwoLegIntent;
- authority kind TWO_LEG covering both legs' reference symbols and sides;
- the verdict approves both legs or neither.

Keys (class H): two_leg.leg_timeout_ms 2000, two_leg.max_leverage 2 (at most risk.limits.max_leverage), two_leg.min_liq_distance 0.40, two_leg.max_divergence 0.01, two_leg.unknown_hold_s 900, two_leg.margin_exit_multiple 2.

Tests: gross counting; both-or-neither; legging-risk oracle; the authority property.

Mutations:
- M15-1 hedge credit;
- M15-2 one leg approved alone;
- M15-3 legging risk ignored.

Acceptance: GATE (a).

Must NOT: change any existing intent id or golden (append-only).

---------------------------------------------------------------------------------------------------
### MV16 FakeBybit and FakeOKX, write side (L; gate a; tests only)
Slot: after P5 E6 (the FakeBinance pattern) and MV11.

Behaviour, appended to the MV11 models.

FakeBybit:
- order/create is ASYNCHRONOUS (ACK_LAG; the state appears later);
- orderLinkId at most 36 characters; a duplicate gives 110072;
- Market becomes IOC within the slippage limit; a PostOnly that would cross is Cancelled later (EC_PostOnlyWillTakeLiquidity);
- reduceOnly never grows a position;
- conditional orders:
  - triggerPrice, triggerDirection, triggerBy;
  - NO margin reserved, so a conditional order is cancelled at trigger if margin is short;
  - closeOnTrigger;
  - at most 10 per symbol;
- tpslMode Full or Partial; 110043 leverage unchanged;
- position-level trading-stop and trailing;
- the private topics order, execution, position and wallet, with duplicate Filled messages possible.

FakeOKX:
- clOrdId at most 32 alphanumerics, else 51000; duplicate 51016;
- reduceOnly only in net mode, and rejected (not trimmed) when larger than the position;
- sz in contracts (51121, 51020);
- price band 51006;
- 51149 and 50004 are INDETERMINATE;
- the order-algo conditional, oco and move_order_stop types;
- "a net conditional with TP and SL runs only the SL" (DOC L16713);
- attachAlgoOrds live only after the parent fills;
- 2-hour retention of unfilled cancelled orders;
- the orders channel without a snapshot; the positions channel with snapshots;
- orders-algo on the business URL;
- expTime rejection;
- UNVERIFIED switches: CLOSEFRACTION_RULE, CAA_CANCELS_ALGOS, MARKET_REST_AT_BAND, TRIGGER_IN_NET_MODE (51298).

Meta-mutations, killed:
- FB-01 duplicate orderLinkId accepted;
- FB-02 reduceOnly grows the position;
- FB-03 ack equals FILLED;
- FB-04 trigger direction ignored;
- FO-01 a 33-character clOrdId accepted;
- FO-02 reduceOnly in long_short_mode accepted;
- FO-05 sz read as coins.

Acceptance: GATE (a); about 90 more rows per venue.

---------------------------------------------------------------------------------------------------
### MV17 Bybit trade face, write table, recon reads, licence row (L; gate a, b; arm64)
Slot: after P5 E8 (and E7 bodies), MV16.

Files, src/trader/adapters/bybit/: trade_endpoints.py (WRITE_TABLE), trade_face.py (VenueWrites), recon_reads.py (VenueReads), parse_trade.py, outcomes.py (write classes); the license row.

Mapping from the P5 vocabulary:
- entry = Limit + IOC with a price cap inside the price-limit band;
- GTX = PostOnly (PAPER and SIMULATION only until the venue's drill, U2);
- GTD = the engine's time-to-live;
- protective STOP_MARKET = Market + triggerPrice + triggerDirection + triggerBy MarkPrice + reduceOnly + closeOnTrigger + our orderLinkId;
- TP = the opposite direction;
- trailing = the position-level trailingStop, ADDITIONAL to the fixed stop (P5 AMENDMENT 1);
- attached stopLoss on the entry only when the drill proves it (capability attached_stop = UNPROVEN until then), with INV-01 verification always;
- smpType CancelTaker on entries and CancelMaker on reduces;
- set-leverage buy = sell (110043 = success);
- ack_semantics ASYNC_ACCEPT: retCode 0 gives ACCEPTED_PENDING until the order stream or a query by orderLinkId confirms.

Write outcome classes (DOC docs/v5/error):

| Class | Codes |
|---|---|
| rejected, resend after fixing | 10001, 10002 (clock re-sync), 10006, 10018, 110003, 110004, 110007, 110012, 110017, 110094 |
| alarm and HALT | 10003, 10004, 10005, 10007, 10009, 10010, 10024, 10027, 10028, 33004 |
| state conflict, query by id | 110001, 110008, 110010, 110072 |
| indeterminate | 10000, 10016, 110079, HTTP 5xx, timeouts |
| no-op success | 110025, 110026, 110043 |

Recon reads:
- order/realtime (open plus the last 500 closed, by orderLinkId);
- order/history (7-day windows; unfilled cancels for 24 h);
- execution/list;
- position/list?settleCoin=USDT;
- wallet-balance (coin USDT fields in isolated mode);
- transaction-log type SETTLEMENT (funding);
- open orders AND conditional orders are both read, or the read fails.
- These reads get EXACT grant rows, because the K5 regex catches v5/order/*.

Budget lanes per UID (DOC rate-limit):
- create, amend and cancel 10/s each; 50% is reserved for reduce-only and cancels;
- batch size 10 (the 20-or-10 conflict is UNVERIFIED);
- settings 10/s; reads 50/s.

MV_GRANTS: SCOPE-TRADE "defines" in trade_face.py; SCOPE-STREAM literals in trade_endpoints.py and recon_reads.py; exact rows, pinned.

Tests: VenueContractSuite on FakeBybit; outcome table; the async-ack state machine.

Mutations:
- MV-M45 ack treated as FILLED;
- M17-1 the conditional store not read;
- M17-2 the trailing stop replaces the fixed stop;
- M17-3 a 403 not stopping writes;
- M17-4 smpType missing.

Acceptance: GATE (a), (b). Every write is NOT_SENT without VenueLicence(BYBIT).

Must NOT: grant cancel-all or any mode, asset or account path (MV22 owns the mode-setup grants); widen the Binance WRITE_TABLE.

---------------------------------------------------------------------------------------------------
### MV18 OKX trade face, write table, recon reads, licence row (L; gate a, b; arm64)
Slot: after MV17.

Mapping:
- entry = ordType ioc with px capped inside [sellLmt, buyLmt];
- tdMode isolated;
- sz = floor(base / contract_value / lotSz) x lotSz, at least minSz;
- clOrdId as in the P5 AMENDMENT 4 grammar;
- a constant tag (at most 16 alphanumerics) for foreign-order detection;
- stpMode cancel_taker on entries and cancel_maker on reduces;
- expTime header = the plan's not_after (the P5 horizon);
- post_only only after the drill;
- protective stop = order-algo conditional: slTriggerPx, slOrdPx −1, slTriggerPxType mark, reduceOnly true, sz (QUANTITY cover); closeFraction 1 only when CLOSEFRACTION_RULE is VERIFIED;
- NEVER TP and SL in one net conditional order (separate orders or oco);
- trailing = move_order_stop, additional;
- emergency close = optimal_limit_ioc reduce-only (the band edge; U-9);
- set-leverage {lever, mgnMode isolated, instId};
- per-item sCode for single and batch orders.

Outcome classes (DOC L54081-56500):
- indeterminate: 50001, 50004, 50013, 50026, 51054, 51149, unknown codes;
- state conflict: 51016, 50071, 51400, 51503, 51603;
- rejected: 51000, 51001, 51006, 51008_*, 51004_*, 51020, 51121, 51101-51107, 51169, 51170, 51205, 51206, 51022, 54031, 54094, 51155, 59113;
- auth/clock and HALT: 50102, 50110, 50111-50114, 50105, 50100, 50119, 51024, 50027-50029;
- rate: 50011, 50061.

Recon:
- orders-pending; algo pending per ordType (conditional, oco, move_order_stop, trigger), and ALL must succeed;
- fills and fills-history; positions; balance; bills;
- ABSENT decided by fills (2 h retention).

Mutations:
- MV-M44 a "-" in clOrdId;
- M18-1 TP+SL in one net conditional;
- M18-2 one algo ordType skipped in recon;
- M18-3 sz in coins;
- M18-4 price outside the band sent.

Acceptance: GATE (a), (b). Every write is NOT_SENT without VenueLicence(OKX).

---------------------------------------------------------------------------------------------------
### MV19 Bybit and OKX private streams (M; gate a, b; arm64)
Slot: after P5 E9 and MV18.

Files: */user_stream.py; StreamRoute private members (Bybit /v5/private; OKX /ws/v5/private and the business login), each with a SCOPE-STREAM row.

Behaviour:
- Bybit:
  - auth op ["key", expires, sign over "GET/realtime"+expires]; HMAC per the DOC; RSA on WS is UNVERIFIED (U-2), and the fallback is the HMAC key;
  - topics order, execution, position, wallet; max_active_time 600; ping every 20 s.
- OKX:
  - login per connection;
  - orders (no snapshot), positions (snapshots), balance_and_position, account;
  - orders-algo on business;
  - at most 30 connections per private channel.
- Both: buffer events, then the start-sequence REST reads (the E9 rule); normalise to UserEvent.
- Bybit duplicate Filled messages are deduped by execId.

Mutations:
- M19-1 events applied before the REST read;
- M19-2 a duplicate execution applied twice;
- M19-3 the OKX business login missing (algo updates lost).

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### MV20 Venue profiles in VenueCore, SimExchange and PaperVenue (M; gate a)
Slot: after P5 E10 (and before E15, which consumes it).

Files: NEW src/trader_domain/venue_profile.py; VenueCore and SimExchange edits per P5 names.

Behaviour, VenueProfile per segment:
- fee source; funding interval source;
- quantity unit and contract_value;
- liquidation model;
- capabilities;
- price band rule (OKX), slippage protection (Bybit market orders), no GTD on Bybit and OKX;
- conditional orders without margin (Bybit);
- the 2-hour unfilled-cancel retention (OKX).
PaperVenue v1 (E15) runs one instance per VenueId on keyless public data.

Mutations:
- M20-1 GTD accepted on Bybit;
- M20-2 OKX price outside the band filled.

Acceptance: GATE (a).

---------------------------------------------------------------------------------------------------
### MV21 Multi-venue composition, per-venue recon and start sequence (L; gate a, b, c; arm64, container)
Slot: after P5 E17. Binance critical path.

Files: NEW src/trader/sys/venues/registry.py; trader.sys.service composition; the P5 recon, start and AccountReader wiring.

Public names: VenueRegistry, VenueBundle, build_registry.

Behaviour:
- Engines get ports from the registry only (AR-R-01-ENG unchanged).
- Per venue: RateGovernor, ClockOffsetEstimator and K3 gate (Bybit alarm 500 ms; OKX alarm 5 s), Recon, Guard jobs, private stream, circuit breakers.
- Start sequence: S0-S4 global; S5-S8 per venue IN PARALLEL (a stuck venue never delays another venue's protection); S9 restores per-venue then aggregate risk state; aggregate entries open once every CONNECTED venue has passed S8 or been marked UNKNOWN.
- AccountReader per venue feeds RiskInputs.accounts.
- Locks per (venue_id, symbol); the book lock stays per BOOK.
- Venue I/O never blocks core's loop.

Tests:
- three-venue start with one venue stuck (protection on the others within the deadline);
- kill -9 at each state.

Mutations:
- M21-1 serial start;
- M21-2 a shared governor across venues;
- M21-3 an UNKNOWN venue's exposure dropped.

Acceptance: GATE (a), (b), (c).

---------------------------------------------------------------------------------------------------
### MV22 Venue connect, core side (L; gate a, b, c; arm64, container)
Slot: after MV21, LX L6 (batch mutation, LA-MV4) and LX L9. Binance critical path (its vau_).

Files:
- NEW src/trader/admin/vault/intake.py (exactly ONE SCOPE-CRED grant "imports cryptography");
- NEW src/trader/sys/venues/supervisor.py, polls.py, countdown.py, mode_setup orchestration;
- src/trader/adapters/{bybit,okx}/mode_setup.py (exact write grants: Bybit /v5/position/switch-mode and /v5/account/set-margin-mode; OKX /api/v5/account/set-position-mode and /api/v5/account/set-isolated-mode);
- admin_wire schemas and handlers for the venue.* verbs;
- the L9 wrappers `trader-vault venue connect <venue>` and `trader-vault key generate bybit`.

Verbs (audit row before the effect):

| Verb | Kind | Peers | Confirmation |
|---|---|---|---|
| venue.status | read | 0, 1002, 1003 | none |
| venue.trading.set {venue, on/off}, venue.trading.set_all | OFF risk-reducing; ON authority bounded by lva_ | 0, 1002 (OFF also 1003) | ON one confirmation showing the venue package; OFF one click |
| venue.close_all {venue} | risk-reducing | 0, 1002 | one, listing positions, notional and estimated cost |
| venue.key.begin {venue, mode GENERATE or SEALED, purpose CONNECT or RENEW} | credential intake | paired 1002, 0 | none |
| venue.key.submit {intake_id, key_id or envelope} | credential intake | paired 1002, 0 | none |
| venue.key.cancel, venue.key.selftest | admin | 1002 | none |
| venue.recheck | admin | 0, 1002 | none |
| venue.account.confirm_change | authority | 0, 1002 | one, showing the old and new masked ids |
| venue.disconnect | authority | 0, 1002 | typed, only when flat or after close_all |
| venue.drill.retry | admin (still needs brain consent) | 0, 1002 | one |

- 1003 deploy gets no key verb; 1000 and ai-* get none.
- Limits: venue.key.begin at most 5 per 10 minutes per device; 5 failed submits lock the device for 900 s.

Behaviour:
- GENERATE:
  - Binance Ed25519, Bybit RSA-2048 (KeyManager);
  - the reply carries ONLY the public PEM (full and body-only, U-1) and the fingerprint;
  - he pastes the key id back.
- SEALED: section 4.6, with values stored as _next.
- CHECKING runs:
  - a signed read;
  - KeyPermissions (MV2) and AccountModes;
  - the account fingerprint, pinned and shown masked;
  - private stream auth;
  - a full reconciliation;
  - the response-shape fingerprint (values-free field paths and types, written to /data/state/venue_shapes/<venue>.json and compared with the Fakes; a missing required field gives SCHEMA_DRIFT_BLOCKING).
- Activation is one vault batch: _next becomes active and the old entries are deleted. The signer swaps at a safe point (no order of that venue in SENT or UNKNOWN; the protection lane keeps the old key until the swap). The old key at the exchange gets ONE reminder e-mail, because the program cannot delete it (Bybit delete-api needs transfer or withdraw permission).
- Mode setup (C4): only after the live lock and the venue licence exist; only flat with no orders; once; audited; read back. Failure gives BLOCKED_MODE with the one fix in plain words.
- Polls:
  - permissions every recon.poll_s.api_permissions (900 s);
  - Bybit expiry daily from expiredAt and deadlineDay;
  - OKX keepalive: an authenticated REST read every venue.okx.key_keepalive_h (6) even while PAUSED or READY;
  - after an outage, days since the last authenticated call: 7 or more is IMMEDIATE, 14 or more is URGENT.
- The switch turns ON by itself after a successful connect (readme :157).
- MV22 builds the vau_ minting function and records the A1-A8 evidence. The vau_ itself is minted only after A9, the drill, which MV29 adds. A renewal through the portal re-mints it without a new drill unless the account or the signing algorithm changed.
- The C26 rule.

Keys:
- class H: sec.venue.key_intake_ttl_s 600, sec.venue.key_intake_max_per_10min 5, sec.venue.key_intake_max_failures 5, sec.venue.key_intake_lockout_s 900, venue.<v>.allow_mode_setup true, notify.venue_down.after_s_with_positions 300, notify.venue_down.after_s_flat 900;
- class C: venue.okx.key_keepalive_h 6, venue.bybit.sign_bias_ms 100.

Tests:
- intake: canary through the reference sealer, absent from portal logs, frames and SSE;
- replay, TTL, AAD and device binding;
- the batch swap under a kill;
- permission flip mid-LIVE;
- account swap;
- countdown on the ManualClock.

Mutations:
- MV-M02 intake accepted twice;
- MV-M03 TTL removed;
- MV-M04 AAD without the venue;
- MV-M09 decrypt before CONSUMED;
- MV-M10 Bybit Withdraw passes;
- MV-M15 the poll disabled;
- MV-M16 an account change accepted silently;
- MV-M26 a Bybit connect voids the global lva_;
- MV-M50 the countdown from createdAt;
- MV-M51 the OKX keepalive off while PAUSED;
- M22-1 mode setup while not flat.

Acceptance: GATE (a), (b), (c).

Must NOT:
- return a secret from any verb;
- serve an AI peer;
- write the account level;
- write any mode outside mode_setup.

---------------------------------------------------------------------------------------------------
### MV23 Two-leg coordinator (L; gate a, b; arm64)
Slot: after MV22 (needs P5 E14 execution tools and the registry).

Files: NEW the Phase 5 execution package's two_leg.py (per P5 names); journal rows; tests.

Public names: TwoLegCoordinator, LegState.

Behaviour (4.7):
- the thinner leg first;
- the second leg for exactly the filled quantity within leg_timeout_ms;
- shortfall unwound by role lgu (SYSTEM, reduce-only, never waiting for a brain);
- the coupled exits, divergence exit, unknown-venue hold, margin-drift exit and funding-change re-evaluation;
- each leg has its own exchange-side stop, verified (INV-01);
- deterministic ids; restart replay;
- works in SIMULATION, PAPER and LIVE.

Tests: FakeBinance (SL-C2 perpetual against quarterly) and FakeBybit plus FakeOKX (SL-C7); partial fills; timeout; ADL on one leg; a venue down mid-legging.

Mutations:
- M23-1 the unwind waits for a brain;
- M23-2 the coupled close missing;
- M23-3 the second leg sized by the order rather than the fill.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### MV24 Three-venue campaign and real-kill tests (M; gate a, b, c; container)
Slot: after P5 E19 and MV16-MV23; before P5 H1. The P5 H1-H5 adversaries then cover all three Fakes.

Files: NEW tests/sim/test_three_venue_campaign.py; exit keys.

Scenarios:
- C-MV-01 Bybit connected after GO LIVE: drill, TRADING, the lva_ unchanged;
- C-MV-02 OKX key renewed with positions open: protection never lapses, and the old key is never used after the swap;
- C-MV-03 a Bybit 403 ban: the others keep trading; VENUE_DOWN after 300 s;
- C-MV-04 OKX withdraw flip: entries paused on every venue, OKX NEEDS_YOU, no SYSTEM resume;
- C-MV-05 kill -9 with positions on three venues;
- C-MV-06 a foreign order on a held Bybit symbol;
- C-MV-07 Bybit expiredAt countdown;
- C-MV-08 two BTC longs refused as two bets;
- C-MV-09 Bybit switched OFF with a position: managed until closed;
- C-MV-10 a drill step fails: emergency close, no vau_;
- C-MV-11 OKX router off for 15 days: 50119 on resume gives NEEDS_YOU;
- C-MV-12 a two-leg carry with one venue going UNKNOWN.

Exit keys:
- duplicate_orders 0;
- unprotected_after_recovery 0;
- misrouted_requests 0 (every request host equals the intent's venue);
- forbidden_calls 0 on every Fake;
- canaries absent from every log.

Acceptance: GATE (a), (b), (c).

---------------------------------------------------------------------------------------------------
### MV25 Routing in the trigger path (L; gate a, b; arm64, perf)
Slot: after OP-11, before OP-13. Binance critical path (single-venue degenerate path from day one).

Files: NEW src/trader/intel/route.py; OP11 fire-path edit; the tx1 RouteRecord column (P5 E4 migration step owned here); MissedLedger NO_ROUTE.

Behaviour:
- assemble the VenueCandidates from VenueMarkets, the VenueRegistry states and P4's own functions (liquidity, minimums, liquidation, headroom);
- choose_venue;
- intent_of_plan with the venue;
- one fallback rule;
- RouteRecord in tx1;
- scores for armed coins precomputed every 1 s;
- PreparedEntries per (reference symbol, venue) for OP13;
- manual orders name their venue and are never routed (FN6 and FN7 hand-off: the Trade page venue selector).

Tests:
- single-venue equivalence (Binance-only gives byte-identical intents except the segment field);
- three venues on Fakes;
- arm64 perf: the fire path stays inside the readme :150 local budget (p99 < 1 ms including the route lookup);
- exactly 2 fsyncs from trigger to dispatch (P10 L-1).

Mutations:
- M25-1 RouteRecord in a separate fsync;
- M25-2 a stale score used at fire;
- M25-3 a route to an excluded venue;
- M25-4 two dispatches on fallback.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### MV26 Scout over three venues; coins listed only on Bybit or OKX (M; gate a, c; container)
Slot: after OP-8 and MV25.

Behaviour:
- the OP8 keyless scout hosts the venue scan pollers (the same component as MV12, moved by configuration, not by code);
- it ranks venue-only coins with the venue's own bars;
- a venue-only coin reaches a brain only when the coin map is clean (not ALIAS_SUSPECT), its history meets the P4 statistics minimum and the liquidity limits pass;
- the signal venue for such a coin is its own venue.

Mutations:
- M26-1 an ALIAS_SUSPECT coin ranked;
- M26-2 a venue-only coin with STATS_UNAVAILABLE armed.

Acceptance: GATE (a), (c).

---------------------------------------------------------------------------------------------------
### MV27 Lab and learning across venues (L; gate a, b)
Slot: after BT-10 and BT-12 (and LE-6); before BT-16.

Behaviour:
- import the Bybit and OKX mirrors (/data/archive/<venue>/, written by .cache/venues/venues.py when the lead deploys it) through BT-5/BT-6 with venue survivorship;
- cost and latency models per venue (BT-9) and LabVenue with VenueProfile (BT-10);
- cross-venue confirmation: OTHER_VENUE_CANDIDATE becomes promotable with venue_scope = the venues where it passed (LE12), and the route is restricted to that scope;
- SL-C7 XV-CARRY spec:
  - enter when E_carry = λ·[Σ f̂_S − Σ f̂_L]·Q·P over H ∈ {24, 48, 72, 168} h ≥ k_c·C_rt2, with λ = 0.5 and k_c ∈ [2, 4] (default 3, raising it tightens);
  - C_rt2 = 4 taker fees + 2·(half spreads) + impact + the basis buffer;
  - the exits of 4.7;
- SL-C2 two-leg backtests and SIMULATION;
- LE: TrainingExample.segment and venue_id; L8 COST_MODEL per (venue_id, family, tercile), TIGHTEN fast and LOOSEN slow (at least 200 fills); L7 throttles per (venue_id, symbol).

Mutations:
- M27-1 Binance costs used for Bybit;
- M27-2 venue_scope ignored at routing;
- M27-3 a carry backtest with hedge credit.

Acceptance: GATE (a), (b).

---------------------------------------------------------------------------------------------------
### MV28 Portal: Exchanges page, connect wizard, per-venue alerts (L; gate a, c)
Slot: Phase 17 after FN4, FN12, FN13. Binance critical path (its card and switch).

Files: the dash pages exchanges and exchanges/connect; static/js/seal.mjs; notify kinds and Arabic templates (FN12 extension); the FN4 GO LIVE per-venue sub-rows; FN34 wizard step 2 "exchanges".

Page (readme :157):
- top: "تداول على الكل" and "أوقف الكل" (with one line saying how they differ from STOP LIVE), the total real balance per venue with its age, the per-coin one-bet exposure, and the aggregate rings;
- one card per venue:
  - the state chip and reason;
  - available balance "used in full by the bot", equity, today's net PnL after fees and funding, positions, per-venue limit use;
  - key: masked id, algorithm, created, expiry or inactivity clock, IP-bound;
  - permissions with their age;
  - drill status; write latency p50;
  - the TRADING switch; the KEY button (ربط or تجديد); "إغلاق كل شيء على هذه المنصة";
- no exchange branding (FN5 rule);
- the wizard in 3 steps per venue, with the checklist of his own steps;
- VENUE_LINKS with Copy;
- OKX: a "make a passphrase" button generates 24 characters in the browser to OKX's rule (DOC L48321).

Static rules:
- exactly ONE page (exchanges/connect) may hold sealed-secret inputs: never type=password; autocomplete=off, spellcheck=false, autocapitalize=off, autocorrect=off; cleared after sealing;
- the page refuses without crypto.subtle and shows the shell path;
- the three external links are pinned.

E-mail kinds (subject starts with the venue name; portal link only; never a key or account id):
- URGENT, re-sent every 6 h: VENUE_KEY_INVALID, VENUE_WITHDRAW_ENABLED, VENUE_PERMISSION_CHANGED, VENUE_ACCOUNT_CHANGED, VENUE_REGION_RESTRICTED, VENUE_OUTFLOW, VENUE_DOWN with positions after 300 s (it lists the venue-side stops and TPs), VENUE_DRILL_FAILED, VENUE_SCHEMA_DRIFT, VENUE_LIQUIDATION, VENUE_TOTAL_LOSS_STOP;
- IMMEDIATE: VENUE_CONNECTED, VENUE_DRILL_PASSED, VENUE_SWITCHED, VENUE_DOWN while flat after 900 s, VENUE_RECOVERED, VENUE_FOREIGN_ACTIVITY, VENUE_DEPOSIT, VENUE_OLD_KEY_DELETE_REMINDER, VENUE_MAINTENANCE, VENUE_DRAWDOWN_FLATTEN;
- key countdown at notify.key_age.notice_days [30, 14, 7, 3, 1] from the venue's own field.
- The daily e-mail gets a per-venue block plus the "if the router dies now" table per venue (FN28).

Tests: page goldens per state against tests/unit/dash/fake_core_venues.py; the WebCrypto known-answer test in the container leg only if Node is already in the image (no download), else Python vectors plus the on-device selftest at FN35.

Mutations:
- MV-M01 plaintext secret in a POST body;
- MV-M05 portal logs bodies;
- MV-M06 type=password or spellcheck true;
- MV-M07 a link from data;
- MV-M08 a key id in an e-mail;
- MV-M20 switch ON while NEEDS_YOU;
- MV-M23 "Stop all" voids the lva_;
- MV-M24 ON without confirmation;
- MV-M53 no venue name in the subject;
- MV-M54 withdraw-enabled classed IMMEDIATE.

Acceptance: GATE (a), (c).

---------------------------------------------------------------------------------------------------
### MV29 Automatic venue drill DR-9-V and venue licence rows (M; gate a, b, c; container)
Slot: Phase 19 beside FN29. Replaces DR-9 for Binance too. Binance critical path.

Runtime gate per venue: A1 key and signed read; A2 permissions PASS; A3 account pinned; A4 modes OK or set (C4); A5 private stream; A6 recon clean; A7 shapes OK; A8 lva_; A9 drill PASS; A10 vau_ minted, switch ON, TRADING.

DR-9-V:
- D0 preflight: A1-A8; flat on the drill symbol; spread at most the cap; estimated cost at most drill.v.max_fee_usd (0.5); brain DRILL consent (C5). With no brain, the venue waits, and an e-mail goes out after 24 h.
- D1 flat-protect probe: the venue's protective form placed far from the market while flat; the result recorded; read back by REST and stream; cancelled by id. This decides resting entries for that venue (U2).
- D2 entry: a capped IOC at the venue minimum on the most liquid symbol whose minimum fits the per-trade risk (OKX BTC about 8 USD; ETH elsewhere); role drl. The first OKX isolated order settles U-1 (K9).
- D3 protect-first: stop and TP verified within protect.verify_deadline_ms (5000), else emergency close and FAIL.
- D4 tighten the stop and cancel the TP by id.
- D5 reduce-only close; two flat reads; leftovers cancelled.
- D6 fills, fees and PnL equal the ledger exactly; this is the first real fee sample (it checks the OKX fee sign).
- D7 every transition seen on the stream.
- D8 recon clean; latency recorded (the first router RTT to Bybit and OKX).
- One automatic retry after 900 s for transient failures; otherwise NEEDS_YOU.
- Cost ESTIMATE 0.01-0.3 USD per venue.

MV-V rows: the verifiers write phase_gate rows MV-V-BN, MV-V-BY and MV-V-OK, from which VenueLicence is minted (4.6).

Mutations:
- MV-M30 drill without brain consent;
- MV-M31 size checked after placement;
- MV-M32 protect-first skipped;
- MV-M33 PASS with a failed step;
- MV-M34 more than one automatic retry;
- MV-M35 a GTC drill entry.

Acceptance: GATE (a), (b), (c).

=====================================================================================================
## 7. HARDENING ROUND (independent adversaries after MV29; each writes findings, a fix round follows)
=====================================================================================================

- HX-MV1 Split and identity adversary (Binance path):
  - split bets across venues and books;
  - multiplier and alias errors in the coin map;
  - reference-symbol price translation;
  - a trade_ref switching venue;
  - venue minimums crafted to bypass caps.
- HX-MV2 Isolation and fault adversary (Binance path):
  - a venue going UNKNOWN between verdict and tx1;
  - a 403 ban; a clock skew on one venue only;
  - a stuck start on one venue;
  - an announcement storm;
  - CPU saturation by venue feeds (loop lag).
- HX-MV3 Write-containment adversary across three venues:
  - every write path against its licence;
  - FORBIDDEN_CALLED on the three Fakes;
  - mode, asset, account and cancel-all paths;
  - signing on the wrong origin;
  - OKX GET /api/v5/trade/order versus the write literal.
- HX-MV4 Key-intake and secret adversary:
  - envelope replay and forgery;
  - canaries across logs, backups, packs and e-mails;
  - batch-swap atomicity under a kill;
  - permission flips; account swaps;
  - a passive portal compromise.
- HX-MV5 Duplicate-order and unknown-state adversary on FakeBybit (async ack, duplicate Filled) and FakeOKX (sCode, 2 h retention, clOrdId reuse rules).
- HX-MV6 Two-leg adversary: legging timeout, partial fills, ADL on one leg, venue loss mid-trade, divergence, funding-interval change.
- HX-MV7 Mutation round: every MV mutation and the meta-mutations, twice, then the fix round.

Verifiers:
- MV-V-BN: runs after HX-MV1, HX-MV2 and HX-MV7 on the shared code. It is required before Binance GO LIVE.
- MV-V-BY and MV-V-OK: run after all seven. Each writes its venue's phase_gate row. Binance never waits for them.

=====================================================================================================
## 8. RUNTIME AND RESOURCE COST ON THE ROUTER
=====================================================================================================

| Item | Cost | Basis |
|---|---|---|
| Venue WebSocket messages | worst case about 1,400 msg/s in total. Per venue: 40 tickers at up to 10 Hz, plus Bybit orderbook.50 for 10 symbols at 50 Hz, or OKX books5 at 10 Hz | ESTIMATE from DOC push rates |
| Core CPU for those messages | about 0.08 core at 55 µs per message | DERIVED from LIVE 54-57 µs/msg (P10 AMENDMENT 1) |
| REST scan polls | 1 Bybit request (678 KB) and 2 OKX requests (149 + 367 KB) a minute. About 30-60 ms of router parse per Bybit poll (5-6.3x the laptop): well under 1% of a core | ESTIMATE; K17 sizes LIVE |
| Network | about 1.6 GB a day uncompressed for the scan polls, less with gzip (U-17) | COMPUTED from K17 at 60 s |
| Routing | the precompute is under 1 ms per armed coin per second; fire-time lookup ≤ 0.2 ms p99 (MV4 test) | target, tested |
| Memory | about +150-300 MB in core for the two venue hubs, the instrument tables (about 800 + 290 rows), 80 books and the coin map | ESTIMATE; inside trader-vps 5/6 GiB (readme :169) |
| Disk | tops, funding and marks of the watch sets at 1 Hz: about 100-150 MB a day gzip, pruned after 90 days (≤ 14 GB); route records about 1 KB per fire; events and shape files negligible; NVMe 869 GB free | ESTIMATE |
| Binance request weight | NEW fapi weight: none. Spot exchangeInfo for the listing reader: weight 20 every 15 minutes on api.binance.com (the spot pool) | DOC weights; negligible |
| Bybit budget | product about 0.3 requests a second (scan, permissions, recon polls, announcements) against 600 per 5 s per IP, plus the history mirror at up to 10 requests a second on the same IP: under 11 per second in total | DOC rate-limit; bybit research |
| OKX budget | scan 2 per minute against 20 and 10 per 2 s per IP; private reads per UID far below the limits | DOC |
| Drill | about 15-25 requests per venue, once | ESTIMATE |
| Gate time | about +60-120 s per leg after all MV tasks (fixtures, two Fakes, about 360 fidelity rows, property files); container leg +5-8 min for the three-venue kill loop | ESTIMATE |
| Agent time | about 30 tasks, plus 7 adversaries, 2 verifiers and the fix round: about 30-45 h of agent time. Of that, about 10-14 h is on the Binance path | ESTIMATE at 45-60 min per task |

What cannot work from a home router (plainly):
- Price arbitrage between venues. Each venue is 0.2-0.5 s away: Binance 288 ms (LIVE, router); Bybit 223 ms kept-alive (LIVE, PC); OKX 315-480 ms cold (LIVE, PC).
- Simultaneous fills of two legs.
- Moving collateral between venues (no transfer permission, by design).
- Thousands of taker trades a day: costs are about 12 bps BTC and 35 bps on the median Binance perpetual (LIVE), and about 11 and 17 bps on Bybit crypto top of book (LIVE).
- Bybit's dead-man switch (institutions only).
- OKX's 10 ms full books and its fills channel (VIP4 only).

=====================================================================================================
## 9. OPEN QUESTIONS FOR THE USER (defaults are taken unless he says otherwise)
=====================================================================================================

| # | Question | Recommended default |
|---|---|---|
| Q1 | Bybit and OKX also list stock, ETF, commodity and forex perpetuals (Bybit 277, OKX 203, LIVE). Trade them? | No. Crypto only on Bybit and OKX; the others are watched and recorded. Binance TradFi stays as decided. |
| Q2 | Bybit innovation-zone coins and ST-tagged (special treatment) coins | Innovation allowed when they pass the liquidity limits; ST-tagged refused for entries |
| Q3 | Coins listed only on Bybit or OKX | Tradable when the coin map is clean (no alias suspicion), the statistics minimum is met and the liquidity limits pass; about 9 such liquid coins today (K8) |
| Q4 | Bybit key type | RSA-2048 generated inside the router (only the public key leaves); the HMAC sealed form is the fallback |
| Q5 | OKX secret intake | The sealed portal form; the router shell wrapper is the fallback |
| Q6 | May the program set the account modes ONCE at activation while the account is flat (Bybit one-way plus isolated margin; OKX net mode plus automatic isolated transfers)? The account level stays his act (OKX Futures mode) | Yes |
| Q7 | If Bybit refuses isolated margin at his size | Bybit stays not trading (BLOCKED_MODE) and he is told; never cross margin |
| Q8 | Limits per exchange | The same fractions on each exchange and on the total; no separate numbers |
| Q9 | Two new tightening rules: two drawdown flattens on venues within 7 days flatten all venues; a loss stop on one venue halves size on the others for 5 trades | Yes, both |
| Q10 | One bet per coin across venues (no second position or cross-venue hedge, except declared two-leg strategies) | Yes |
| Q11 | A coin he trades by hand is locked for the bot on EVERY exchange | Yes |
| Q12 | Routing tie: prefer the holding venue within 2 bps, then Binance > Bybit > OKX | Yes |
| Q13 | Attach the stop to the entry order where the venue supports it, after the drill proves it, plus the usual verification | Yes |
| Q14 | Withdrawal permission found ON at one exchange | Pause new entries on ALL exchanges; protection stays on; that exchange waits for him; the others resume on his one tap |
| Q15 (his act) | Ask the ISP for a static IP and bind all three keys | Strongly recommended. Without it, Bybit keys expire after 90 days, OKX keys after 14 days unused, and Binance's rule is UNVERIFIED; countdowns and keepalive cover it |
| Q16 | The drill needs a brain consent (no new exception to "nothing trades without the brains") | Yes |
| Q17 | Exchange-side dead-man switches | Off on every venue (P5 U9); OKX cancel-all-after is not wired |
| Q18 | Two-leg strategies (perpetual against quarterly; cross-venue funding carry) | The executor is built now; the strategies trade only after passing the lab gates; legs count gross; each leg at most 2x |
| Q19 | BTC is not tradable on Binance or Bybit with 200 USD under his limits (it is on OKX). Change anything? | Keep the limits and inform him; about 330 USD on Binance (550 during the first 50 trades) would enable BTC there |
| Q20 | A dedicated OKX sub-account for the bot | No (main account, with the OKX funding account kept empty) |
| Q21 | Demo-trading keys for a rehearsal before real keys | No (the automatic minimum drill replaces it) |
| Q22 | Pause P4 chunk A after R3 to insert MV0 and MV1 (about 2 tasks) | Yes |
| Q23 | Record Bybit and OKX tops and funding of the watched coins for cost learning (about 100-150 MB a day, 90-day prune) | Yes |

=====================================================================================================
## 10. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH
=====================================================================================================

| # | Item | Settled by |
|---|---|---|
| U-1 | OKX isolated SWAP in Futures mode (the docs contradict each other, K9) | the first isolated order in DR-9-V D2; OKX stays disarmed until then |
| U-2 | Bybit RSA on WebSocket auth; the accepted public-key paste format (full PEM or body) | his first connect (A5) and the wizard offering both forms; fallback HMAC |
| U-3 | Which Bybit permission group a unified account needs for linear (ContractTrade or Derivatives) | A2 read plus D2 (10005 names the missing group) |
| U-4 | Bybit ISOLATED_MARGIN equity threshold (only in an example error, K10) | the activation write's answer (A4) |
| U-5 | Saudi residents' access to derivatives at Bybit and OKX | his app check; codes at A1 (Bybit 10009/10024, OKX 51024/51155/59113) |
| U-6 | Bybit and OKX liquidation formulas | the per-fill comparison with the venue liqPrice/liqPx (P5 H5-07, 0.5%) |
| U-7 | OKX cancel-all-after also cancelling algos | not wired (C24); the Fake switch only |
| U-8 | OKX attachAlgoOrds after a partial IOC fill; closeFraction=1 rules | DR-9-V D1-D3; capability flags stay UNPROVEN until then |
| U-9 | OKX market or band-edge orders: does the unfilled rest stay on the book? | D5 close behaviour; emergency closes use optimal_limit_ioc meanwhile |
| U-10 | OKX 51298 (trigger orders in net mode) | not needed: plan triggers are held by the program (P10) |
| U-11 | Bybit book update id increments by 1; orderLinkId uniqueness scope | MV6 resyncs on any inconsistency; our ids never repeat |
| U-12 | OKX bill subtypes (funding, fee, liquidation) | MV10 reads /account/subtypes and pins them |
| U-13 | Funding events on the Bybit execution stream | the transaction log (SETTLEMENT) is used for funding |
| U-14 | Router RTT and clock offset to Bybit and OKX | LA-MV3 (keyless time endpoints, P10-M0 extension); D8 for order RTT |
| U-15 | The exact API-management URLs per venue | MV3 reads each official help page |
| U-16 | WebCrypto on his iPhone with the private CA | venue.key.selftest at FN35 |
| U-17 | Gzip support on the scan responses through the transport | MV12 measurement |
| U-18 | Bybit batch size (20 or 10) | use 10; the DOC conflict is recorded |
| U-19 | The Binance 90-day key expiry | his API Management page; FN16 reads for an official field |
| U-20 | Bybit and OKX private response shapes | the shape fingerprints at connect (A7) |
| U-21 | The OKX trade-fee sign convention | D6 first-fill fee comparison |
| U-22 | Whether the brain worktree tests iterate ContractVenue (K19) | the MERGE-A gate |
| U-23 | Bybit and OKX daily order-count caps (Bybit: unpublished warning threshold) | the LatencyLedger and outcome counts after launch; well below at his size |
| U-24 | Router CPU for the venue feeds | the MV12 arm64 perf check plus `ctl market --venue` on the router |

========================================================================
ADDENDUM 2026-10-16 (the lead): NON-ASCII SYMBOLS (binds MV0, MV1, MV7, MV8, MV12 and the Binance Phase 3 hub)
========================================================================
Binance lists USD-M perpetuals whose symbols are Chinese words (seen in its public archive on 2026-10-16: 币安人生USDT, 哈基米USDT; 62 archive files). Every symbol type, regex and table of the program must either ACCEPT such symbols (upper-case ASCII letters and digits, underscore, and CJK ideographs U+3400-U+4DBF and U+4E00-U+9FFF; stream names lower-case only the ASCII part; URLs percent-encode the symbol) or REFUSE them explicitly with a named reason code and a test, never crash or silently drop them. MV0 decides which (recommended: accept for market data and the scanner, and let the existing liquidity limits decide tradability), checks src/trader_domain/exchange_models.py Symbol and every symbol pattern (grep for A-Z0-9 patterns), and adds golden tests with both names. The archive mirror already accepts them (.cache/archive/mirror.py SYM).

ADDENDUM 2026-10-16 (the lead): SPLIT EGRESS FOR THE FIXED-IP RELAY (binds MV5, MV21 and LX deployment)
If the fixed-IP relay is used (.cache/static-ip/RECOMMENDATION.md, Oracle Jeddah, about +30 ms round trip from home), only SIGNED traffic (orders, account and user-data endpoints and private streams) needs the fixed IP. Public market-data streams and REST reads stay on the direct home line so the time to SEE a move does not grow. Implementation: the container gets a second source address (for example 172.31.0.3) used by the signed transport sessions only; the router's policy route sends only that source through the tunnel (with the automatic fallback). The transport factory binds signed sessions to that address; tests prove no public stream binds it and no signed request leaves from the other.
- MEASURED 2026-10-16 05:30 (the lead): with the relay live, kept-alive REST request latency (the path every order uses) from the router container THROUGH the Oracle Riyadh tunnel versus the home line (laptop on Wi-Fi): Binance fapi 187 ms vs 293 ms, Bybit 150 ms vs 227 ms, OKX 248 ms vs 258 ms (6 requests each on one connection). New TCP connections are slower through the tunnel (connect 111-202 ms vs 56-61 ms), but the program keeps connections open. So the tunnel is FASTER for orders; the split-egress addendum above should be decided by measuring the public streams both ways too (MV5/MV21), not assumed.
- (2026-10-16) TIMING CHANGED BY THE USER: all three exchanges launch TOGETHER (readme row "All three exchanges launch together"). GO LIVE needs the multi-venue tasks complete for Bybit and OKX too; run the worktree-eligible MV tasks (MV2-MV4, MV6-MV8, MV11, MV16) in a parallel new-file lane as early as possible so they do not lengthen the critical path.
- (2026-10-16) KEY CHECK BEFORE SAVE (readme row "Connecting or renewing a key runs a full check first", binds MV9, MV10, MV22, MV28 and the Binance key path): the connect/renew flow validates the candidate key with read-only signed calls BEFORE it is stored, lists every problem at once with exchange-specific fix steps in Arabic (permissions, withdrawal off, futures on, symbol whitelist off, IP allow-list contains the fixed IP, account and position modes, clock, readable balance, expiry), offers "check again", and swaps atomically (the old key keeps working until the new one passes). Reference behaviour: .cache/okx-check/okx_key_check.py and binance_key_check.py.
- (2026-10-16) PORTAL CONTROLS REFINED BY THE USER (binds MV28 and P17): eight explicit buttons, not switches: START for Binance, Bybit, OKX and ALL; STOP for Binance, Bybit, OKX and ALL; on the Exchanges page and on the controls page.
- (2026-10-16) SIZE GROWTH: when one position on one exchange would hit the per-pair liquidity caps (P4 AMENDMENT 1: 0.1% of 24 h volume, 10% of visible depth) at a larger account size, the router may SPLIT one decision across exchanges for liquidity (still ONE bet per coin in the aggregate layer; each leg within that exchange's caps); this is off until the account is large enough for the caps to bind and is a learning-governed, test-gated change.
- (2026-10-16) USER DECISION, P4 AMENDMENT 7: each exchange's daily-loss, drawdown, streak and velocity trips stop ONLY that exchange; Q9's two cross-exchange tighteners are removed; only the 40% total-loss stop and the human-only stops stop all exchanges.

- **MV ADDENDUM (2026-10-16, SAFE BOX).**
  - The MV5 signer implementations live in trader_safebox/sign; MV9 and MV10 keep their key-type decisions.
  - MV17 and MV18 build WriteRequests; their tables are planning SUBSETS of the safe-box allow-list. Every protective stop uses the VALID_STOP forms of si-design 4.5 (Bybit order/create Market with triggerBy MarkPrice, reduceOnly and closeOnTrigger; OKX slOrdPx -1 and slTriggerPxType mark).
  - MV19 private streams go through the sbox relay.
  - MV22: the verb table is cut as in P5 AMENDMENT 5 E17. vault/intake.py moves to trader_safebox/vault/intake.py (SI4); the mutations and tests for the removed verbs move to SI8. "The switch turns ON by itself after a successful connect" (:1707) becomes sbox setting venue_switch STARTED on key.activate. The vau_ re-mint on renewal (:1708) is triggered by sbox's key.activate. Row "key or account change not made through the portal" (:390) reads "not made through the safe-box page".
  - MV28: the exchanges page keeps the cards, the displays, "أوقف الكل", every STOP button and "إغلاق كل شيء على هذه المنصة". "تداول على الكل", each TRADING-switch ON and the KEY button (ربط or تجديد) are links that open the safe-box page. The exchanges/connect page, static/js/seal.mjs and every sealed-secret input are removed from the portal and built in SI8; the static rule becomes "no portal page holds a secret input". MV-M01, MV-M06, MV-M20 and MV-M24 move to SI8. The FN4 GO LIVE per-venue sub-rows are rendered by SI8 from sbox's facts. T-MV-03 moves from "portal compromise" to "phishing", contained by the phrase, the receipt and the relay-rule change.
  - MV29 drills go through the gate; MV29 D4 "tighten the stop" uses gate.replace_stop and must pass with and without TWO_STOPS_COEXIST.
  - The split-egress addendum becomes "the sbox address through the relay; no other container on the relay IP".
  - MV17 must not use batch endpoints.
  - The guard applies the MV 4.4 flow rules (units, rebase) on its own E_v basis (GR-1 HWM_v); MV's E_mark NAV stays core's inner drawdown trip (QR2-06).


========================================================================
MV AMENDMENT FV 2026-10-23 (the user: every product on Binance, Bybit, OKX and Kraken; source .cache/fv-design/PLAN.md section 9.2)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.2 (amendment texts), copied verbatim by the lead action LA-FV1 on 2026-10-23; decisions: docs/spec/readme-answers.md "2026-10-23 — Every product on Binance, Bybit, OKX and Kraken" and "2026-10-23 — FV plan accepted with the recommended defaults (Q-FV-1..Q-FV-33)".
**MV AMENDMENT FV (replaces law 5; binds MV0 tests, MV2, MV7, MV8, MV13, MV15, MV17, MV18, MV22, MV23, MV28; KR13 by the KR
amendment).**
- Law 5 becomes: "A product's write paths exist only in its granted module (FV_WRITE_HOMES, .cache/fv-design/PLAN.md FV-L9). Spot,
  margin, option, event and spread write paths are findings until their FV task grants them, and a write of an OFF product never
  reaches the wire." MV13 "Must NOT create any spot order code" reads "must not create order code (the FV trade faces own it)".
- MV2, NOW (stricter, futures-safe): judge_okx FAILs on the auto-granted Transfer, Loan and Earn tokens (H-FV4).
- MV2, FROM FV5 ONLY, together with sbox G2 (never on one side alone, C-FV2): judge_bybit and judge_okx take the product switch view:
  Spot and Options groups are NEEDED for ON products, WARN for OFF and acknowledged; Wallet, Earn and loan-management FAIL; Exchange
  FAIL unless CONVERT is ON. Until FV5, MV2 keeps its futures-only verdict ("Spot, Options, Exchange, Earn groups must be empty").
- MV7/MV8: the parsers keep refusing what they refuse today; FV7 and FV13-FV15 add the new segments by appending parse rules, never by
  loosening MV7/MV8 rows. M7-1 and M8-2 stay mutations of THE MV PARSERS. H-FV8 (gold RWA base-coin row) lands in MV2/MV7's coin map.
- MV15 and MV23 (and KR13): a TwoLegIntent leg is keyed (venue, slot, family, symbol); a leg of a non-futures family is refused until
  FV32 grants it; the legging-risk arithmetic and the coupled-exit rules take each leg's own product rules (spot leg: bot lots and
  VALID_STOP_SPOT; option leg: 7.5); exchange spread combos (FV19, FV20) count as TWO_LEG risk. N-leg option structures are FV32's,
  not MV23's.
- MV22: mode setup unchanged; the Bybit SUB slot gets no mode write (his act); slot intake and check-before-save are FV31's.
- MV Q7 "never cross margin" stays for every futures position and every MAIN account; the Bybit SUB options-only sub-account is the
  one stated exception, valid only with his Q-FV-8 yes.
- MV28: the Exchanges page links each venue to the safe-box product matrix.


========================================================================
MV AMENDMENT FV 2026-10-23: FUTURES HAND-OFFS H-FV4, H-FV5, H-FV8 (source .cache/fv-design/PLAN.md section 9.1)
========================================================================
Source: .cache/fv-design/PLAN.md section 9.1 "Gaps that affect FUTURES now (found by the FV research and its review; hand to their owners before GO LIVE; LA-FV1)", copied verbatim by the lead action LA-FV1 on 2026-10-23. Owner in this plan: H-FV4: MV2, MV10, MV22; H-FV5: MV7, MV17; H-FV8: MV2, MV7.
- H-FV4 (MV2/MV10/MV22 owners): OKX auto-granted Transfer, Loan and Earn to every key that had Trade (DOC OK §4). His OKX key must be
  NEW with Read + Trade only; MV2's judge_okx must read the new tokens and FAIL on any of them (an unknown token already FAILs);
  if account/config does not report them (U-OKX-1), the connect step asks him to confirm and every transfer bill raises an alarm.
- H-FV5 (MV7/MV17 owners): Bybit U-3 answered (ContractTrade {Order, Position}; Derivatives auto-identified) and U-18 answered (batch
  20 linear, 10 spot, 5 option; MV17 uses no batch anyway). DOC BY §12.
- H-FV8 (MV2/MV7 owner; touches CRYPTO_PERPETUAL, which is ON at GO LIVE): Bybit XAUTUSDT and PAXGUSDT come with an EMPTY symbolType
  and are classified COIN by coin_map.py:302-317 today (K-FV18). Per Q-FV-30 (default: gold RWA is TradFi, not crypto) add a pinned
  base-coin data row {XAUT, PAXG, and later gold/RWA tokens} that gives them UNKNOWN on the crypto path (and TRADIFI_PERPETUAL from
  FV6), with a test that XAUTUSDT with empty symbolType does NOT land in CRYPTO_PERPETUAL unless he decides so, and a mutation that
  removes the row (the test goes RED).

========================================================================
VERIFICATION 2026-10-23 (lane D)
========================================================================
Source: lane D web verification on 2026-10-23 of every line of this plan that contains UNVERIFIED (official sources only: vendor API
docs, help centres, official announcements and repositories, man pages; no login, key, account, router action or test). Evidence, quotes
and access dates: C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/verify-20261023/mv-kr/ (INDEX.md and one file per fact). The original lines above are not edited; this section records verdicts.
Lines :19, :730 and :2040 only define the tag or head the table and carry no fact.
- MV-01 [VERIFIED] settles :86 (K10), :2048 (U-4): no documented equity threshold for Isolated (1000 USDC only in the API example error; Help Center criteria 2026-08-04 list none, for Portfolio Margin either); A4 stays the live check. URL: https://bybit-exchange.github.io/docs/v5/account/set-margin-mode; https://www.bybit.com/en/help-center/article/Differences-Between-the-Margin-Modes-Under-the-Unified-Trading-Account. File: MV-01_U-4_bybit-isolated-equity-threshold.md.
- MV-02 [NOT WEB-VERIFIABLE (needs LA-MV3 keyless time GETs from trader-vps on the router)] settles :92 (K16), :2058 (U-14): router measurement; Bybit origin AWS Singapore confirmed by the official FAQ; :2077 already has relay REST RTTs but no clock offset. URL: https://bybit-exchange.github.io/docs/faq. File: MV-02_U-14_router-rtt-bybit-okx.md.
- MV-03 [NOT WEB-VERIFIABLE (needs the MERGE-A / main gate run)] settles :95 (K19), :2066 (U-22): repository fact; read-only grep: brain worktree retired, brain code on main, tests/unit/brain uses ContractVenue.USD_M only and does not iterate the enum (evidence, not a gate). URL: none (not a web fact). File: MV-03_U-22_brain-tests-contractvenue.md.
- MV-04 [STILL UNVERIFIED] settles :235 (C24), :1472 (switch CAA_CANCELS_ALGOS), :2051 (U-7): docs say 'all pending orders' of order-book symbols and never mention algo orders; nothing to change (CAA never wired). URL: https://www.okx.com/docs-v5/en/#order-book-trading-trade-post-cancel-all-after. File: MV-04_U-7_okx-cancel-all-after-algos.md.
- MV-05 [VERIFIED] settles :435, :2065 (U-21): positive = rebate, negative = commission (fee-rates Remarks); makerU/takerU deprecated since 2025-11-25, read feeGroup by groupId. URL: https://www.okx.com/docs-v5/en/#trading-account-rest-api-get-fee-rates; https://www.okx.com/docs-v5/log_en/. File: MV-05_U-21_okx-trade-fee-sign.md.
- MV-06 [VERIFIED] settles :965, :2047 (U-3); see also the H-FV5 amendment :2128: ContractTrade {Order, Position} is the requestable permission; Derivatives was deprecated as a request parameter on 2023-09-18 (auto-identified); judge_bybit requires ContractTrade and neither requires nor FAILs Derivatives. URL: https://bybit-exchange.github.io/docs/changelog/v5; https://bybit-exchange.github.io/docs/v5/user/apikey-info; https://bybit-exchange.github.io/docs/v5/user/create-subuid-apikey. File: MV-06_U-3_bybit-permission-group.md.
- MV-07 [STILL UNVERIFIED] settles :1110, :2055 (U-11): docs never say u increments by 1 (only u=1 restart snapshots and level-1 re-pushes with the same u); orderLinkId 'always unique' with no scope. URL: https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook; https://bybit-exchange.github.io/docs/v5/order/create-order. File: MV-07_U-11_bybit-book-u-and-orderlinkid.md.
- MV-08 [VERIFIED (closeFraction rules); the attachAlgoOrds partial-fill part is NOT WEB-VERIFIABLE (needs DR-9-V D1-D3)] settles :1472 (switch CLOSEFRACTION_RULE), :1556, :2052 (U-8): closeFraction documented: only 1; ONE fully-closing TPSL per position; conditional/oco; market execution; not in PM. So replaceable stops keep sz (place-then-cancel cannot hold two closeFraction stops); attachAlgoOrds after a partial IOC fill stays for D1-D3. URL: https://www.okx.com/docs-v5/en/#order-book-trading-algo-trading-post-place-algo-order; https://www.okx.com/docs-v5/en/#order-book-trading-trade-post-place-order. File: MV-08_U-8_okx-closefraction-rule.md.
- MV-09 [VERIFIED] settles :1472 (switch MARKET_REST_AT_BAND), :1559, :2053 (U-9): on swaps an unfilled market order remains open and is re-priced every 0.5 s for up to 10 min (Help Center, updated 2026-08-18); optimal_limit_ioc cancels the rest; switch default = rest stays. URL: https://www.okx.com/en-us/help/x-basic-order-types; https://www.okx.com/docs-v5/en/#order-book-trading-trade-post-place-order. File: MV-09_U-9_okx-market-rest-at-band.md.
- MV-10 [VERIFIED] settles :1472 (switch TRIGGER_IN_NET_MODE (51298)), :2054 (U-10): 51298 documented (since 2021-10-18, still listed); stops use ordType conditional, so nothing changes. URL: https://www.okx.com/docs-v5/en/#error-code-rest-api; https://www.okx.com/docs-v5/log_en/. File: MV-10_U-10_okx-51298-trigger-net-mode.md.
- MV-11 [STILL UNVERIFIED] settles :1525, :2062 (U-18); see also the H-FV5 amendment :2128-:2129: official pages still conflict: batch-place says 20 linear, rate-limit says 1-10 for linear/spot/inverse; keep 10 and no batch; H-FV5's 'U-18 answered' overstates. URL: https://bybit-exchange.github.io/docs/v5/order/batch-place; https://bybit-exchange.github.io/docs/v5/rate-limit; https://bybit-exchange.github.io/docs/changelog/v5. File: MV-11_U-18_bybit-batch-size.md.
- MV-12 [VERIFIED (RSA on WebSocket, by Bybit's official sample linked from the docs); the paste format is NOT WEB-VERIFIABLE (needs his first connect, A5)] settles :1592, :2046 (U-2): RSA WS auth documented by Bybit's official V5 sample linked from the WS page (RSA-SHA256 PKCS#1 v1.5, base64, over GET/realtime+expires); paste format (PEM or body) still for A5. URL: https://bybit-exchange.github.io/docs/v5/ws/connect; https://github.com/bybit-exchange/api-usage-examples/blob/master/V5_demo/wss_demo/python/ws_private_rsa_demo.py; https://bybit-exchange.github.io/docs/v5/guide; https://www.bybit.com/en/help-center/article/How-to-Create-an-RSA-Key-on-Bybit. File: MV-12_U-2_bybit-rsa-websocket.md.
- MV-13 [CONTRADICTED (the Binance 90-day expiry is not current official policy); the Bybit and OKX parts of the same line are VERIFIED] settles :2029 (Q15), :2063 (U-19); context :193 (C14): Binance's only official 90-day rule (2021-07-26) is 'no longer applicable as of 2023-10-24'; today an unrestricted-IP HMAC key is read-only and no expiry is documented. Bybit 90 days and OKX 14 days of inactivity are VERIFIED. URL: https://bybit-exchange.github.io/docs/faq; https://www.okx.com/docs-v5/en/#overview-api-key-creation-api-key-security; https://www.binance.com/en/support/announcement/updates-to-api-key-permission-rules-2021-07-26-11e4c2f44e7a47b9b5fc0e479c0b256f; https://www.binance.com/en/support/faq/how-to-create-api-keys-on-binance-360002502072. File: MV-13_U-19_key-expiry-binance-bybit-okx.md.
CONTRADICTED, with the corrected fact and the task text that must change:
- MV-13 (:2029 Q15, :2063 U-19): corrected fact: Binance documents no API-key expiry today; its 2021 rule (Spot & Margin trading
  permission valid 90 days without IP whitelisting) is 'no longer applicable as of 2023-10-24'; an unrestricted-IP HMAC key is read-only,
  while a self-generated Ed25519 key (:466) may trade without an IP restriction. Change: Q15 'Binance's rule is UNVERIFIED' -> 'Binance
  documents no expiry (2021 rule withdrawn 2023-10-24)'; U-19 'The Binance 90-day key expiry' -> 'no documented Binance expiry; his API
  Management page is read for any field'; FN16/MV22 show no Binance countdown unless his page shows one. Also Q15 'keepalive' for OKX
  must be an authenticated REST call or a WS login (WS subscriptions and orders do not count).
Other text these verdicts make stale (task owners apply when they reach it; no web contradiction):
- H-FV5 (:2128-:2129) 'U-18 answered (batch 20 linear, 10 spot, 5 option)': the rate-limit page still says 1-10 per request for
  linear/spot/inverse; the conflict persists; keep 10 and no batch (MV-11).
- :1556 (MV18 protective stop): closeFraction=1 permits only ONE fully-closing TPSL per position, so every OKX stop that
  gate.replace_stop may move keeps sz (QUANTITY cover), or a closeFraction stop is replaced cancel-first (MV-08).
- :965 (judge_bybit): ContractTrade {Order, Position} is REQUIRED; Derivatives in the read-back is auto-set, neither required nor FAIL (MV-06).
- :435 (cost model): the OKX fee comes from feeGroup by groupId (makerU/takerU deprecated since 2025-11-25); negative = cost, positive = rebate (MV-05).
- :1472 switch defaults from the docs: MARKET_REST_AT_BAND = rest stays open up to 10 min; TRIGGER_IN_NET_MODE = not available;
  CLOSEFRACTION_RULE = as documented (MV-08); CAA_CANCELS_ALGOS stays unknown (never wired).
- :95 (K19): the brain worktree is retired and its code is on main; U-22 is checked by the main gate, not MERGE-A (MV-03).

------------------------------------------------------------------------
VERIFICATION 2026-10-23 (lane D) — review corrections
------------------------------------------------------------------------
Source: the review of the lane D section above (C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/review-findings.json, group mv-kr),
each finding re-checked on the official source on 2026-10-23 (no login, key, account, router action or test). Corrected evidence:
C:/Users/NSDAA/CRYPTO/.cache/verify-20261023/mv-kr/ (INDEX.md and the per-fact files, corrected in place;
originals in pre-review/). The evidence path named in the section above (under .claude/worktrees/...) still holds the pre-review
copy. Earlier lines are not edited; where this subsection differs from the section above, this subsection wins.
REAL corrections:
- MV-13 (:2029 Q15, :2063 U-19; FN16/MV22): verdict stays CONTRADICTED for the Binance 90-day rule (withdrawn 2023-10-24), but the
  corrected fact above, 'Binance documents no API-key expiry today', is WRONG. Binance's security blog (published 2025-03-24) says:
  "If your API key is not IP whitelisted and inactive for 30 days, it will be deleted." URL:
  https://www.binance.com/en/blog/security/how-to-use-an-api-key-securely-5-tips-from-binance-8638066848800196896
  Plan text it changes (replacing the MV-13 change instructions above): Q15 'Binance's rule is UNVERIFIED' -> 'Binance deletes a
  key without an IP whitelist after 30 days of inactivity (2021 90-day rule withdrawn 2023-10-24)'; U-19 'The Binance 90-day key
  expiry' -> 'what counts as activity for Binance's 30-day inactivity deletion' (NOT WEB-VERIFIABLE: his key's observed behaviour
  or Binance support). The instruction above 'FN16/MV22 show no Binance countdown unless his page shows one' is WITHDRAWN: FN16/MV22
  KEEP a Binance inactivity countdown (30 days from the last successful signed call) whenever the key has no IP whitelist, and the
  program needs a Binance keepalive (an authenticated signed REST call well within 30 days) whenever the key has no IP whitelist.
  The blog does not distinguish key types, so it applies to the Ed25519 key (:466). The OKX keepalive remark above stands.
- MV-01 (:86 K10, :2048 U-4): corrected verdict STILL UNVERIFIED (was VERIFIED): no current official page states or rules out an
  equity threshold for Isolated; A4 settles it. Sub-note: K10's observation (the 1000 USDC text appears only in the API response
  example) is VERIFIED. The remark above that K10's portfolio-margin guess has no support is corrected: older Bybit material tied
  1,000 USDC to Portfolio Margin ("Maintain a minimum net equity of 1,000 USDC", Bybit Learn, modified 2023-02-27, pre-UTA USDC
  Derivatives Account); not confirmed on a current official page (Help Center margin-modes page, last updated 2026-08-04, lists
  no equity amount). URLs: https://bybit-exchange.github.io/docs/v5/account/set-margin-mode;
  https://www.bybit.com/en/help-center/article/Differences-Between-the-Margin-Modes-Under-the-Unified-Trading-Account;
  https://www.bybit.com/en/learn/bybit-uta/how-does-portfolio-margin-benefit-a-trader. Plan text it changes: none; U-4 (:2048)
  stays open as written and K10's remark stands as historically supported but unconfirmed today. Behaviour unchanged (A4, BLOCKED_MODE).
- MV-06 (:965, :2047 U-3): verdict VERIFIED by inference (no official page states outright that a unified-account linear key needs
  ContractTrade or that Derivatives is never needed; create-subuid-apikey describes Derivatives only as "Permission of Unified
  account"). URLs: https://bybit-exchange.github.io/docs/v5/user/create-subuid-apikey;
  https://bybit-exchange.github.io/docs/v5/user/apikey-info; https://bybit-exchange.github.io/docs/changelog/v5 (2023-09-18).
  Plan text it changes: the :965 stale-text line above is qualified: judge_bybit's REQUIRED ContractTrade {Order, Position} is
  provisional, and a FAIL on a missing ContractTrade becomes final only after the A2 read-back and D2 (10005 names the missing
  group) confirm it.
- Coverage: the section above covered only lines that contain the word UNVERIFIED. Section 10 rows not checked: U-1, U-6, U-12,
  U-13, U-15, U-23 (web-checkable per the review); U-16, U-17, U-20, U-24 (not web-verifiable per the review); U-5 (country item,
  excluded). They stay as written in section 10; a follow-up lane D pass over them is open. The '18 facts' total of the evidence
  INDEX is not a complete check of section 10.
REJECTED findings for this plan: none.


MV7 IMPLEMENTATION HANDOFF 2026-10-24 (Codex continuation, not full gate acceptance)
The unsigned public risk-limit response is stamped BracketSource.VENUE_PUBLIC_READ. It
requires its real read time and the same freshness controls as all real tables. Newest
data wins; equal-time preference is signed account read, public venue read, contract push.
Synthetic paper tables keep their old restrictions and all old source relationships stay
unchanged. This repairs provenance; it adds no signing/key/account authority.

MV12 OPEN INTEGRATION: MV7's BybitDecodedFrame union retains Bybit update_id, trade and
liquidation batches and multi-bar kline frames. The Phase3 closed DecodedFrame union lacks
those facts. The adapter keeps them rather than discarding them; MV12 must map/consume
these frames losslessly at the hub seam. MV7 source/fixture/test work is preserved, but
working Bybit hub integration is not claimed before that task's tests and gates.
See continuation-20261024/mv7/result.json for all51 saved reviewer probe dispositions
and the bounded70-case repair evidence; no fresh mutation-kill claim is inferred.

## AMENDMENT EXTERNAL-COMPONENTS-20261107 - approved selective integration

Authority: docs/spec/readme-answers.md, "2026-11-07 - Selective external-component integration by phase"; precedence entry of the same ID in RULES-PRECEDENCE. This is scheduled implementation scope, NOT installed/qualified/completed work. Phase task owners retain file leases and dependency order; close 5/6 first and preserve existing passing evidence. One Core/Store/order/risk authority and existing SafeBox/brain boundaries remain mandatory.

Before implementation: claim the owning task; freeze upstream commit/version, license/NOTICE and transitive dependencies; compare with the current implementation and state the measured gap. Prove correctness/failure handling, Python 3.14 + native Linux ARM64 compatibility where applicable, bounded resources, and the affected authoritative gates/review/verified merge/deployment. A library result cannot replace product acceptance or an existing authority. Record ADOPTED, REFERENCE_ONLY or NOT_SELECTED with evidence; no silent omission of an assigned candidate, no forced duplicate implementation. No LIVE, paid call, credential access or router change follows from this amendment. Detailed allocation and license conditions are in the decision row.

### MV owning delivery: CCXT + Cryptofeed

MV5-8/MV12 (with Kraken and FV counterparts) own a per-product/channel Cryptofeed comparison on the same raw captures as native readers: sequence/checksum where available, snapshots/deltas, duplicates/out-of-order/gaps, reconnect/resync, event versus receipt time, Decimal units and missing/stale data rejection. One production owner per subscription; two libraries using the same venue are not independent data sources. No feed reaches execution without the existing freshness and market-facts gates.

MV17-22 and corresponding native venue owners own the P5 CCXT capability/precision/error comparison. MV27 hands immutable research exports and measured adapter results to BT/LE; no new writable ledger or risk engine. Venue listing is not proof of every-product coverage. Coordinate overlapping tasks via HANDOFF; completed native components remain valid unless a concrete changed input affects them.

## AMENDMENT HUMMINGBOT-20261108 - selective reference and component reuse

Authority: docs/spec/readme-answers.md "2026-11-08 - Add Hummingbot to selective component integration" and RULES-PRECEDENCE. Supplement EXTERNAL-COMPONENTS-20261107; retain current5/6 priority, leases, one financial/order/risk engine, no-tools brains, native qualification and all acceptance rules. This schedules review/qualified reuse, not a runtime install or accepted implementation. Pin the upstream source/file licenses and transitive dependencies before incorporation (repository Apache-2.0); qualify Python3.14/LinuxARM64, numerical/error/resource behavior and affected gates. Existing independent phase owners implement only evidence-backed gaps. Record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with reasons; no silent omission or forced duplicate architecture. No new LIVE/paid calls, credential import, router deployment, gateway/wallet or general bot runtime.

MV17-22 and KR/FV counterparts own per-venue/product connector comparisons: order/status/fill identity, precision/lot/contract size, fees, cancel/replace, reconnect and shared request budgets. Preserve our audited write path, per-venue account/cursor ownership and existing UNKNOWN outcomes. Read Hummingbot connector/tests selectively; no second signing/credential/order authority. MV23/27 provide only existing two-leg/immutable research seams to later LE12 work; Hummingbot XEMM does not authorize instantaneous home-router arbitrage or bypass a missing two-leg producer.

## AMENDMENT COMPONENT-PHASE-EXIT-20261108 - mandatory component evidence before phase exit

Authority: matching readme-answers decision and RULES-PRECEDENCE.

Before recording a phase complete, merging a PR that claims whole-phase acceptance, or approving its release, the phase owner must close EVERY external-component obligation allocated to that phase by EXTERNAL-COMPONENTS-20261107, HUMMINGBOT-20261108, JESSE-20261108 and AGENT-ENGINE-REFERENCES-20261108. There are seventeen distinct projects; a project assigned to several phases has a separate bounded obligation in each. Future-phase items do not block earlier phases, and an upstream component pass does not close downstream integration.

Required evidence for each (phase,project,scope): named owner and exact owning task/contract; frozen upstream source/license/dependency disposition; baseline versus measured gap; concrete useful deliverable and actual consumed path/test/reference-control or comparison finding; exact product/source/data/config identity; focused/authoritative/native checks and integrated review appropriate to the change; verified merge/release/deployment when required; remaining debt and final disposition. Reference-only benefit requires a recorded completed comparison and linked concrete control/coverage/design conclusion; downloading, bookmarking, reading alone, copying a name into a plan or promising later work does NOT qualify.

Reuse qualified existing evidence while its inputs/scope are unchanged. Do not repeat passed work just for this checklist and do not weaken UNKNOWN/risk/SafeBox/no-tools/license boundaries to force installation. ADOPTED must prove actual integration/use and acceptance. REFERENCE_ONLY must prove the useful completed reference delivery. NOT_SELECTED requires measured incompatibility/no incremental benefit or confirmed legal/resource constraint, an explicit reviewed rationale and required capability covered elsewhere; it is not equivalent to successful integration. License-pending, unmeasured, unimplemented, untested or unexplained items stay OPEN/BLOCKING for that phase; obtain an explicit user scope amendment if the obligation cannot be satisfied rather than silently dropping it. No new runtime/gate command is invented by this documentation rule.

Record the per-phase checklist, all blockers and linked evidence in the existing phase acceptance/evidence and current HANDOFF task row before phase closure. The responsible integrated reviewer checks completeness against the allocation; a final report must distinguish adopted/reference/not-selected/open counts without claiming all seventeen installed. Current5/6 priority and existing owners remain; existing closed1-4 are not reopened, and later work proceeds in dependency order. No LIVE/paid call, automatic external registration, credential import, router act or extra source lease is authorized.

### ADDENDUM FUTURES-ONLY-BUILD-20261127 (user 2026-11-27)

Q-FV-29 changes from A to B: before GO LIVE only USDT- and USDC-margined perpetual futures on Binance, Bybit, OKX and Kraken are built and traded; spot, margin, options, dated futures and coin-margined contracts are NOT built now, already-built code for them that the bot does not use is deleted as dead code with its tests (one writer per file), and each returns only as a feature the user decides later. Every item of this plan that builds, tests or enables spot, margin, options, dated futures or coin-margined products is void; their already-built code is deleted as dead code with its tests under one writer per file.
