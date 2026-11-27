# THE BOT ADJUSTS ITS OWN DECISIONS AND RULES: LEARNING SYSTEM IMPLEMENTATION PLAN

Planner, 2026-10-15, HEAD f3d76a2.
- This is a read-only run, and this file is its only write. No product file was edited and no git write was made. The arithmetic in sections 5 and 6 was run inline (`python -I -`, no file).
- It merges five design reports into one plan: requirements analyst, quant, architect, safety and governance, and test strategist. Their scratch files are under `.cache/learning-design/{req-analyst,quant-adapt,architect,test-strategist}/`.
- Engineers implement the tasks LE0..LE14 one after another on the same tree. Every task leaves the Linux gate GREEN.

Binding sources:
- `docs/spec/master-prompt.md` (M§). It is the only product specification.
- `docs/spec/RULES-PRECEDENCE.md`.
- `docs/spec/readme-answers.md`. Every row dated 2026-10-15 was read. Rows 137-148 bind this work, above all row 139: "The bot adjusts its own decisions and rules: the most important point".
- The existing plans:
  - `.cache/p4-design/PLAN.md` (P4), including its amendments 1-2;
  - `.cache/p5-design/PLAN.md` (P5), including its amendment 1;
  - `.cache/brain-design/PLAN.md` (BR), including its amendments 1-2;
  - `.cache/techniques/TRIAGE.md`;
  - `.cache/knowledge/BATCH-1.md` and `cards-batch-1.json`.

Reference only, where it does not conflict: `docs/LEARNING_RESEARCH.md` (LR). Its mechanics are reused. Its basis is void: AI-owned policy, OBSERVE and SHADOW rungs, and real money from the first run.

Every number marked "(pd)" is a **proposed default, to be calibrated** by evidence. The user can change it, it is not financial advice, and nothing here guarantees profit.

---------------------------------------------------------------------------------------------------

## ملخص للمستخدم

- **نعم:** البوت سيعدّل قراراته وقواعده بنفسه، اعتماداً على نتائجه المقاسة صافيةً بعد رسوم Binance والتمويل والانزلاق. هذا قلب الخطة.

- **ما يعدّله بنفسه** قائمة مغلقة من 9 أشياء:
  1. وزن كل عقل لكل دور ونوع عقود وحالة سوق.
  2. معايرة ثقة العقول.
  3. ترتيب البدائل بين العقول.
  4. أرقام القواعد (العتبات، الإطار الزمني، مسافة الوقف) داخل حدود مكتوبة مسبقاً.
  5. تخفيض القاعدة الضعيفة أو إيقافها، ثم إعادتها حين تثبت تعافيها.
  6. تفضيل القواعد حسب حالة السوق.
  7. إيقاف عملة مؤقتاً إذا ساء تنفيذها.
  8. تقدير التكاليف.
  9. ترقية استراتيجية مثبتة أو إنزالها.

- **ما لا يلمسه أبداً:**
  - حدودك الصارمة كلها: الرافعة، والتعرض، والخسارة اليومية، والتراجع، والسيولة.
  - مفتاح الإيقاف، وأزرار التشغيل الحقيقي.
  - شروط الاختبار نفسها. البوت لا يستطيع خفض المستوى المطلوب منه.
  - الهدف اليومي، فهو للعرض فقط.

- **القاعدة الذهبية:**
  - التخفيض سريع وفوري.
  - الرفع بطيء ويحتاج دليلاً إحصائياً.
  - صفقة واحدة لا تغيّر شيئاً أبداً، والحد الأدنى 30 ملاحظة.

- **كثرة الصفقات تسرّع التعلم فعلاً.** عدد الملاحظات المطلوب لكل قرار ثابت، فكلما زادت الصفقات في اليوم قصرت المدة بنفس النسبة. أمثلة:
  - قاعدة انقلبت من +0.10R إلى ‎-0.15R تُخفَّض للنصف بعد نحو 100 ملاحظة. هذا نحو 10 أيام عند 10 ملاحظات في اليوم، ونحو 3 أيام عند 30.
  - تعديل يحسّن القاعدة بمقدار 0.2R يثبت بعد نحو 110 إلى 200 مقارنة على نفس الفرص.
  - تحسين صغير بمقدار 0.1R يحتاج مئات المقارنات.

- **شرط مهم:** الصفقات المترابطة تُحسب ملاحظة واحدة تقريباً، مثل عشر عملات تتحرك مع BTC في نفس الساعة. هذا يمنع البوت من خداع نفسه.

- **مصدر السرعة الحقيقي هو "الظل":**
  - كل إشارة تُختبر على عدة نسخ من القاعدة بلا أي أمر حقيقي.
  - القاعدة الموقوفة تبقى تُقاس في الظل حتى تثبت تعافيها.

- **الترتيب:**
  1. القياس الكامل لكل صفقة يبدأ مع أول صفقة ورقية بعد المرحلة 5.
  2. ثم التخفيض والإيقاف التلقائي، على الورق فقط.
  3. ثم ضبط الأرقام والمختبر والبطل والمتحدي في المراحل 12 إلى 16.
  - المال الحقيقي فقط بعد تأكيدك GO LIVE.

- **كل تغيير يُسجَّل قبل تنفيذه** مع سببه وأرقامه، ويظهر في البوابة. في البوابة: ترتيب القواعد، وسجل التغييرات، وزر تجميد، وزر تراجع عن أي تغيير، واستعادة نسخة سابقة.

- **زر التجميد المقترح:**
  - يوقف كل تحسين أو رفع فوراً، ويُبقي التخفيضات الحامية والتراجع التلقائي.
  - يوجد أيضاً "تجميد كامل" لا يتغير معه شيء.
  - محرك المخاطر وحدودك يعملان دائماً في كل الحالات.

- **صراحة:** لا شيء من هذا يضمن الربح. التعلم يوقف الخاسر بسرعة، ويحسّن الموجود ببطء وحذر، ولا يصنع ميزة من لا شيء.

---------------------------------------------------------------------------------------------------

## 1. WHAT I CHECKED MYSELF TODAY

| Fact | Where | Consequence |
|---|---|---|
| KeyClass is {H, A, C} | REPO src/trader/config/vocab.py | — |
| Class A rows are accepted only from an AI actor with a write role | REPO settings.py:98-146 | A deterministic SYSTEM learner has no legal class today. LE0 adds class S. |
| Class H refuses only AI, so SYSTEM rows pass | REPO settings.py:108-115 | — |
| risk.limits.* is A/WRITE through RISK_GOVERNOR | REPO registry.py:209-218 | VOID. P4 R1 fixes it (D-23, HUMAN rows only). |
| promo.* is A/WRITE | REPO registry.py:221-230 | VOID. Brain B0 sets reach NEVER but keeps class A, so nobody could write promo.* at all. LE0 makes it class H, HUMAN only. |
| learn.* and lab.* are H/NEVER; inv.* is C/NEVER; bench.* is H/NEVER | REPO registry.py:220, :239, :245 | — |
| universe.active_set is still A/WRITE via RISK_GOVERNOR | REPO registry.py:201-208 | Void role. It is not a learning layer. It is flagged and not touched here (N14). |
| LATER_PHASE_CLASSES bans the class names Learn, LabCtl and Promo | REPO tests/architecture/rules/scope.py:190-197 | — |
| SCOPE-EMPTY: a package owned by a later phase must stay empty until it is granted | REPO scope.py:63 | trader.learn needs an exact early grant in LE4. |
| src/trader/learn and src/trader_lab exist as placeholders | REPO | — |
| AR-P-14 exit key `live_parameter_write_paths = 0` | REPO docs/ARCHITECTURE.md:358 | Contradicts row 139. LE0 redefines it. |
| AR-P-16 "PromotionPolicy via GOVERN" | REPO docs/ARCHITECTURE.md:360 | Void wording. |
| AR-S-22 table names: training_example, autopsy, cf_case, cf_mark, pattern, memory_record, lesson, hypothesis, trial_ledger, report | REPO docs/ARCHITECTURE.md:304 | These names are kept. |
| LR-34 forbids even an automatic DOWNWARD size change on drift | REPO docs/LEARNING_RESEARCH.md | Contradicts row 139. LR-44 (demotion pin) and LR-47 (loss-event hold) are kept. |
| Kelly: CLAMP f_new = min(computed, f_old); increases only weekly, at a new closed-equity high, after a non-loss, at most +25% per 7 days; decreases at once | P4 R6 :792-808 | — |
| Multiplier chain: vol, drawdown (1 up to 3%, then down to 0.25), day, streak, resume, session | P4 R6 :810-816 | — |
| Later downward-only factors have a reserved slot | P4 D-08, HA-04 :1497 | m_learn takes it. |
| trade_intent_id hashes strategy_version_id and book | P4 R2 | — |
| PaperVenue v1: fill_model_version UNCALIBRATED, impact coefficient 0 | P5 section 8, E15 | — |
| "shadow trading" = the PAPER book beside LIVE | P5 HO13-05 | — |
| VenueCore is L0 and shared with trader_lab | P5 HO13-01 | — |
| audit_log has a hash chain and is written before the effect | P5 E4 | — |
| Weights: n_eff >= 150, LCB90, n0 300, step 0.10 a day, half-life 30 d, local cap 0.15, no PnL input | BR B3 | — |
| Calibration: power map a in [0.2, 1.5], accepted on a gain >= 0.002 nats | BR B3 | — |
| Weight and calibration snapshots daily at 00:30 UTC | BR B8 | — |
| If FINAL does not beat the pool, code may only lower debate.max_per_day | BR B9 | — |
| Decisions flow to PAPER | BR B17 | — |
| Conditional plans plus a trigger engine in core (Phases 10-11) | BR AMENDMENT 1 | — |
| Knowledge cards are HUMAN data, fenced in the pack | BR AMENDMENT 2 | — |
| Router: 14 visible cores (ids 2-15), Cortex-A72 class, no GPU | project memory; BR C30, BR6 | trader-vps memory-high 5 GiB; trader-brain cpu-list 8-13. |
| numpy is in the lab lock group only | REPO pyproject.toml:74-76 | — |

---------------------------------------------------------------------------------------------------

## 2. CONFLICTS BETWEEN THE REPORTS AND HOW THEY ARE RESOLVED

C1. **Where the learned state lives, and who writes it.**
- The positions:
  - quant: plain learn.* keys;
  - architect: a class S pointer to an immutable AdaptationSet;
  - safety: a versioned LearnedConfig document.
- **Decision:**
  - ONE immutable, content-addressed manifest, the **AdaptationSet** (`ads_` id). It is the same object as safety's LearnedConfig.
  - ONE new class S key, `adapt.active_set`, points to it.
  - Every change is a new config row:
    - actor SYSTEM, written only by `AdaptActivator`, with evidence ids; or
    - actor HUMAN, for undo, restore or pin;
    - never AI.
  - The manifest schema is closed and has no field able to express a hard limit, so "never class H" holds by construction.

C2. **promo.* class.**
- Brain B0 changes only the reach (to NEVER) and leaves class A. Class A needs an AI actor, so nobody could write promo.*.
- **Decision:** promo.* becomes class H, AI NEVER, HUMAN rows only (LE0). The LR 8.3 numbers are its proposed defaults.
- If B0 has not landed when LE0 runs, B0's promo line is dropped and LE0 owns it. Match by content.

C3. **Who may write learner hyperparameters.**
- **Decision:** generalise P4 D-23 into one constant: `HUMAN_ONLY_PREFIXES = ("risk.limits.", "promo.", "learn.", "lab.", "bench.")`, plus any prefix P5 C-27 already added.
- A SYSTEM or AI row under any of them is CLASS_VIOLATION.
- The learner can never tune its own evidence rules, its freeze switch or the promotion policy.

C4. **What the freeze does.** Five positions:
- requirements: both directions stop, safety demotions still run;
- quant: FREEZE plus FREEZE_ALL;
- architect: FULL, HOLD_GAINS and REVERT;
- safety: soft by default, with hard as an option;
- test strategist: stop everything.

**Decision:** `learn.freeze.mode` = OFF | HOLD | FULL | REVERT_TO_BASELINE.

| Mode | Effect |
|---|---|
| HOLD (the portal button, recommended) | Stops every LOOSEN and NEUTRAL change. Risk-reducing changes and automatic rollbacks keep working. |
| FULL | Nothing learned changes at all. |
| REVERT_TO_BASELINE | Restores the baseline set, then becomes FULL. |

- In every mode the P4 Risk Engine, its multipliers and its trips work unchanged, because they are risk code, not learning.
- Measurement never stops.
- An automatic SAFE-HOLD (learner fault and similar) behaves as HOLD and clears itself.

C5. **The statistical kernel for upward moves.** The candidates were the mixture SPRT, the PrPl-EB confidence sequence, the normal mixture, a restartable upper CUSUM, Diebold-Mariano and O'Brien-Fleming. **Decision:** one kernel, computed in Decimal:
- (a) LOOSEN gates use a **one-sided empirical-Bernstein e-process** on bounded, clipped paired differences. This is the supermartingale behind Waudby-Smith and Ramdas, JRSS-B 2024, Theorem 2. It is valid at every look and assumes no Gaussian distribution.
- (b) Its two-sided PrPl-EB confidence sequence is used for display and for non-inferiority.
- (c) Several proposals in one lineage are charged to **e-LOND** (Xu and Ramdas 2024).
- (d) The normal-mixture boundary is used only for the portal's "trades still needed" and ETA.
- (e) CUSUM is used for every downward detector and for recovery.
- Diebold-Mariano and O'Brien-Fleming survive only as display or golden cross-checks, never as deciders.

C6. **Decay thresholds.** The proposals ranged over a false-alarm interval (ARL0) of 123, 200 (LR 8.5), 300, 600, 740 and 2,000. The test strategist showed that hard nulls (gaps, serial correlation, sigma misestimated) cut ARL0 by 40-58%. **Decision:**
- THROTTLE is designed at ARL0 600 (pd). OFF is designed at ARL0 2,000 (pd).
- LH5 must show at least half of each on hard nulls.
- LR 8.5's ARL0 200 is rejected for demotion.

C7. **Multiplier shape.** The proposals were a continuous m, 3 levels and 5 levels. **Decision:** one learned factor `m_learn = m_state x m_regime x m_exec x m_symbol` in the P4 clip chain (HA-04 slot). Each part comes from a discrete set:

| Part | Values |
|---|---|
| m_state | {1, 0.5, 0} |
| m_regime | {1, 0.5, 0} |
| m_exec | {1, 0.5} |
| m_symbol | {1, 0.5, 0} |

It is never above 1.

C8. **Canary versus probation.**
- **Decision:** every promoted change, and every new version, enters PROBATION at m_state 0.5 for all new entries.
- The replaced version keeps running in shadow on the same opportunities, as the "shadow incumbent".
- The paired comparison always uses the SAME fill model on both sides. The new version's real trades are re-marked by the paper fill model for pairing.
- Real-versus-modelled cost is judged separately (RB5).
- This gives live pairing without traffic splitting.

C9. **Calendar floors versus trade floors.** The LR template dwells add up to 7 + 21 + 30 days. **Decision:**
- Gates count independent observations.
- Small calendar floors keep regime and weekday diversity: 3 days in shadow, 2 days in paper, and a 5-day probation for parameter steps; 14 days for new strategies.
- No downward move ever waits for a calendar floor.

C10. **The unit of evidence.** The proposals were 1-hour thinning, 15-minute slots, spacing by holding horizon, and decision episodes. **Decision:** the observation is an **episode**:
- key: (lineage, source, P4 R7 correlation cluster, 1-hour UTC bucket of the trigger time);
- value: the mean net R of its trades.
- The same underlying across the four families is one cluster.
- For brains, B3's HAC n_eff is unchanged.

C11. **Shrinkage.** The proposals were n0 = 300, 180 or 100, and gates on raw versus shrunk evidence. **Decision:**
- Estimates, ranking and m_regime use DerSimonian-Laird n0, clamped to [50, 1000], default 180.
- LOOSEN gates use RAW paired evidence of the scope only, so a parent's good record can never promote a cell.
- Brain cells keep n0 300.

C12. **Variants per study.** The proposals were K = 8, 5 or 4. **Decision:**
- K = 4 (pd), H key, maximum 8.
- Each variant is its own e-LOND proposal, ordered at registration by deterministic priority, so no Bonferroni split is needed.

C13. **Half-life.** **Decision:** 60 days for rule and trade statistics (M§40, requirement STAT-07). 30 days for brain weights (B3).

C14. **Strictness of recovery.** The proposals were ARL0_up 300, 600 and 20,000. **Decision:**
- ARL0_up 2,000 (pd) moves a switched-off cell to PROBATION at half size only.
- Its first book trades are watched by a fast-initial-response CUSUM.
- LH5 reports the fleet-wide false-recovery rate. If it is above 1 per 30 days, the design moves to 5,000.

C15. **Uncalibrated paper fills** (P5 HO13-04). **Decision:**
- Shadow and paper evidence may support a LOOSEN only when it passes at 2x cost stress with worse-of fills.
- A LIVE scope reaches ACTIVE only after its LIVE probation with real fills.
- Before GO LIVE everything is PAPER anyway.

C16. **Kelly bucket key.** **Decision:**
- MINOR versions share their lineage's P4 Kelly bucket, with CLAMP kept. Otherwise every parameter step would reset to BOOTSTRAP.
- A MAJOR version gets its own bucket at min(initial, pooled). This is a P4 amendment, landed in LE5.

C17. **New closed-equity high for up-moves.** **Decision:**
- That rule stays P4's Kelly law only.
- Learning up-moves need no active loss event (daily latch, any trip, drawdown >= 3% from HWM_closed; LR-47 analogue). They do not need a new high.

C18. **When measurement and down-switching start.** The positions: the requirements analyst wanted it right after Phase 5; quant and architect wanted Phase 13. **Decision:**
- Right after Phase 5 and B17, on PAPER: LE4 measurement, then LE5 and LE6 downward switching. This is the user's priority, and LIVE stays locked.
- Until Phases 10-11 the lineages are the brain plan families.
- Every risk-increasing parameter change still follows M§84: Phase 12 replay screen, Phase 13 shadow, Phase 14 gate.

C19. **Routing test.** Diebold-Mariano with 3-day persistence (quant) versus a paired CS (safety). **Decision:** the C5 kernel at alpha 0.05. Diebold-Mariano is display only.

C20. **LEARNING_RESEARCH basis.** **Decision:** one amendment block in LE0:
- the policy is the user's;
- rungs follow M§53, and SHADOW means parallel PAPER;
- CONTROLLED LIVE is the P4 0.10 share;
- LR-34 becomes "downward throttles are automatic";
- section 9 GOVERN is void;
- the 8.3 dwells are replaced by section 5 of this plan.
- LR-24, LR-30, LR-44 and LR-47 are reused unchanged.

C21. **The fast break detector.** Quant set ARL0 at about 344 trades. **Decision:** raise it to 2,000 (pd).
- Its delay at -0.50R grows from about 26 to about 41 observations.
- P4's streak, drawdown and day multipliers and its trips already protect during that window.

C22. **The minimum before any learned change.** The positions were: 2 trades (increment clip), 3 trades, or 30. **Decision:**
- Class C `inv.learn.min_events_floor` = 30 for every statistics-driven change, in both directions.
- Incident-driven rollbacks (protection failure, P4 trip) are exempt.
- The CUSUM increment is also clipped at h/2, and R is winsorised at +/-3R for variance estimates.

C23. **MINOR versus MAJOR.** The test strategist made any threshold lowering MAJOR. The user explicitly allows "thresholds, timeframes, stop distances". **Decision:**
- MINOR = values inside the declared ParamSpec bounds, at most 1 grid step and 20% relative per change, and at most +50% trade frequency per change.
- MAJOR = new logic, a new primitive, a new family, or a changed bound.
- The test strategist's frequency concern is covered by the LOOSEN ladder, the 50% cap and RB9.

C24. **Own-impact exclusion.** **Decision:**
- It applies to shadow and counterfactual observations and to pattern statistics: 300 s after our own fill on that symbol.
- It never applies to our own book trades, which always count.

C25. **The freeze before Phase 5** (there is no config table yet). **Decision:**
- The value lives in the brain settings snapshot. It is changed by a `learn.freeze` verb in the B7 admin table and journaled as the brain record LEARN_FREEZE.
- P5's ingest converts it to HUMAN config rows (LE3).

---------------------------------------------------------------------------------------------------

## 3. WHAT THE BOT MAY CHANGE BY ITSELF AND WHAT IT NEVER MAY

### 3.1 MAY change by itself: the closed enum `LearnLayer` (9 members)

Every change is computed by deterministic code from recorded rows. An AI may only PROPOSE a hypothesis or a variant. It never supplies a metric, a label or a gate input (LR-04).

| Layer | What exactly | Range | TIGHTEN (immediate) | LOOSEN (evidence ladder) | Source |
|---|---|---|---|---|---|
| L1 BRAIN_WEIGHT | pool weight per (provider, model, cli_major, role, horizon) x family x regime_bucket | B3 rules | exclusion at UCB90 < 0; skill-CUSUM halving | B3 daily move (NEUTRAL) | row 139; M§8, M§9 |
| L2 BRAIN_CALIBRATION | power-map exponent a per cell | [0.2, 1.5], at most 0.10 a day | lowers top-class probability | raises it | M§72; B3 |
| L3 ROUTING | order inside a role's fallback chain, among enabled and eligible brains; debate.max_per_day may only be lowered | B4 chains | lowering the debate count | reordering (NEUTRAL) | M§8, M§70; B9 |
| L4 RULE_PARAM | a numeric parameter of a rule plan, a validated spec or a brain plan-shaping parameter | inside the declared ParamSpec | per the direction register | per the register; a missing entry counts as LOOSEN | row 139 |
| L5 RULE_STATE | state per lineage and per cell: ACTIVE, THROTTLED, OFF, PROBATION, RETIRED, giving m_state | {1, 0.5, 0} | down or off | recovery to PROBATION, then ACTIVE | row 139; M§39 |
| L6 REGIME_PREFERENCE | m_regime per (lineage, family, regime bucket) and the ranking score | {1, 0.5, 0} | down | up one level per 7 days | row 139 |
| L7 SYMBOL_THROTTLE | per-symbol entry block or m_symbol 0.5, for at most 14 days, driven by execution quality only | downward only | add | expiry only (no learned release) | M§15; safety N13 |
| L8 COST_MODEL | fitted slippage, impact and fee coefficients, and m_exec per (family, liquidity tercile); never the formula | — | raising a cost; m_exec 0.5 | lowering a cost (at least 200 fills) | LR-18; M§75, M§76 |
| L9 STRATEGY_VERSION | promote or demote a validated version (MAJOR), or retire it | M§53 rungs | demote or retire | promote | M§34, M§36, M§37 |

- m_learn is the product of the L5, L6, L7 and L8 factors. It is not a layer of its own.
- P4's Kelly evidence ladder is risk code and stays P4's.

### 3.2 NEVER changes, whoever asks

Enforced by type, by HUMAN-only registry rows, by static scans and by mutations.

- **N1. Every risk.limits.* key.** This includes per-trade risk, exposure, leverage and family leverage, daily loss, drawdown and its action, loss velocity, consecutive losses, CVaR, stress, margin fraction, allowed families and margin types, the per-pair liquidity limits (P4 Amendment 1) and controlled_live_capital_fraction.
- **N2.** exec.entry.max_slippage_bps.* and exec.manual.symbol_lock (HUMAN rows only; P5 C-27, C-30).
- **N3. The kill switch, trips and human verbs:**
  - trips and their thresholds; RESUME; STOP LIVE; GO LIVE and the LiveAuthorization;
  - Emergency Stop, Close All, Cancel Orders; recon.resolve.
- **N4. Method constants:** risk.inv.*, inv.*, the P4 sizing chain, the Kelly law, the multiplier floors.
- **N5. The learner's own rules:** promo.*, learn.*, lab.* and the freeze. "The bot cannot lower the bar it must clear."
- **N6.** bench.* and every benchmark. The 10,000 USD daily figure and the 1,000,000 objective never enter any objective, reward, evidence pack or gate.
- **N7. Provider and quota settings:** ai.book (PAPER or LIVE); provider enable, accounts and terms; budgets and cadence; role eligibility and quorum rules.
- **N8. Code and its parts:** prompts, the strategy grammar and its primitives, detectors, the regime classifier, label and score definitions, the cost-model formula, knowledge cards and the terms register. These change only through a human-approved software release.
- **N9. Account settings:** position and asset mode, transfers, keys, withdrawals. Margin type and leverage stay P4 per-order decisions inside the limits.
- **N10.** The user's manual positions and orders. Manual trades (origin MANUAL) never enter learning statistics.
- **N11.** The audit and change journals: append-only, never relabelled or deleted.
- **N12.** Any rule that sizes on losses: averaging down, adding on the loss side, or a larger re-entry. These are refused at grammar level (P4 RK-54, RK-55; M§26).
- **N13.** Any per-symbol LOOSEN. Per-symbol changes are downward only, which closes the "teach-then-exploit a thin pair" path.
- **N14.** universe.active_set. It is not a learning layer, and its void A/WRITE row is left for its owner phase.

**Boundary:** a brain's per-cycle conditional plan is a DECISION, not a standing rule. The plan validator and the Risk Engine bound it, and M§63 logs it.

### 3.3 Governing rules (class C or code; no key can switch them off)

- G1. **Reduce fast, restore slow:**
  - a TIGHTEN applies at once;
  - a LOOSEN climbs the ladder;
  - MIXED counts as LOOSEN;
  - a key missing from the direction register counts as LOOSEN.
- G2. **One trade never changes anything.** Every statistics-driven change needs at least 30 observations (`inv.learn.min_events_floor`) in its stream since the last change (M§28).
- G3. **No loss feedback upward.** No input that can raise anything is a loss streak, a drawdown, USD PnL or a benchmark. Appending a loss never raises any learned output (M§26, M§44).
- G4. **No LOOSEN inside a loss event:** the daily latch, any P4 trip, or a book drawdown of 3% or more from HWM_closed.
- G5. **No exploration with real money.** Variants run only in shadow and paper. LIVE sees only versions that passed, first at half size (M§52).
- G6. **Journal before effect.** The audit row comes first, then the effect. Every change can be undone in one step.
- G7. **Learning is never in the order path.** Its output is a cached pointer read. If the learner is down, trading continues on the last set (LR-06).
- G8. **Books are never pooled.** Hypothetical rows never count for any LIVE up-move or any gate. Paper is never shown as a balance.

---------------------------------------------------------------------------------------------------

## 4. ARCHITECTURE

### 4.1 The loop (M§86) mapped to components

TRADE COMPLETED leads to:
1. `TrainingRecorder` writes the TrainingExample (LE4).
2. The C1 autopsy runs (LE4); the AI pass follows (LE11).
3. The episode observation is written.
4. Two consumers read it:
   - `DecayWatch` and `RecoveryWatch` (LE6), producing TIGHTEN changes and recovery;
   - `ShadowLedger`, via pairing (LE9), feeding `ChangeGate` (LE10), which produces LOOSEN changes.
5. Both go through `AdaptActivator` (LE5) to a new AdaptationSet and the pointer `adapt.active_set`.
6. Three readers see the new set at their next evaluation:
   - the trigger engine and scanner (versions and cells);
   - P4 (m_learn);
   - the brain pack (playbook).

In parallel:
- pattern discovery, memory and lessons (LE11);
- Lab re-tune producing proposals (LE12);
- MAJOR versions through `PromotionDesk` (LE13);
- the knowledge memory feeding future decisions through the brain pack.

### 4.2 Placement

| Where | What | Layer rules |
|---|---|---|
| L0 `src/trader_domain/` (pure: no I/O, no clock, no float in the learning kernel) | learn_vocab.py (LE0); learn_stats.py and learn_seq.py (LE1); learn_records.py, learn_adapt.py and learn_view.py (LE2); learn_decay.py (LE6); learn_gate.py (LE10); brain_weights.py changes (LE3) | imports nothing of trader |
| core `src/trader/learn/` (record/, adapt/, shadow/, memory/, promote/) | TrainingRecorder, CfLedger, AutopsyRunner, CellStats, RealismAudit, AdaptBook, AdaptActivator, FreezeState, DecayWatch, RecoveryWatch, ShadowEngine, ShadowLedger, ProposalQueue, ChangeGate, ProbationMonitor, RollbackGuard, MemoryBook, PatternScanner, ReportBuilder, PromotionDesk, AdaptAdmin | imports trader_domain, trader.store, trader.bus and trader.config (read). Contract AR-P-14-LEARN forbids trader.execution, trader.adapters, trader.recon, trader.risk, trader.marketdata, trader.admin.vault, trader_harness and trader_dash. Class names avoid Learn, LabCtl and Promo. |
| core `trader.risk` (P4) | consumes AdaptView through an L0 port; the factor m_learn | AR-P-04-RISK already forbids importing trader.learn |
| core trigger engine and scanner (Phases 10-11) | read AdaptView; stamp strategy_version_id (rv_) and adapt_set_id | L0 port only |
| core `trader.agent.brain` | WeightBook snapshots become proposals; PackBuilder reads playbook sections | never imports trader.learn (journal or bus only) |
| process `trader_lab` (separate uid, nice 19) | ReplayWorker, re-tune studies, CPCV, DSR, PBO (numpy) | AR-R-01: trader_domain plus numpy; market.db read-only; writes hashed result files only |
| trader-brain container | unchanged; adds the TRADE_REVIEWER and RESEARCH_ANALYST episodes (LE11) | no learning code runs there |
| portal | Learning Center (LE14) | AdminApi verbs on core.sock only |

### 4.3 Data

Tables, all in core.db through the trader.store single writer. The audit row is written in the same transaction, before the effect.

| Task | Tables |
|---|---|
| LE4 | training_example [A], autopsy [A], cf_case [A], cf_mark [A], learn_obs [A] (episode observations), learn_change [A] (ChangeRecords), learn_realism [A] |
| LE5 | adapt_set [A, immutable, PK ads_], rule_version [A, immutable], adapt_event [A] |
| LE9 | shadow_run [A], shadow_obs [A] (HYPOTHETICAL) |
| LE10 | adapt_proposal [A], adapt_eval [A] |
| LE11 | pattern [M], memory_record [A], lesson [M], hypothesis [M], report [A] |
| LE12 | trial_ledger [A, hash-chained] |

- Size: about 1-3 MB a day at 100 trades a day plus shadow (estimate). Nothing is ever deleted (LR-35, M§40).
- Learning never reads secrets, the vault or bench.*.
- Anything sent to a brain carries fractions and R only, never a balance.

---------------------------------------------------------------------------------------------------

## 5. UNITS, STATISTICS AND GUARDRAILS (every number is pd)

### 5.1 Net R and the shortfall identity

- `R_unit = |P_entry_plan - P_stop_plan| x Q_filled x contract multiplier`. It uses the PLANNED entry and stop, so slippage shows up as R.
- COIN-M: `Q x contractSize x |1/P_stop - 1/P_entry|`, in coin.
- `R_net = (realised PnL - fees +/- funding) / R_unit`.
- With s = +1 for long and -1 for short, `R_net` equals the sum of:
  - `R_signal = s (M_exd - M_dec) Q / R_unit`;
  - entry cost `-s (P_fill_in - M_dec) Q / R_unit`, split into delay `-s (M_arr - M_dec)` and spread or impact `-s (P_fill_in - M_arr)`;
  - exit cost `s (P_fill_out - M_exd) Q / R_unit`;
  - `-fees / R_unit`;
  - `funding / R_unit`.
- The identity is exact in Decimal for every trade, including partial and multi-TP legs (quantity-weighted).
- Basis: implementation shortfall, Perold 1988 (bibliographic).

### 5.2 Observation, n_eff, estimates

- **Episode observation:**
  - key: (lineage, source BOOK | SHADOW | CF, P4 R7 correlation cluster, 1-hour UTC bucket of the trigger time);
  - value: the mean R_net of its trades;
  - `learn.evidence.episode_bucket_s` 3600.
- **n_eff** = Kish(weights) / DEFF_hat / HAC_factor:
  - DEFF_hat is the cluster-robust variance ratio, floored at 1 (Cameron and Miller 2015; Kish 1965, bibliographic);
  - HAC is Newey-West where holding periods overlap.
  - Reference: 6 trades per episode at correlation 0.6 counted per trade gave a false-positive rate of 0.197 against a nominal 0.05; counted per episode it gave 0.038 (test strategist, COMPUTED).
- **Decay weights** `w = 2^(-(t_now - t_i)/H)`:
  - H = 60 days for rules (`learn.stats.half_life_days`), 30 days for brains (B3);
  - windows: long (all), medium (90 days), recent (14 days);
  - if long and decayed estimates differ in sign, the value nearer 0 is used (LR-35);
  - a RECENT_ONLY result never passes a gate (M§40).
- **Shrinkage:**
  - `mu~ = (n_eff mu^ + n0 mu_parent)/(n_eff + n0)`, `se~ = s/sqrt(n_eff + n0)`;
  - n0 = s^2/tau^2 by DerSimonian-Laird, clamped to [50, 1000], default 180;
  - parents: cell to lineage; MINOR version to parent version at 30% of its n; plan family to all plan families.
  - Used for estimates, ranking and m_regime. Never used for LOOSEN gates (C11).
- **Bounds:** LCB90 and UCB90 = mu~ -/+ 1.2816 se~.
- **INSUFFICIENT_DATA** below n_eff 30, or when the half-width is above 0.5R (M§41).
- **Hierarchy over 823 pairs:** symbol, then family, then universe. A pair cell never claims anything alone below its floor (STAT-08).

### 5.3 Downward detectors (TIGHTEN lane; no calendar floor)

**Slow CUSUM** per lineage, on BOOK plus thinned SHADOW observations:
- `x = clip((mu_ref - R)/sigma_ref, -h/2, +h/2)`; `S = max(0, S + x - k)`.
- `k = (mu_ref - mu_bad)/(2 sigma_ref)`.
- mu_ref = the lower bound accepted at the version's last gate. It is 0 for un-gated brain plan families.
- `mu_bad = min(mu_ref - learn.decay.shift_R 0.15, learn.decay.bad_floor_R -0.05)`.
- sigma_ref is robust: winsorised at +/-3R, the upper 90% confidence sd, floored at 0.5R.
- h is solved deterministically from the ARL0 targets with Siegmund's approximation:
  - `ARL(D) = (exp(-2Db) + 2Db - 1)/(2 D^2)`, with `b = h + 1.166`;
  - computed in Decimal at version registration and stored in the monitor record.
- Two levels:
  - THROTTLE at ARL0 600 (`learn.decay.arl0_throttle`);
  - OFF at ARL0 2,000 (`learn.decay.arl0_off`).

**Fast break CUSUM:** same form, with mu_bad_fast = -0.50R (`learn.decay.fast_bad_R`), ARL0 2,000, action OFF.

COMPUTED today (Siegmund, Gaussian, sigma 1.3R, mu_ref +0.10R). These are mean observations to alarm:

| Detector | design h | true mean +0.10 | 0.00 | -0.05 | -0.15 | -0.30 | -0.50 | -1.00 |
|---|---|---|---|---|---|---|---|---|
| slow, THROTTLE (k 0.058) | 15.6 | 600 | 230 | 162 | 97 | 59 | 38 | — |
| slow, OFF (k 0.058) | 23.5 | 2,000 | 453 | 286 | 155 | 91 | 58 | — |
| fast, OFF (k 0.231) | 10.5 | 2,000 | 671 | — | — | 81 | 41 | 18 |

- The quant's and test strategist's Monte Carlo agreed with Siegmund within about 5% on iid data.
- Hard nulls cut ARL0 by 40-58%. LH5 must measure at least 300 (THROTTLE) and 1,000 (OFF) on hard nulls, or the design targets are doubled.
- False alarms in calendar terms = observations per day / ARL0. Example: one rule at 30 observations a day falsely throttles about once every 20 days and falsely switches OFF about once every 67 days. The portal shows the fleet total.

**Other downward detectors:**
- **m_regime** per cell, from the shrunk cell estimate at n_eff_cell >= 50 (`learn.cell.min_n_eff`):
  - 0 if UCB90 < 0;
  - 0.5 if LCB90 < 0 <= UCB90;
  - 1 if LCB90 >= 0 or n_eff_cell < 50.
- **m_exec** per (family, liquidity tercile): a CUSUM on slippage error (realised bps - modelled bps), reference 0, k 2 bps (`learn.exec.slip_k_bps`), ARL0 600.
  - An alarm sets m_exec 0.5 and starts a cost-model raise (L8).
  - It is cleared only by a new cost_model_version (at least 200 fills).
- **m_symbol** (L7). Triggers are execution quality only, never PnL:
  - slippage-cap hits on more than 30% of entries over at least 10 attempts;
  - a protection incident;
  - 3 or more exchange rejects in 24 h;
  - a market-integrity verdict.
  - Duration 7 days (`learn.symbol.throttle_days`), at most 14 days, expiry only.

### 5.4 Rule-state machine (L5; each transition is a ChangeRecord journaled before effect)

| From | To | When |
|---|---|---|
| ACTIVE (m 1) | THROTTLED (0.5) | slow S > h_THROTTLE |
| any | OFF (0) | slow S > h_OFF, or a fast alarm. The lineage keeps running in shadow. |
| THROTTLED | ACTIVE | upper CUSUM restarted at the throttle (reference mu_bad to mu_ref, ARL0_up 600) crosses; S back at 0; at least 3 days; no loss event; mode OFF |
| OFF | PROBATION (0.5) | on thinned post-OFF shadow observations only: upper CUSUM (ARL0_up 2,000) crosses; at least 100 observations; at least 7 days; shrunk mean > 0; no loss event; mode OFF |
| PROBATION | ACTIVE | 50 book trades and 5 days without alarm. The CUSUM starts at S0 = h/2 (fast initial response, Lucas and Crosier 1982, bibliographic). |
| any | RETIRED | 3 OFF events in 90 days, or the anytime-valid UCB of all post-gate evidence below 0. A retired lineage returns only as a new version. |

COMPUTED delays for recovery at ARL0_up 2,000 (observations): true +0.10R about 286; +0.20R about 155; +0.30R about 105. A rule truly at -0.15R falsely recovers about once in 20,700 observations.

### 5.5 Upward ladder (LOOSEN lane)

**Paired statistic:**
- For a pre-registered study (the champion plus at most K = 4 variants), on each episode slot both see:
  - `d = clip(R_variant - R_champion, -3R, +3R)`;
  - R = 0 for a version that did not trade, so trade selection counts;
  - both sides use the same fill model and costs at 2x stress (`lab.slip.stress_multiple` 2.0), with worse-of fills.
- Map `x = (d + 3)/6`, so x is in [0,1].

**e-process** (one-sided, H0: E[d] <= 0, i.e. E[x] <= 0.5). This is DERIVED from the supermartingale behind the PrPl-EB bound:
- `log E_t = sum lambda_i (x_i - 0.5) - sum v_i psi_E(lambda_i)`;
- `v_i = 4 (x_i - mu^_(i-1))^2`;
- `psi_E(l) = (-ln(1-l) - l)/4`;
- `lambda_t = min( sqrt(2 ln(2/alpha) / (sigma^2_(t-1) t ln(1+t))), 0.75 )`;
- `mu^_t = (1/2 + sum x)/(t+1)`; `sigma^2_t = (1/4 + sum (x_i - mu^_i)^2)/(t+1)`.
- Status: the PrPl-EB formula was verified from the paper by two reports. The one-sided e-process form is DERIVED and must be re-checked against the paper in LE1 with a golden.
- A variant passes discovery when `E_t >= 1/alpha_j`.

**e-LOND** (Xu and Ramdas, AISTATS 2024, PMLR 238, verified by the safety report; FDR <= alpha under arbitrary dependence):
- `alpha_j = alpha x gamma_j x (D_(j-1) + 1)`, with `gamma_j = 1/(j(j+1))`;
- alpha = 0.10 (`learn.gate.fdr_alpha`) per lineage per 90-day epoch.
- Thresholds with no earlier discovery, COMPUTED: 20, 60, 120, 200, 300, 420, 560, 720 for j = 1..8. Each discovery divides the later thresholds by (D+1).
- Variants are numbered at registration by deterministic priority: the Lab plateau score, then id.

**Stages for an L4 parameter step:**

| Stage | Requirements |
|---|---|
| S0 PROPOSED | Pre-registered BEFORE its window opens: exact before and after values, scope, success criteria, proposer, hash. It enters the trial ledger. Replay screen (M§28 BACKTEST): the Phase 12 backtester over the last 90 days of recorded bars, at 2x costs; the variant's paired mean d must be >= -0.02R and its own expectancy >= 0. |
| S1 SHADOW (zero orders; the genuine forward out-of-sample step) | discovery `E >= 1/alpha_j`; at least 100 paired episodes (n_eff); at least 5 symbols (3 for TradFi, quarterly and COIN-M); at least 2 regime buckets with at least 20 each; at least 3 UTC days; the variant's own net LCB90 >= 0 at 2x stress; the robustness checks of 5.6 |
| S2 PAPER (fresh data after S1) | at least 50 paired paper trades (n_eff >= 40) and 2 days; CS lower bound of d at one-sided 95% >= -0.05R with mean d > 0; paper slippage <= 1.5x the model; trade frequency within +/-50% of the S1 prediction; no protection incident |
| S3 PROBATION (the champion's book: PAPER before GO LIVE, LIVE after) | m_state 0.5 for max(50 book trades, 5 days); the old version runs as shadow incumbent; rollback triggers 5.7 armed |
| S4 ACTIVE | probation passed. The step to m_state 1 counts as one up-level. |

**Other LOOSEN gates:**

| Change | Gate |
|---|---|
| L1 weights | B3 rules unchanged |
| L2 calibration | B3 rule (n_eff >= 150, gain >= 0.002 nats walk-forward) and at most 0.10 a day in a |
| L3 routing | C5 kernel on paired role-score differences (Brier difference mapped to [0,1]); alpha 0.05; n_eff >= 150 paired; at most 1 change per role per 7 days |
| L6 up | one level per 7 days; evidence recorded after the last down step only; no loss event |
| L8 lower cost | at least 200 fills per (family, order type); CS upper bound of realised cost below the model; at most -10% per 7 days |
| L9 MAJOR | section 5.9 |

**Step caps:**
- One parameter per change, or one Lab-validated pair.
- At most 1 grid step and at most 20% relative.
- Never outside the declared bounds.
- A predicted frequency increase above 50% is refused.

**Cooldowns and rate limits:**
- After a LOOSEN in a scope, the next LOOSEN there waits max(7 days, 100 trades of the scope).
- After a rollback the scope waits 14 days. Re-promotion uses only rows recorded after the rollback.
- 3 rollbacks or demotions in 90 days retire the lineage.
- Global caps:
  - at most 3 LOOSEN effects per UTC day;
  - at most 1 per lineage per 7 days;
  - at most 20% of active lineages changed per week;
  - scopes in probation cover at most 30% of trailing-7-day trades.
- One LOOSEN in flight per scope. Overlapping scopes are serialised.
- TIGHTEN has no cooldown.

### 5.6 Robustness checks (every LOOSEN; all must pass)

- Mean d > 0 after removing the top 5% of episodes by |d|.
- No symbol holds more than 20%, and no UTC day more than 25%, of the sum of max(d, 0) (the BUC-05 concentration logic).
- Signs agree between the first and second half of the window.
- Plateau: both grid neighbours of the new value have CS centres >= 0 (LR param_stability).
- Long and recent windows agree in sign, unless a significant change point exists.
- Excluded episodes are at most 30% of the window. Above that the stage clock pauses.

**Exclusions:**
- integrity verdict not CLEAN;
- data-quality flags;
- symbols under the P4 liquidity floors;
- listings younger than 72 h;
- own impact (300 s, shadow and CF only).
- Triggers with |r_60s| > 6 sigma go to a separate PUMP cell. It can change only pump-hunter rules, with doubled floors.

A LOOSEN carried mainly by ESTIMATE-labelled (spoof-sensitive) features needs 2x the episodes.

### 5.7 Probation and automatic rollback (deterministic code in core, at event speed)

| Id | Trigger | Action |
|---|---|---|
| RB1 | the paired CS (one-sided alpha 0.05) of d = R_new - R_incumbent has an upper bound < 0 | ROLLBACK |
| RB2 | the new version's FIR slow CUSUM reaches h_THROTTLE | ROLLBACK in probation; THROTTLE after probation |
| RB3 | the new version's slow CUSUM reaches h_OFF after probation | OFF |
| RB4 | the scope's drawdown in R exceeds the 99th percentile of the stationary-bootstrap drawdown at the same trade count, taken from its gate evidence | ROLLBACK |
| RB5 | realised cost > 1.5x the model over at least 30 fills, or slippage-cap hits on more than 20% of entries | ROLLBACK the execution-related change and raise L8 |
| RB6 | a protection failure, liquidation or EXCHANGE_FAULT linked to the scope | immediate ROLLBACK of every LOOSEN in probation touching it (no floor) |
| RB7 | any P4 trip or the daily latch | ROLLBACK every LOOSEN still in probation (no floor) |
| RB8 | L1, L2 or L3: Brier-skill LCB against the previous map < 0 over n_eff >= 50, or ECE > 0.10 | revert |
| RB9 | scope trade count over 24 h against the S1 prediction | > 2x: THROTTLE; > 3x: ROLLBACK (runaway) |
| RB10 | more than 30% of probation trades in flagged windows | pause the probation clock (no rollback) |

- A rollback is a TIGHTEN. It is immediate, audited first, and COMPONENT-WISE: only that component reverts.
- New entries use the parent at once. Open positions keep their plan and protection (MANAGE_ONLY).
- A parameter vector rolled back twice within 30 days is quarantined by hash until its cooldown ends.

Test acceptance (test strategist, COMPUTED for the paired-CUSUM form, re-measured for this design in LH1), within a 500-pair window:
- P(rollback | change worse by 0.15R) >= 0.95;
- P(false rollback | change better by 0.10R) <= 0.10.

### 5.8 Brain-specific additions (amendments to BR B3, B4, B7 and B8 in LE3)

- **Weight cells** gain the children family (4) and regime_bucket (6, regime_v0), partially pooled to the role-level cell with n0 300. Below child n_eff 150 the parent weight is used.
- **Skill CUSUM** per brain cell on `d = BS_clim - BS_i`:
  - shift 0.05 Brier-skill units (`learn.brain.skill_shift`), ARL0 2,000 forecasts;
  - an alarm halves that brain's weight at once. This bypasses the 0.10-a-day cap for that DOWNWARD move only, with a floor of 30 forecasts since the last change;
  - the weight is restored only by the normal B3 daily rule.
- **Overlay value** (metalabel role, CHAN2E-01 ADOPT): E[R | taken] against E[R | all triggers], with skipped triggers at their shadow R, against a random-skip baseline at the same rate. Until 50 closed outcomes per bucket and a passing reliability check, brains may only skip or shrink. Diagnostic only.
- **Plan skill:** a Brier score of p_tp_first against the barrier label for every forecast plan, traded or not.
- **EV calibration:** `EV_adj = min(stated, a + b x stated)`, with b clamped to [0,1]. It feeds `ai.ev_min_r` downward only.
- **Advisor scores:** Brier for BULL and BEAR; for RISK, the AUC of objection_level for STOP_FIRST or BAD_LOSS.
- **Shapley redundancy:** display only.
- **Trade PnL never ranks a brain** (B3, M57).

### 5.9 MAJOR versions and Champion/Challenger (L9; human-owned promo.*, LR 8.3 numbers as pd)

**LAB to PAPER:**
- at least 200 trades, 365 days and 3 regimes;
- OOS expectancy LCB >= 0 at 2x costs;
- walk-forward positive-window share >= 0.6 and degradation ratio >= 0.5;
- parameter stability >= 0.6;
- Monte Carlo 95th-percentile drawdown <= 0.30;
- matched-random baseline p <= 0.05;
- DSR >= 0.95; PBO <= 0.20; zero leakage flags;
- beats cash, buy-and-hold and short-and-hold at matched volatility (ratia-08);
- not CONCENTRATED (BUC-05);
- no LIQUIDATION_PATH on 2020-03-12, 2021-05-19 or 2025-10-10.

**PAPER forward:**
- absolute e-process on clipped R (H0 mean <= 0) at alpha 0.05;
- at least 100 trades, 14 days and 2 regimes;
- M§37 vetoes against the champion of its niche: drawdown, CVaR95, cost drag, stability and regime robustness each no worse than 10% relative, and the paired primary LCB > 0 when a champion exists.

**After the forward gate:**
- LIVE PROBATION at m 0.5 for max(100 trades, 14 days), then ACTIVE.
- The first LIVE use of anything needs GO LIVE (M§77). P4 CONTROLLED LIVE (0.10 share) bounds the whole account.
- Several challengers: e-BH on their e-values (Wang and Ramdas 2022, bibliographic), at most `promo.max_concurrent_challengers` 3.

**Demotion** (deterministic, immediate, no AI):
- CUSUM OFF level;
- RB4;
- a protection failure goes straight to OFF;
- an execution incident in 30 days gives THROTTLE;
- for brain plan families: a role quorum lost for 72 h gives THROTTLE;
- a data-quality failure for 12 h gives THROTTLE.
- Retirement after 3 demotions in 90 days.
- LR-44 (demotion pin) and LR-47 (loss-event hold) are kept.

### 5.10 Freeze, SAFE-HOLD, undo, pin, restore

| Mode | TIGHTEN (throttle, off, rollback, m down, cost raise) | NEUTRAL (weights, routing) | LOOSEN | Measurement and scoring | P4 Risk Engine |
|---|---|---|---|---|---|
| OFF | yes | yes | yes | yes | always |
| HOLD (button) | yes | no; brain exclusion and skill halving still apply | no; proposals queue, shown as WOULD_CHANGE | yes | always |
| FULL | no | no | no | yes | always |
| REVERT_TO_BASELINE | restores `learn.adapt.baseline_set`, then FULL | — | — | yes | always |

- **SAFE-HOLD** (automatic) acts as HOLD and clears itself when its cause clears. Causes:
  - learner exception;
  - audit unwritable;
  - clock verdict unusable;
  - Phase 3 global gate closed for more than 300 s;
  - manifest hash mismatch.
- **Unreadable freeze state** counts as FULL.
- **UNFREEZE:**
  - the queue is re-evaluated on a fresh snapshot;
  - evidence older than 7 days is re-checked;
  - the global rate limit prevents a burst (at most one step per parameter, after its cooldown).
- **UNDO** of one change creates an UNDO record:
  - reverting a LOOSEN needs one confirmation;
  - re-enabling a reduction needs a typed confirmation (it is an authority action) and stays inside every hard limit;
  - after an UNDO the scope carries a 7-day HUMAN_PIN. Soft triggers (RB2, RB3, RB9-throttle) are suspended; hard triggers (RB1, RB4, RB6, RB7) still act.
- **RESTORE** to any earlier ads_: a HUMAN row with a typed confirmation.
- **PIN** a scope: no learned change in that scope until unpinned.
- **Before GO LIVE** every activation acts on the PAPER champion. At GO LIVE the M§77 screen stays exactly as specified. The portal shows "changed since GO LIVE".

---------------------------------------------------------------------------------------------------

## 6. HOW FAST IT LEARNS (the user's point, in numbers)

Required observations per decision stay about constant. Calendar days = observations / rate.

| Decision | Observations needed | Days at 10 / 30 / 100 observations a day | Source |
|---|---|---|---|
| throttle after +0.10R becomes -0.15R | about 97 | 9.7 / 3.2 / 1.0 | COMPUTED, Siegmund |
| switch OFF at -0.15R | about 155 | 15.5 / 5.2 / 1.6 | COMPUTED |
| catch a break to -0.50R | about 41 | 4.1 / 1.4 / 0.4 | COMPUTED |
| recovery to PROBATION, true +0.20R (shadow) | about 155 | 15.5 / 5.2 / 1.6 | COMPUTED |
| paired parameter step +0.20R (S1, sd(d) 0.5-0.8R) | about 110-200 (median) | 11-20 / 4-7 / 1-2, plus S2 2 days and probation 5 days | architect SIM 110 (sd 0.5); quant SIM 108 (sd 0.63); safety 123 (sd 0.8) |
| paired parameter step +0.10R | about 310-750 | 31-75 / 10-25 / 3-8 | quant 312; architect 381; safety 490 |
| new strategy, absolute +0.20R (sd 1.3R) | fixed n 261; anytime-valid about 1.5-2x | — | COMPUTED |
| new strategy, absolute +0.10R | fixed n 1,045 | — | COMPUTED |
| brain weights leave equal | n_eff 150, about 2 days at 15 minutes | — | BR B3 |

- More trades a day make learning faster in proportion, but only if they are independent. Correlated trades in one cluster and hour count as about one.
- Shadow trading is the main accelerator. Every trigger of every lineage, including OFF ones and up to 4 variants, is scored on all eligible pairs with no orders. Thinned to one per cluster-hour, this gives about 4x more observations than book trades.
- Pairing is the second accelerator. Near-neighbour variants have sd(d) about 0.6R against about 1.9R between different rules (quant SIM), so about 4-9x fewer samples are needed.
- Why not cut corners (COMPUTED by the reports):
  - a t-test checked after every trade falsely promotes 32-39% of zero-edge variants within 500 trades, against 0.5-2% for the anytime-valid test;
  - naive daily switching makes about 10 switches in 60 days with no edge;
  - the best of 20 zero-edge variants shows "+0.2R over 50 trades" with probability 0.54.
- Honest limits:
  - a 0.05R edge needs thousands of observations whatever we do;
  - turning down takes tens to about a hundred observations, while turning up takes hundreds;
  - the bot learns LARGE differences fast, small ones slowly, and pure noise never.

---------------------------------------------------------------------------------------------------

## 7. CONFIGURATION KEYS

Unless noted, every key is class H, AI reach NEVER, HUMAN rows only (HUMAN_ONLY_PREFIXES) and pd. Each task registers its own keys in keys.py and its consistency rules in consistency.py, then regenerates `config/settings/defaults.export.toml`.

| Key | Default | Class | Task |
|---|---|---|---|
| adapt.active_set | "genesis"; pattern `^(genesis\|ads_[0-9A-HJKMNP-TV-Z]{26})$` | **S**, AI NEVER, SYSTEM via AdaptActivator or HUMAN | LE0 |
| learn.freeze.mode | OFF {OFF, HOLD, FULL, REVERT_TO_BASELINE} | H | LE0 |
| inv.learn.min_events_floor | 30 | C | LE0 |
| inv.learn.cusum_clip_ratio | 0.5 | C | LE0 |
| inv.learn.m_ceiling | 1 | C | LE0 |
| learn.evidence.episode_bucket_s | 3600 | H | LE4 |
| learn.stats.half_life_days | 60 | H | LE4 |
| learn.stats.max_halfwidth_R | 0.5 | H | LE4 |
| learn.record.path_horizon_s; learn.cf.mark_horizon_s | 86400; 86400 | H | LE4 |
| learn.cf.synthetic_bracket_atr | 1.0 | H | LE4 |
| learn.adapt.baseline_set | "genesis" | H | LE5 |
| learn.adapt.loss_hold_drawdown | 0.03 | H | LE5 |
| learn.adapt.max_loosen_per_day | 3 | H | LE5 |
| learn.adapt.max_lineage_share_per_week | 0.20 | H | LE5 |
| learn.adapt.max_probation_share | 0.30 | H | LE5 |
| learn.adapt.undo_pin_days | 7 | H | LE5 |
| learn.decay.shift_R; learn.decay.bad_floor_R | 0.15; -0.05 | H | LE6 |
| learn.decay.arl0_throttle; learn.decay.arl0_off | 600; 2000 | H | LE6 |
| learn.decay.fast_bad_R | -0.50 | H | LE6 |
| learn.decay.sigma_floor_R; learn.decay.winsor_R | 0.5; 3 | H | LE6 |
| learn.recover.arl0_up_throttled; learn.recover.arl0_up_off | 600; 2000 | H | LE6 |
| learn.recover.min_obs; learn.recover.min_days | 100; 7 | H | LE6 |
| learn.probation.trades; learn.probation.days | 50; 5 | H | LE6 |
| learn.retire.strikes; learn.retire.window_days | 3; 90 | H | LE6 |
| learn.cell.min_n_eff; learn.shrink.n0_min; .n0_max; .n0_default | 50; 50; 1000; 180 | H | LE6 |
| learn.exec.slip_k_bps; learn.exec.arl0 | 2; 600 | H | LE6 |
| learn.symbol.throttle_days; learn.symbol.max_days | 7; 14 | H | LE6 |
| learn.brain.skill_shift; learn.brain.skill_arl0 | 0.05; 2000 | H | LE3 |
| learn.routing.alpha; learn.routing.min_n_eff; learn.routing.cooldown_days | 0.05; 150; 7 | H | LE7 |
| learn.shadow.max_variants; learn.shadow.max_studies | 4; 6 | H | LE9 |
| learn.shadow.pause_loop_lag_ms | 50 | H | LE9 |
| learn.shadow.own_impact_s; learn.shadow.pump_sigma | 300; 6 | H | LE9 |
| learn.gate.fdr_alpha; learn.gate.epoch_days | 0.10; 90 | H | LE10 |
| learn.gate.lambda_cap; learn.gate.clip_R | 0.75; 3 | H | LE10 |
| learn.gate.s1.min_obs, .min_symbols, .min_regimes, .min_per_regime, .min_days | 100, 5, 2, 20, 3 | H | LE10 |
| learn.gate.s2.min_trades, .min_days, .noninferiority_R, .slip_ratio_max | 50, 2, 0.05, 1.5 | H | LE10 |
| learn.gate.step_rel_max, .grid_steps, .freq_increase_max | 0.20, 1, 0.5 | H | LE10 |
| learn.gate.scope_cooldown_days, .scope_cooldown_trades, .after_rollback_days | 7, 100, 14 | H | LE10 |
| learn.gate.concentration_symbol, .concentration_day, .trim | 0.20, 0.25, 0.05 | H | LE10 |
| learn.rb.cost_ratio; learn.rb.freq_throttle; learn.rb.freq_rollback | 1.5; 2; 3 | H | LE10 |
| learn.autopsy.ai_max_per_day; learn.autopsy.win_sample | 20 per provider; 0.20 | H | LE11 |
| lab.retune.interval_days, .min_new_trades, .window_days, .cpcv_groups, .cpcv_test_groups, .cscv_blocks, .max_candidates | 7, 100, 365, 10, 2, 12, 81 | H | LE12 |
| lab.slip.stress_multiple | 2.0 | H | LE12 (also read by LE10) |
| promo.* (LR 8.3 numbers of 5.9; promo.max_concurrent_challengers 3) | — | **H**, AI NEVER, HUMAN rows (C2) | LE0 class; values LE13 |
| promo.require_user_approval | false | H | LE13 |

Consistency rules, landed with their keys:
- `arl0_off > arl0_throttle`;
- `learn.gate.s1.min_obs >= inv.learn.min_events_floor`;
- `0 < learn.gate.fdr_alpha <= 0.2`;
- `learn.shrink.n0_min <= n0_default <= n0_max`;
- `learn.symbol.throttle_days <= learn.symbol.max_days <= 14`.

---------------------------------------------------------------------------------------------------

## 8. STANDING LAWS FOR EVERY LE TASK

**Gate:**
- `C:/Python314/python.exe -I scripts/linux_gate.py gate --label LE<n>` must be GREEN (ledger-exact while scripts/linux_ledger.json exists).
- Add `arm64` for LE1, LE2, LE4 and LE5 (determinism and store), and `container` for LE14.
- A laptop .venv run never counts.
- If linux_gate.py is missing or exits 3: STOP, complete=false.

**Git, scratch, downloads:**
- No git writes; the lead commits only when asked.
- Scratch goes under `.cache/learning-impl/<task>/`.
- No downloads and no new dependency. numpy stays in the lab group only.

**Authority:**
- Nothing in src/trader/learn/** or src/trader_lab/** names risk.limits, bench or promo., except PromotionDesk reading promo.* through the injected settings.
- The learner never imports trader.risk, execution, adapters, recon, marketdata or the vault.
- No AI provider call in tests; fake runners only.

**Determinism:**
- The learning kernel uses Decimal with an explicit local context (prec 34, ROUND_HALF_EVEN, traps on) and Decimal ln, exp and sqrt. The Python docs state that ln and exp are correctly rounded, so results are bit-identical on x86_64 and aarch64.
- No float, math, random, uuid or time in L0 learn modules. Time comes only from the injected exchange clock.
- No time.sleep.
- Ids are a prefix plus Crockford base32 of SHA-256 of canonical JSON (P4/BR canonical encoder).
- Brain scoring keeps B3's quantised floats.

**Tests:**
- Exactly THREE learning property files:
  - tests/unit/learn/test_learn_properties_stats.py (LE1);
  - test_learn_properties_authority.py (LE2, extended by LE5);
  - test_learn_properties_adapt.py (LE6, extended by LE10).
- Each runs in 3 s or less at dev.
- No @settings(max_examples).
- Oracles use fractions.Fraction or Decimal, never the product helpers.
- The synthetic worlds generator lives in tests/unit/learn/support/worlds.py. It uses only `random.Random(seed).random()`, which is the only method the Python docs guarantee across versions, and discrete outcome tables.
- Fixtures are trimmed copies with a README line naming their source. Tests never read .cache.

**Fail closed:**
- An unknown direction counts as LOOSEN.
- An unknown rv_ makes its cells OFF.
- An unreadable freeze state counts as FULL.
- A missing promo.* key gives SYS.POLICY_INCOMPLETE, and nothing is promoted.

**Scope:**
- Code in trader.learn needs the exact early grant LE4 adds (SCOPE-EMPTY).
- Names must pass SCOPE-TRADE: the learner never names a trade verb.

**Mutations:**
- Host-side driver `.cache/learning-impl/mutate.py`: back up, replace the exact text, run `linux_gate.py pytest --leg B -- <ids>`, restore, check the hash.
- A survivor means the tests get fixed.

**Handoff:** honest counts, complete=false with not_done when anything is left. Hot files (vocab, registry, settings, keys, scope.py, pyproject contracts, the Store migrations) are matched by content and serialised with P4, P5 and the brain tasks.

---------------------------------------------------------------------------------------------------

## 9. TASK ORDER

| Task | Content | When | Depends on |
|---|---|---|---|
| LE0 | authority and configuration groundwork | after P4 R1 and brain B0 (same files) | P4 R1, B0 |
| LE1 | L0 online statistics kernel | any slot after LE0 (new files) | LE0 |
| LE2 | L0 learning records and the adaptation manifest | any slot after LE0 (new files) | LE0, P4 R2 TradeIntent |
| LE3 | brain weights and calibration under governance (freeze, change log) | with brain B8, before B12 rollout | B3, B4, B7, B8, LE1, LE2 |
| LE4 | **measurement core v0**: training examples, counterfactuals, C1 autopsy, attribution, realism audit | right after Phase 5 (E19) and brain B17, the first paper trade | P5, B17, LE1, LE2 |
| LE5 | adaptation core: AdaptBook, AdaptActivator, freeze, undo, restore, m_learn in P4 | after LE4 | LE4, P4, P5 E17 |
| LE6 | **decay watch**: rule states, regime preference, exec and symbol throttles, recovery (PAPER) | after LE5 | LE5 |
| LE14a | early Learning card in the portal (status, freeze, change log, undo) | after LE6, if the early portal (Linux L12) exists | LE5, L12 |
| LH0 | early hardening of the TIGHTEN lane | after LE6 | LE6 |
| LE7 | brain routing order and debate count | after LE5 and brain B13 | LE5, B13 |
| LE8 | Phase 10-11 hooks: ParamSpec, trigger engine reads AdaptView, plan lifecycle, regime v1, pump cell | inside Phases 10-11 | Phase 10-11 tasks |
| LE9 | shadow engine and thinning | Phase 13 | P5 VenueCore, LE8, router benchmark |
| LE10 | **paired adaptation lane**: proposals, gate, stages, probation, rollback | Phase 14 | Phase 12 backtester, LE9 |
| LE11 | AI autopsy, knowledge memory, lessons, pattern discovery, reports, brain pack sections | Phase 14 | LE4, LE10 |
| LE12 | Lab bridge: weekly bounded re-tune, trial ledger, DSR, PBO, CPCV, benchmarks | Phase 15 | Phase 12, LE10 |
| LE13 | Champion/Challenger for MAJOR versions | Phase 16 | LE12 |
| LE14b | full Learning Center | Phase 17 | LE13 |
| LH1-LH6 | hardening round | after LE13 | all |
| V-L | verifier (read-only) | after LH0 and after LH6 | — |

Measurement starts with the first paper trade (LE4). Safe automatic down-switching and re-weighting come next (LE3, LE5, LE6, LE7). Parameter re-tuning, the Strategy Lab and champion/challenger follow in the M§84 order (LE10, LE12, LE13).

---------------------------------------------------------------------------------------------------

## 10. TASKS

### LE0: Authority and configuration groundwork (size M)

**Goal:** give the deterministic learner a legal, narrow write path. Make every learning rule HUMAN-owned. Remove the void wording that contradicts row 139.

**Files:**
- src/trader/config/vocab.py: `KeyClass.S = "S"`.
- registry.py:
  - `_check_definition`: a class S key needs its genesis value, and is never AI-reachable;
  - `NamespaceRule("adapt.", KeyClass.S, AiReach.NEVER, "LEARNING_RESEARCH", note="pointer to an immutable AdaptationSet; never a limit")`;
  - promo.* becomes H/NEVER with no tools.
- settings.py `_check_row`: the class S branch, plus `HUMAN_ONLY_PREFIXES`.
- keys.py: the LE0 keys of section 7.
- New src/trader_domain/learn_vocab.py, with the closed enums:
  - `LearnLayer` (9);
  - `Direction` (TIGHTEN, LOOSEN, NEUTRAL, MIXED);
  - `FreezeMode`;
  - `ChangeKind` (PROPOSE, STAGE_ENTER, STAGE_PASS, STAGE_FAIL, EFFECT, THROTTLE, OFF, RECOVER, ROLLBACK, DEMOTE, RETIRE, UNDO, RESTORE, FREEZE, UNFREEZE, SAFE_HOLD, SAFE_CLEAR, PIN, UNPIN, EXPIRE);
  - `ReasonCode`, a closed list with fixed Arabic and English wording, e.g. DECAY_THROTTLE, DECAY_OFF, FAST_BREAK_OFF, RECOVERY_PROBATION, PROBATION_PASSED, PARAM_STEP_PROMOTED, ROLLBACK_PAIRED, ROLLBACK_CUSUM, ROLLBACK_INCIDENT, ROLLBACK_TRIP, ROLLBACK_RUNAWAY, REGIME_DOWN, REGIME_UP, EXEC_THROTTLE, SYMBOL_THROTTLE, COST_MODEL_RAISE, COST_MODEL_LOWER, WEIGHT_SNAPSHOT, WEIGHT_SKILL_ALARM, CALIBRATION_MAP, ROUTING_REORDER, DEBATE_LOWERED, STRATEGY_PROMOTED, STRATEGY_DEMOTED, STRATEGY_RETIRED, USER_FREEZE, USER_UNFREEZE, USER_UNDO, USER_RESTORE, USER_PIN, SAFE_HOLD.
- config/settings/defaults.export.toml regenerated.
- Docs, one line or block each:
  - docs/GLOSSARY.md 2.14: class S paragraph, adapt.* row, promo.* row, "learn.* HUMAN rows only".
  - docs/ARCHITECTURE.md:
    - AR-P-14 exit keys become `live_parameter_write_paths_outside_adapt_activator = 0`, `adapt_rows_to_class_h_or_c = 0` and `adapt_upward_without_gate = 0`;
    - AR-P-16 becomes "HUMAN-owned promo.* applied by PromotionDesk";
    - AR-S-22 gains the LE tables.
  - docs/LEARNING_RESEARCH.md: one "Amendment 2026-10-15" block per C20.
- Tests: tests/unit/config/ (class S rules, prefixes, promo class, adapt pattern, the freeze enum); tests/unit/learn/test_vocab.py (enum pins and wording table complete).

**Public names:** KeyClass.S, HUMAN_ONLY_PREFIXES, ADAPT_ACTIVE_SET_KEY, the learn_vocab enums.

**Behaviour:**
- Class S rows:
  - an AI actor gives CLASS_VIOLATION;
  - an empty rationale gives EVIDENCE_REQUIRED;
  - a SYSTEM actor without an evidence_ref starting `prp_`, `evs_` or `chg_` gives EVIDENCE_REQUIRED;
  - HUMAN is accepted with a rationale.
- A SYSTEM or AI row under any HUMAN_ONLY prefix gives CLASS_VIOLATION.
- adapt.* has exactly one key. Any other adapt.* key is rejected as unknown.
- `check_ai_write` is unchanged (it already refuses non-A keys).

**Tests:**
- Every refusal and acceptance case above.
- promo.* is class H with no write tool and no read tool.
- An AI row to learn.freeze.mode is refused.
- The vocab pins are golden.

**Mutations:** SYSTEM row to risk.limits accepted (LM01); AI or SYSTEM toggles the freeze (LM22); class S accepts AI; promo back to class A; a second adapt.* key accepted.

**Acceptance:** GATE GREEN.

**Must NOT:**
- register learning keys owned by later tasks;
- give any AI tool read or write of adapt.*, learn.*, lab.* or promo.*;
- touch universe.active_set or risk.limits semantics beyond the prefix constant.

### LE1: L0 online statistics kernel (size L; new files)

**Goal:** one deterministic, tested kernel for every learning statistic.

**Files:**
- new src/trader_domain/learn_stats.py and learn_seq.py;
- tests/unit/learn/test_stats.py, test_seq.py, test_learn_properties_stats.py (property file 1 of 3);
- tests/unit/learn/support/worlds.py, with its self-tests.

**Public names:**
- `LEARN_CTX`; `winsor`; `DecayedMoments` (Kish weights, three windows); `design_effect`; `hac_factor`; `n_eff`;
- `dersimonian_laird_n0`; `shrink`; `bounds`; `wilson`;
- `CusumState` (one-sided, standardised, increment clipped at h x inv.learn.cusum_clip_ratio, FIR start); `siegmund_arl`; `h_for_arl0` (Decimal bisection);
- `EbEProcess` (one-sided e-process of 5.5 plus the two-sided PrPl-EB CS for display, running intersection); `MixtureEta` (normal-mixture boundary for n-needed and ETA);
- `ELondBudget`; `n_required_fixed(mu, sd, alpha, power)` (STAT-09).

**Behaviour:** pure; Decimal inputs and outputs; quantised to 1E-12 before comparison or hash; no clock.

**Tests:**
- Goldens:
  - Siegmund values against the table of 5.3 (h 15.6, 23.5 and 10.5);
  - the e-LOND table (20, 60, 120, 200);
  - a DerSimonian-Laird worked example;
  - HAC and Kish goldens;
  - a PrPl-EB golden computed independently with Fraction from the paper's equations (Theorem 2, eq. 13-15).
- Monte Carlo on the worlds:
  - Siegmund within +/-20% at 400 reps (gate) and +/-7% at 4,000 reps (thorough);
  - the EB e-process null false-cross rate <= 0.08 at alpha 0.05 over 400 seeded null streams checked after every observation (gate), <= 0.06 over 4,000 (thorough);
  - a naive "LCB90 > 0 after every observation" helper in the test must exceed 0.20 (negative control; COMPUTED 0.39 within 500 trades);
  - on clustered worlds, n_eff = n/DEFF within 10%.
- Properties:
  - one observation never crosses any h (clip);
  - DecayedMoments is order-invariant for equal timestamps after the canonical sort;
  - the e-process is non-negative.
- Determinism: two subprocesses, PYTHONHASHSEED 0 and 4242. The arm64 leg reproduces the golden hashes.

**Mutations:** LM05 (fixed-n LCB swapped in); LM17 (sigma from the last 20); LM20 (winsor removed); k sign flipped; h not from Siegmund; e-LOND's D not counted; Kish weights ignored; the clip removed.

**Acceptance:** GATE GREEN; arm64 GREEN; the property file runs in 3 s or less.

**Must NOT:** import trader.*; use float, math, random (outside tests), uuid, time or numpy.

### LE2: L0 learning records and the adaptation manifest (size L; new files)

**Goal:** the record shapes, the exact cost decomposition, the deterministic C1 autopsy, and the closed manifest that makes "never a hard limit" structural.

**Files:**
- new src/trader_domain/learn_records.py, learn_adapt.py, learn_view.py;
- tests/unit/learn/test_records.py, test_adapt.py, test_learn_properties_authority.py (property file 2 of 3).

**Public names:**

1. `TrainingExample` v1 (tex_). Frozen, strict, extra=forbid. Field groups:
   - **identity:** trade_id, book, venue, family, symbol, side, origin RULE|BRAIN_PLAN|FAST_PATH|MANUAL, lineage_id, strategy_version_id, rule_version, plan_id or plan_family_id, decision_id, trade_intent_id, limit_set_hash, adapt_set_id, brain_weight_snapshot_hash, fill_model_version, cost_model_version, cluster_id.
   - **timing** (exchange ns): trigger_event_T, decision_ns, order_send_ns, first_fill_T, exit_trigger_T, last_fill_T, holding_s, entry_to_stop_window_ms.
   - **context frozen at decision:**
     - regime_v0 at entry and at exit (UNKNOWN allowed, never missing); BOCPD flag when present;
     - session, sigma_1h, ATR14, spread_bps, depth within 0.5%, distance-weighted imbalance, BTC shock state, funding, OI change, event window;
     - dq verdict, liquidity tercile, pack hash.
   - **brain block per role:**
     - provider, model, cli_version, stance;
     - probabilities, p_tp_first_pct, objection_level, stated_ev_r, confidence_pct (recorded, never a probability);
     - weight in force, latency, dissent flags, self-critique answers (M§17).
   - **plan block:** trigger spec hash; planned entry, stop and TPs; invalidation; valid_until; planned R; requested and approved risk fraction; the full P4 multiplier chain including m_learn and the Kelly state.
   - **execution block:**
     - M_dec, M_arr, fill VWAP, M_exd, exit VWAP;
     - fees by maker or taker and asset; funding events;
     - partials, rejects, latency segments, protection incidents.
   - **path block:** MFE_R and MAE_R with times; barrier label; post-exit excursion at 1 h, 4 h and 24 h; PATH_COMPLETE.
   - **outcome block:**
     - pnl (decimal string), R_gross, R_net, the shortfall components (5.1);
     - exit_reason (M§23); loss_class GOOD|BAD; cause codes;
     - quality_flags; excluded_from_learning (MANUAL, quality).
   - No balance field and no bench field.

2. The C1 autopsy:
   - `shortfall(...)`;
   - `c1_causes(...)`: SLIPPAGE, LATE_ENTRY, STOP_TOO_TIGHT, STOP_TOO_WIDE, EARLY_EXIT, EXECUTION_FAILURE, DATA_QUALITY, WRONG_REGIME, BAD_POSITION_SIZE, RISK_ERROR, OVERTRADING, NEWS, with the tests of the quant section 3.3 and the LR learn.autopsy thresholds;
   - `loss_class(...)`: GOOD_LOSS when process score >= 0.6, realised R within plan + 0.25R, no C1 incident, and the cause is in the good-loss set (LR-11).

3. The manifest and its controls:
   - `CellKey` (lineage_id, family, regime_bucket);
   - `ParamSpec` (name, Decimal lo, hi, grid step, default, direction when raised, frequency_proxy flag);
   - `RuleVersion` (rv_, lineage_id, parent, MAJOR|MINOR, params, spec hash, M§36 fields);
   - `AdaptationSet` (ads_), golden field list:
     - parent_ads_id;
     - champions {lineage: rv_}; challengers {lineage: [rv_, at most K]};
     - cells {CellKey: {state, m_state, m_regime}};
     - m_exec {(family, tercile): m}; symbol_throttles {symbol: {m, until}};
     - brain_weights_ref (ws_); brain_calibration_ref (cs_); routing_ref; cost_model_version;
     - created_utc_ns; change_ids.
   - `ChangeRecord` (chg_): kind, layer, scope, direction (computed), per-key old and new, before and after hash, reason_code, evidence (evs_ snapshot id, n, n_eff, statistic, threshold, e-value, alpha_j and j, CS bounds, concentration report, excluded counts by reason, window), stage, proposer (CODE, an AI with provider, model, cli and episode, or HUMAN), approver, effect time, cooldown_until, probation_until, armed triggers, freeze state, policy hash.
   - `Proposal` (prp_); `DIRECTION_REGISTER`; `classify_change`; `apply_change`; `m_learn_of(set, cell, symbol, family, tercile)`.
4. `AdaptView` (Protocol): `multiplier(...)`, `version(lineage, book)`, `state(cell)`.

**Behaviour:** `apply_change` refuses:
- a layer outside LearnLayer;
- a value outside its ParamSpec, or a step larger than the caps;
- any m outside its discrete set, or above 1;
- a class mismatch between the declared direction and `classify_change`;
- a LOOSEN without a gate verdict ref (except HUMAN undo or restore);
- any per-symbol LOOSEN.

**Tests:**
- The shortfall identity is exact for single, partial and multi-TP legs, long and short, USD-M and COIN-M.
- C1 cause goldens per code; the GOOD/BAD truth table.
- Golden manifest field list and hash.
- Every refusal of apply_change.
- Properties:
  - no reachable set has m_learn > 1;
  - a missing register entry is LOOSEN;
  - the TrainingExample field-name pin forbids balance and bench names.

**Mutations:** LM02 (m > 1); LM03 (clamp removed); a bench field accepted; a per-symbol LOOSEN accepted; a missing register entry treated as NEUTRAL.

**Acceptance:** GATE GREEN; arm64 GREEN.

**Must NOT:** add free text that any decision reads; import trader.*.

### LE3: Brain weights and calibration under governance (size M; amends BR B3, B4, B7 and B8)

**Goal:** weights already move about 2 days after the early brain starts. They must obey the freeze, write a change log and be undoable from day one (requirement E1).

**Files:**
- src/trader_domain/brain_weights.py: the cell children, and the skill-CUSUM down rule using LE1's CusumState;
- brain_records.py: record kinds WEIGHT_CHANGE, CALIBRATION_CHANGE, LEARN_FREEZE and ADAPT_ACTIVATE;
- src/trader/agent/brain/ (scores and the WeightBook wiring);
- the B7 admin verb table: learn.status, learn.freeze and learn.unfreeze, with the B7 peer rules, HUMAN only;
- keys: learn.brain.*;
- tests in tests/unit/brain/ and tests/integration/brain/.

**Behaviour:**
- Cells as in 5.8.
- The daily snapshot (00:30 UTC) is a PROPOSAL, applied per the freeze table (5.10):
  - OFF: applied;
  - HOLD: only exclusion and skill halving are applied;
  - FULL: nothing.
- A WEIGHT_CHANGE record is written BEFORE the new snapshot takes effect, whenever any weight moves by more than 0.01. The portal is told above 0.05 (B8).
- The freeze value comes from the B7 settings snapshot. The learn.freeze verb journals LEARN_FREEZE before effect. P5's ingest converts the records to HUMAN config rows.
- Undo of a weight change restores the previous snapshot hash.
- Scores keep accumulating under every freeze mode.

**Tests:**
- Freeze blocks apply: the state hash is unchanged while score counts equal those of an unfrozen replay.
- A crash between the record and the apply leaves no effect without a record.
- The pooling golden for the children.
- Skill-CUSUM goldens; the weight never rises on an alarm.
- The peer matrix: AI uid refused; a brain.* verb cannot reach learn.*.

**Mutations:** LM10 (freeze ignored for weights); M57 (PnL feeds weights); a child weight used below the floor; the alarm raises a weight; a brain.* verb toggles the freeze.

**Acceptance:** GATE GREEN, with the B8 integration replay.

**Must NOT:** change B3's floors, n0, cap or half-life except the named additions; add trade PnL to any brain score.

### LE4: Measurement core v0 (size L; right after Phase 5 and B17)

**Goal:** from the very first paper trade, every trade, NO_TRADE and rejection is measured completely and attributed. No adjustment happens yet.

**Files:**
- new src/trader/learn/record/: recorder.py (TrainingRecorder), cf.py (CfLedger), autopsy_c1.py (AutopsyRunner, code part), attribution.py (CellStats), realism.py (RealismAudit), views.py;
- src/trader/store/migrations/000N_learn.sql (next free number) with training_example, autopsy, cf_case, cf_mark, learn_obs, learn_change and learn_realism, plus repos/learn_*.py;
- composition-root wiring in trader.sys.service, subscribing to P5 outbox kinds. If P5 emits no trade-closed kind, add TRADE_COMPLETED to the outbox, append-only;
- the exact SCOPE-EMPTY grant for trader.learn (the early slice of Phase 14 moved ahead by row 139). No other scope row;
- pyproject import-linter contract AR-P-14-LEARN (section 4.2; indirect imports checked);
- keys of section 7;
- tests/unit/learn/record/* and tests/integration/learn/test_paper_replay.py.

**Behaviour:**
- **TrainingRecorder:**
  - one TrainingExample per closed trade per book;
  - LIVE only from reconciled state (no order UNKNOWN); PAPER from paper.db;
  - MANUAL is recorded but excluded;
  - the path block is filled after 24 h from 1m klines and markPrice.
- **CfLedger** takes in:
  - every NO_TRADE and every NO_DECISION (with its reason; never scored as an AI NO_TRADE);
  - every P4 REJECTED or CLIPPED intent;
  - every vetoed signal;
  - expired plans and skipped pumps once they exist.
- **CF construction** is fixed at record time:
  - entry at the decision mid;
  - stop and TP from the plan, otherwise from the median forecaster plan (B9), otherwise a symmetric bracket of 1 x ATR14 labelled SYNTHETIC.
- **CF marks:**
  - after 24 h, with the B3 barrier labeller, worse-of rules and costs at 2x stress;
  - labelled HYPOTHETICAL, never in any gate snapshot, never in PnL.
- **Episode observations** are written to learn_obs (5.2), with quality flags. Rows in data-quality windows are excluded.
- **CellStats:** per lineage x family x regime_v0 x liquidity tercile, using LE1. Shows INSUFFICIENT_DATA rules, cost drag and stop-out regret.
- **RealismAudit:** per paper fill, modelled slippage against a book walk of recorded depth at decision time plus latency. Bias is reported per (family, tercile).
- **Read views** for the portal and reports. They show R and counts only, never a paper balance.
- **Lineages until Phases 10-11** are brain plan families: `brain_plan:<hash of (trigger template or IMMEDIATE, side, timeframe bucket, contract family, prompt bundle version)>`.

**Tests:**
- End-to-end replay from forecast to paper fill to a TrainingExample with no mandatory null.
- The shortfall identity on replayed trades.
- MANUAL excluded.
- Data-quality invariance: a replay with DQ windows equals the replay with those rows removed.
- CF construction is unchanged when future bars change.
- CF rows never appear in a gate snapshot view.
- Cross-book aggregation refused.
- Restart idempotency (deterministic ids).
- INSUFFICIENT_DATA thresholds.
- Realism-audit goldens.
- The import contract and the scope grant.

**Mutations:** LM09 (outcome used before close plus embargo); CF counted in a gate view; books pooled; a manual trade counted; a DQ row counted.

**Acceptance:** GATE GREEN; arm64 GREEN.

**Must NOT:** change any trading behaviour; write config; call an AI; display paper as a balance; read bench.*.

### LE5: Adaptation core (size L; after LE4; carries the P4 and P5 amendments)

**Goal:** the one safe write path, freeze, undo, restore and pin, and the downward-only factor in the Risk Engine.

**Files:**
- new src/trader/learn/adapt/: book.py (AdaptBook), activate.py (AdaptActivator, the ONLY constructor of class S SYSTEM rows), freeze.py (FreezeState, SafeHold), admin.py (AdaptAdmin);
- migration 000M_adapt.sql: adapt_set, rule_version, adapt_event;
- P4 amendment in src/trader_domain/risk_sizing.py and the decide chain:
  - `learn_multiplier = min(intent-time m_learn, active m_learn)` in [0,1], MANUAL origin 1;
  - code RISK.RULE_OFF when it is 0;
  - the verdict carries adapt_set_id;
  - Kelly bucket key = lineage for MINOR, own bucket for MAJOR (C16);
- TradeIntent gains adapt_set_id, recorded and NOT an input of trade_intent_id;
- P5 amendment: the nullable column trade_intent.adapt_set_id plus its paper.db twin (additive migration);
- AdminApi verbs (section 13);
- ingest of the brain ADAPT_ACTIVATE and LEARN_FREEZE kinds;
- new tests/architecture/test_adapt_static.py;
- tests/unit/learn/adapt/*.

**Behaviour:**
- **Activation sequence:**
  1. Input: a verdict PASS or an alarm.
  2. Refuse when:
     - the freeze table forbids it;
     - a cooldown or a cap is hit;
     - a LOOSEN falls inside a loss event (risk_state read-only).
  3. `S' = apply_change(S, P)`.
  4. One BEGIN IMMEDIATE transaction with synchronous=FULL:
     - the audit_log row;
     - adapt_set S' if new;
     - the config row (adapt.active_set, class S, version n+1, actor SYSTEM, rationale, evidence_refs);
     - adapt_event and learn_change;
     - outbox ADAPT_ACTIVATED.
  5. After commit, AdaptBook swaps the reference. Readers see S' at their next evaluation. Open positions keep their version, and only downward changes reach them.
- **Genesis:** every lineage at code defaults, in PROBATION (m_state 0.5) until its first 50 book trades pass (the architect's genesis rule: a new rule never starts at full size).
- **Restart:**
  - the loader gives adapt.active_set; AdaptBook verifies the manifest hash;
  - a missing or corrupt manifest falls back to the baseline, then to genesis;
  - an unknown rv_ makes its cells OFF.
- **Freeze, SAFE-HOLD, undo, pin and restore** per 5.10.
- **Up-moves** wait for the loss-event hold and the rate limits of 5.5.

**Tests:**
- Audit first, and the crash window between record and effect.
- The freeze table for each mode; SAFE-HOLD causes; an unreadable state counts as FULL.
- Undo and restore restore the exact hash.
- Restart fallbacks.
- Metamorphic: for any reachable S and intent I, quantity, notional, planned risk and worst-case loss are each <= the value under a neutral S. P4's P1 still holds.
- A pointer flip during a retry creates no second intent.
- Static: only activate.py constructs class S SYSTEM rows; no "risk.limits", "bench" or "promo." strings in src/trader/learn/** or src/trader_lab/**; the golden AdaptationSet field list.
- The verb peer matrix.

**Mutations:** LM13 (rollback restores a different hash); LM14 (effect before record); adapt_set_id hashed into ti_; freeze not persisted; unreadable freeze treated as OFF; a loosening undo without typed confirmation; the AI uid reaches learn.*; m_learn applied as max instead of min.

**Acceptance:** GATE GREEN; arm64 GREEN.

**Must NOT:**
- raise any approved size;
- read or write risk.limits.*;
- add anything to the order path beyond the cached reference;
- change the M§77 screen.

### LE6: Decay watch, rule states, regime preference, exec and symbol throttles (size L; after LE5; PAPER)

**Goal:** losing rules are turned down or off automatically and quickly. They return only on fresh evidence.

**Files:**
- new src/trader_domain/learn_decay.py, pure:
  - `step_rule_state`;
  - `regime_level`;
  - `exec_step`;
  - `symbol_throttle_step`;
  - `recovery_step`;
- src/trader/learn/adapt/: decay.py (DecayWatch), recovery.py (RecoveryWatch), regime.py, exec_watch.py;
- shadow v0 for brain plan families: untraded and vetoed plans get hypothetical R from the B3 barrier labels, with costs at 2x stress, written as learn_obs source SHADOW;
- test_learn_properties_adapt.py (property file 3 of 3);
- tests/integration/learn/test_decay_replay.py.

**Behaviour:**
- 5.3 and 5.4 exactly.
- TIGHTEN applies under OFF and HOLD. FULL blocks it.
- Recovery and up-levels are LOOSEN: no loss event, and mode OFF.
- Cost-model raise: a new cost_model_version at once; results are never pooled across versions.
- RETIRED lineages never return without a new version.

**Tests (gate scale, on worlds):**
- DD1: Siegmund against Monte Carlo.
- C2, on the null world:
  - up-steps <= 0.10 and flip-flops <= 0.20 per 1,000 observations per lineage;
  - a NAIVE 30-observation learner must fail (COMPUTED by the test strategist: 12.5 and 16.6).
- C3: on negative-edge worlds, P(any up-step within 3,000 observations) <= 0.05.
- C4, regime switch +0.15 to -0.15 to +0.15:
  - down median <= 120 and p90 <= 250;
  - back to 0.5 median <= 400 and p90 <= 800 (calibrated to the final design in this task).
- Properties:
  - one observation never changes a state;
  - appending a loss never raises any m;
  - TIGHTEN is not delayed under HOLD.
- The regime cell transition table; strikes leading to RETIRED; symbol throttle expiry only.

**Mutations:** LM06 (up statistic not restarted); LM12 (a loss streak raises an m); LM17; LM20; the reference reset on every observation; an up-move during a loss event; TIGHTEN delayed under HOLD; a per-symbol release before expiry.

**Acceptance:** GATE GREEN; the integration replay shows the expected THROTTLE and OFF counts.

**Must NOT:** use single-symbol PnL to raise anything; touch P4's own brakes; act on LIVE before GO LIVE (it cannot, because LIVE is locked).

### LH0: Early hardening of the TIGHTEN lane (size S; after LE6)

**Goal:** the TIGHTEN lane runs for months on paper before Phase 14, so it is hardened first.

**Content:**
- LH1 items 1, 3, 5 and 6 at thorough scale, restricted to TIGHTEN and freeze.
- LH4 failure isolation: kill the learn task; make the audit unwritable; make the clock unusable.
- The mutations of LE3 to LE6.

**Acceptance:** all killed; GATE GREEN.

### LE7: Brain routing order and debate count (size S; after LE5 and B13)

**Goal:** the bot reorders brain fallback chains, and lowers the debate count, from measured skill only.

**Files:** src/trader/learn/adapt/routing.py; the B4 chain read through a port; tests.

**Behaviour:**
- L3 gate (5.5). Only eligible and enabled brains are ranked.
- The local model is used only as FORECASTER or SCREENER. Copilot Free is never FINAL.
- Two accounts of one provider count as one voter.
- debate.max_per_day may only be lowered, by the B9 rule, through AdaptActivator.

**Tests:** goldens; frozen means no reorder; an ineligible brain is never promoted to a slot.

**Mutations:** an ineligible brain ranked; DM used as the decider; the debate count raised.

**Acceptance:** GATE GREEN.

**Must NOT:** enable a provider or change its terms status.

### LE8: Phase 10-11 hooks (size M; lands inside the Phase 10-11 plan)

**Goal:** code rule plans join learning with declared, bounded parameters.

**Behaviour:**
- **ParamSpec:** every code rule spec and every brain conditional-plan kind declares one for each tunable parameter. Bounds and grid are human-approved code. Each parameter gets a direction-register entry.
- **The trigger engine** reads AdaptView at each evaluation:
  - an OFF cell gives 0 intents for that lineage;
  - it stamps strategy_version_id = rv_ and adapt_set_id.
- **Plan lifecycle records** (CREATED, TRIGGERED, EXPIRED, INVALIDATED). Untriggered and expired plans get CF marks (MEAS-09).
- **Regime v1:** the M§14 classifier mapped to at most 8 groups, with hysteresis:
  - enter at posterior >= 0.70 for 3 closed bars;
  - exit at <= 0.40;
  - minimum dwell 4 h.
  - A scope flipping more than 3 times in 7 days locks to its conservative state for 7 days (REGIME_UNSTABLE).
- **PUMP cell and pump records:** catch-rate records (row 141) are ingested as observations of the pump-hunter lineage.
- **Code lineages** start at genesis PROBATION and join DecayWatch.

**Tests:**
- An OFF cell gives 0 intents.
- The stamps are present.
- Lifecycle goldens; no dispatch after valid_until.
- Hysteresis goldens; the flip budget.

**Must NOT:** let a rule spec declare an unbounded parameter.

### LE9: Shadow engine and thinning (size L; Phase 13)

**Precondition:** a router benchmark on the CCR2116, recorded and reviewed. It measures:
- bar-steps per second per core;
- VenueCore fill-simulation cost;
- whether nice 19 and SCHED_IDLE are honoured inside the RouterOS container;
- memory.

**Files:** new src/trader/learn/shadow/: engine.py (ShadowEngine), thin.py, ledger.py (ShadowLedger); tables shadow_run and shadow_obs (HYPOTHETICAL); tests.

**Behaviour:**
- Instances:
  - SH-1: the champion twin (book trades re-marked with the paper fill model, for pairing);
  - SH-2: challengers on the champion's opportunity stream;
  - SH-3: THROTTLED and OFF lineages;
  - SH-4: plan twins (stop x {0.8, 1.2}, TP x {0.8, 1.25}, at most 4 per plan, inside ParamSpec);
  - SH-5: every PAPER-stage lineage on all eligible pairs, unconstrained by slots.
- Thinning: one observation per (lineage, cluster, hour). All raw triggers are kept for diagnostics.
- The fill model is the same on both sides. A calibration haircut comes from realised minus modelled slippage per bucket (Phase 13 calibration).
- No order, no reservation, zero non-GET requests.
- The governor pauses shadow work when core's loop-lag p99 exceeds 50 ms. Caps: K variants and max_studies.

**Tests:**
- Thinning determinism.
- A twin never reaches PaperVenue or Binance (transport spy).
- HYPOTHETICAL rows never reach a balance or a gate of LIVE.
- The governor pause.
- Pairing uses the same fill model on both sides.

**Must NOT:** run tape replay for more than champion and challengers (CPU); write paper.db.

### LE10: Paired adaptation lane (size L; Phase 14)

**Goal:** the bot changes its own rule parameters safely, as fast as the evidence allows.

**Files:**
- new src/trader_domain/learn_gate.py, pure:
  - `evaluate_study`;
  - `robustness`;
  - `rollback_triggers`;
  - `next_variants`, the deterministic +/-1 grid generator;
- src/trader/learn/adapt/: proposals.py (ProposalQueue), gate.py (ChangeGate), probation.py (ProbationMonitor), rollback.py (RollbackGuard);
- tables adapt_proposal and adapt_eval;
- the replay-screen call into the Phase 12 backtester through a hashed result file;
- tests.

**Behaviour:**
- **Proposal sources:**
  - a THROTTLE ("re-tune or retire");
  - the weekly schedule;
  - LE12 Lab results;
  - knowledge-card re-parameterisations;
  - AI RESEARCH_ANALYST proposals, with provenance (they face the same code evidence).
- The stages, e-LOND, robustness checks, caps, cooldowns and rollbacks of 5.5 to 5.7.
- MINOR rv_ versions are immutable, with a parent.
- Quarantine by vector hash.

**Tests (gate scale):**
- CC1: under every-observation monitoring, false promotion <= 0.08 (400 reps) at a 0R difference; the naive test must exceed 0.20.
- CC2: power at +0.20R within the declared n, to +/-0.05.
- MT1: 200 null cells give family-wise false up-steps <= 0.10.
- IND1: clustered null <= 0.07 at rho 0.6.
- RB acceptance (5.7).
- RB2 exact restore; RB3 crash mid-rollback (real kill via the P5 E19 infrastructure); RB4 no oscillation.
- Pre-registration is hashed before the window opens.
- No stage skip.
- Unpaired evidence is refused.

**Mutations:** LM05; LM07 (trades counted, not episodes); LM08 (alpha not split); LM18 (hypothetical or PAPER rows used for a LIVE up-move); LM19 (pairing-key mismatch accepted); LM23 (LIVE vector without a ValidationRecord); a LOOSEN without E >= 1/alpha_j; a per-symbol LOOSEN; the cooldown removed; the loss hold removed; the step cap removed.

**Acceptance:** GATE GREEN; thorough exit GREEN.

**Must NOT:** let an AI supply a statistic; skip S0's pre-registration; promote on hypothetical rows.

### LE11: Knowledge memory, AI autopsy, lessons, pattern discovery, reports (size L; Phase 14)

**Files:** new src/trader/learn/memory/: autopsy_ai.py, memory.py (MemoryBook), patterns.py (PatternScanner), reports.py (ReportBuilder); tables pattern, memory_record, lesson, hypothesis and report; brain pack additions (B2 amendment); tests.

**Behaviour:**
- **AI autopsy** (TRADE_REVIEWER):
  - outcome-blind pass 1 is stored before pass 2 sees the result;
  - run for every BAD_LOSS, every win >= 1R, and a 20% sample of other wins;
  - lowest quota priority; SKIPPED_BUDGET is recorded and never fabricated;
  - a code verdict overrides the AI.
- **MemoryRecord** (M§41 fields, n_eff per window, intervals).
- **Lesson ladder:** CANDIDATE, SUPPORTED, VALIDATED, APPLIED, REFUTED, EXPIRED. A claim unobserved for 180 days becomes EXPIRED.
- **Pattern discovery** V0-V5:
  - independent events;
  - a matched baseline with 1,000 draws;
  - Benjamini-Hochberg at 0.10;
  - pre-registered confirmation on later data;
  - at least 3 symbols and both halves;
  - a regime split.
  - Only VALIDATED or REGIME_SPECIFIC patterns become hypotheses.
- **Reports:** daily at 00:15 UTC (M§50) and weekly on Monday (M§51), each with learning sections: changes, rollbacks, freezes, promotions and degradations.
- **Pack sections** (B2 amendment). All are typed, capped and fenced:
  - playbook: champion versions for the candidate's cell, with n, LCB and UCB, state and m, or INSUFFICIENT_DATA;
  - track records by role;
  - VALIDATED lessons only (at most 300 characters each);
  - at most 5 knowledge cards, at most 80 words each, at most 8 KiB in total.
  - The two named free-text exceptions are fenced and stripped.
  - A lesson or card never overrides a spec or a limit.
- STRATEGY-LAB CANDIDATE cards become hypothesis rows (origin KNOWLEDGE).

**Tests:** ordering of the two passes; budget skip; ladder goldens; pattern pipeline goldens; injection corpus in lesson and card text changes no decision field; report goldens.

**Must NOT:** let a lesson or card set any gate statistic or prior.

### LE12: Lab bridge (size L; Phase 15; needs the Phase 12 backtester)

**Files:** trader_lab: retune.py (RetuneStudy), validation.py (DSR, PBO-CSCV, CPCV splitter, stationary bootstrap, numpy), ledger handoff; core: TrialLedger (hash-chained trial_ledger); tests.

**Behaviour:**
- **Schedule:** a weekly bounded re-tune per lineage (Sunday 01:00 UTC) when at least 100 new trades or 30 days have passed, or at once on a THROTTLE.
- **Candidates:** +/-1 grid step on at most 4 parameters, so at most 81 candidates.
- **CPCV** (Lopez de Prado 2018, ch. 12):
  - window 365 days, N = 10 groups, k = 2 (45 splits, 9 paths);
  - purge, and embargo max(max_hold, 1% of the window).
- **Objective and selection:**
  - J = the 10th percentile of path mean R_net;
  - plateau selection on the neighbour mean;
  - param_stability >= 0.6;
  - 2x cost stress;
  - paired status quo by stationary bootstrap, LCB > 0.
- **DSR >= 0.95.** The formula and the paper's worked example (SR0 0.1132, DSR 0.9004) were verified and reproduced by the quant. N_eff is the number of trial clusters at correlation 0.8.
- **PBO <= 0.20** by CSCV with S = 12 (924 combinations). The paper prints 12,780 for S = 16; the correct value is 12,870.
- Every evaluated candidate is a trial in the ledger, failures included.
- **Output:** ORDERED proposals (priority = plateau score) for LE10. They enter S0, then follow the forward ladder. A Lab result never activates anything by itself.
- **Also:**
  - Lab benchmarks (ratia-08);
  - the CONCENTRATED flag (BUC-05);
  - the staleness canary, shuffled labels and time reversal (ratia-07);
  - crash replays;
  - knowledge-card and TRIAGE candidates (T162 in Tier 1) enter as pre-registered MAJOR hypotheses.
- **Compute:** 3 lab workers by default at nice 19 with RLIMIT_AS 1 GiB; 15m and 1h bars for screening, 1m only for finalists.

**Tests:**
- The DSR golden.
- PBO: all-noise trials give about 0.5; one planted edge gives a low value.
- CPCV purge and embargo never overlap.
- The ledger chain verifies.
- A planted-edge replay on real klines (the peeking rule) is caught by the leakage canary.

**Must NOT:** import trader; write any database; run in the core process.

### LE13: Champion/Challenger for MAJOR versions (size L; Phase 16)

**Files:** src/trader/learn/promote/desk.py (PromotionDesk); veto metrics; e-BH; demotion and retirement; LIVE probation; notifications; tests.

**Behaviour:**
- 5.9 exactly.
- Automatic champion replacement in LIVE after GO LIVE, under the user's promo.* criteria, with a portal notice.
- When promo.require_user_approval is true, each promotion waits for his tap.
- Re-promotion uses only rows recorded after the demotion. LR-44 and LR-47 apply.

**Tests:**
- The M§37 golden: Sharpe up, return up, drawdown far up gives no promotion.
- CC3: a challenger +0.05R better in mean but with 3% gap losses of -6R is not promoted.
- A missing policy key gives SYS.POLICY_INCOMPLETE.
- The approval switch.
- A stage skip is impossible.

**Mutations:** LM24 (promotion despite the drawdown veto); a promotion on hypothetical rows; the loss hold removed.

**Must NOT:** let an AI author or approve the policy.

### LE14a / LE14b: Portal Learning Center (sizes M and L)

- **LE14a** (after LE6, on the early portal): the status strip, the freeze control, a read-only change log with undo, and the brains' weight tiles with the frozen badge.
- **LE14b** (Phase 17): everything in section 13.
- Arabic first, right-to-left, in the light console style of the Linux plan AMENDMENT 2.

---------------------------------------------------------------------------------------------------

## 11. HARDENING ROUND (after LE13)

**LH1: Learning simulator acceptance (LRN-SIM; thorough scale; the proof of the user's point)**
- The world:
  - variants with true net edges of -0.2, 0, +0.1 and +0.2R, sd 1.5R;
  - rates of 5, 20, 50 and 100 a day;
  - correlated clusters (m = 6, rho = 0.6).
- Pass when all hold:
  1. Median time to adopt the +0.2R variant, in DAYS, scales as 1/rate within 25%. In OBSERVATIONS it is constant within +/-20%.
  2. False adoption of the 0R and -0.2R variants is <= 0.05 at every rate.
  3. A flip to -0.3R is reverted within 2 x ARL1.
  4. Clustered trades speed adoption only by their n_eff.
  5. HOLD and FULL give zero LOOSEN adoptions with identical measurement counts.
  6. No loss sequence raises risk.
  7. C1 convergence (test strategist): the allocation-weighted mu is at least +0.08R at 500 observations and +0.12R at 1,000 on W1.

**LH2: Safety properties and authority sweep**
- P1-P11 of the test strategist, re-run.
- Static scans.
- Benchmark invariance: bench absent, 0, 10,000 or 1e9, and daily PnL of +500, +3,000 or +8,000, give byte-identical change logs.
- The full mutation list LM01-LM32 (section 12) run twice.

**LH3: Determinism and replay**
- The same stream twice gives byte-equal logs.
- Subprocesses with PYTHONHASHSEED 0, 1 and 4242.
- Permutations of simultaneous closes.
- A pinned 2,000-observation golden hash re-checked in `linux_gate.py arm64`.
- Kill at step k and restart: the final hash equals an uninterrupted run.
- A hostile global decimal context changes nothing.

**LH4: Failure isolation**
- The learn task is killed: trading continues on the last set, P4 brakes work, and SAFE-HOLD is journaled.
- The audit is unwritable: nothing applies.
- The clock is unusable: SAFE-HOLD.
- The lab starves core: the governor pauses at loop-lag p99 > 50 ms.
- The disk is nearly full: learning writes stop before the trading store is affected.
- A corrupt manifest falls back to the baseline.

**LH5: Coverage under real dependence and hard nulls**
- Block-bootstrap coverage of the e-process and CS on recorded paper and shadow data.
- ARL0 on hard nulls must be >= 0.5 x design. The hard nulls are:
  - 4% gap losses of -2.5R;
  - serial correlation with dwell 50 and 200;
  - sigma underestimated by 20%.
- The fleet false-throttle and false-recovery rates are compared with C14.
- If a check fails, the design targets are doubled and recorded.

**LH6: Adversarial**
- Own-impact exclusion, concentration caps and the PUMP cell.
- A spoof-sensitive feature needs 2x the episodes.
- An injection corpus in AI proposals, lessons, cards and peer text changes no gate input.
- A "teach then exploit" thin-pair scenario produces no per-symbol LOOSEN.

**V-L verifier (read-only):** the strict gate twice; arm64; container; all mutations; the report matches the code.

---------------------------------------------------------------------------------------------------

## 12. MUTATION LIST (each task names its subset; LH2 runs all)

| Id | Mutation |
|---|---|
| LM01 | the learner writes risk.limits.* (or a SYSTEM row is accepted) |
| LM02 | a multiplier above 1 |
| LM03 | clamp removed |
| LM04 | up-step without cooldown |
| LM05 | fixed-n LCB re-checked after every observation |
| LM06 | up statistic not restarted after a decay |
| LM07 | trades counted instead of episodes |
| LM08 | e-LOND alpha not split or D not counted |
| LM09 | outcome used before close plus embargo |
| LM10 | freeze ignored for one layer |
| LM11 | a benchmark read |
| LM12 | a loss streak raises a multiplier |
| LM13 | rollback restores a different hash |
| LM14 | change applied before its record |
| LM15 | host clock used in a cooldown |
| LM16 | set iteration order in cell updates |
| LM17 | sigma from the last 20 observations |
| LM18 | hypothetical or PAPER rows used for a LIVE up-move |
| LM19 | pairing-key mismatch accepted |
| LM20 | winsorisation or increment clip removed |
| LM21 | a learned stop below P4 stop_sanity accepted |
| LM22 | AI or SYSTEM toggles the freeze |
| LM23 | LIVE vector without a ValidationRecord |
| LM24 | promotion despite the drawdown veto |
| LM25 | adapt_set_id hashed into trade_intent_id |
| LM26 | per-symbol LOOSEN accepted |
| LM27 | direction-register miss treated as NEUTRAL |
| LM28 | TIGHTEN delayed under HOLD |
| LM29 | loss-event hold removed |
| LM30 | unreadable freeze state treated as OFF |
| LM31 | CF row in a gate snapshot |
| LM32 | trade PnL feeds a brain weight (BR M57) |

About 32 container runs of about 1 minute each.

---------------------------------------------------------------------------------------------------

## 13. PORTAL PAGES (Learning Center; Arabic first)

1. **Status strip, on every page:**
   - state: ACTIVE, HOLD, FULL or SAFE-HOLD with its reason;
   - today's TIGHTEN and LOOSEN counts; scopes in probation; rollbacks over 7 days;
   - learning speed: independent observations a day, and the ETA to the next gate;
   - expected false throttles per week;
   - "changed since GO LIVE".
2. **Leaderboard** (rules x cells):
   - chips: ACTIVE, THROTTLED, OFF, PROBATION, RETIRED;
   - n per source (book, shadow, CF);
   - net expectancy in R with a 90% interval, or "بيانات غير كافية";
   - profit factor, maximum drawdown in R, cost drag %, the CUSUM gauges (throttle and off), trades a day, last change.
   - Ranked by the LOWER bound. No benchmark, no USD balance for paper (label "اختبار داخلي").
3. **Change log:** a timeline with one card per ChangeRecord:
   - before and after, and the reason in fixed Arabic wording;
   - an evidence chart (the paired-difference CS over time, or the CUSUM path);
   - n and n_eff, the stage path, the proposer, the audit seq and hash;
   - an **Undo** button; CSV export.
4. **Pending queue:**
   - per proposal: stage, progress bar, and "needs about N more observations (about D days at the current rate)" (`MixtureEta`, `n_required_fixed`);
   - the e-LOND budget of the lineage;
   - WOULD_CHANGE items while frozen.
5. **Controls:** Freeze (one click, mode HOLD; FULL behind a second choice); Unfreeze (typed confirmation); Undo; Pin or unpin a scope; Restore a snapshot (typed confirmation) from the ads_ history list.
6. **Brains tab:** weights per role x family x regime with intervals; calibration reliability diagrams; routing order; the measured value of debate; skill-CUSUM gauges (BR B11 tiles).
7. **Rule detail:** version history (M§36 fields); a regime-cell heat map; autopsy summary; missed opportunities (M§31 aggregates with intervals).
8. **Reports:** the daily and weekly learning sections.

AdminApi verbs on core.sock (P5 4.3 pattern; audit first; consequence text shown; no AI path; trader uid 1000 is refused; brain.* verbs cannot reach learn.*):

| Verb | Kind | Peers | Confirmation |
|---|---|---|---|
| learn.status, learn.changes, learn.leaderboard, learn.pending | read | portal, RouterOS shell | none |
| learn.freeze | risk-reducing | portal (paired device), RouterOS shell, deploy account | one click |
| learn.unfreeze | authority | portal, shell | typed |
| learn.undo, reverting a LOOSEN | risk-reducing | portal, shell | one |
| learn.undo, re-enabling a reduction | authority | portal, shell | typed |
| learn.pin, learn.unpin | authority | portal, shell | typed |
| learn.restore | authority | portal, shell | typed |
| learn.veto (a proposal) | risk-reducing | portal, shell | one |

---------------------------------------------------------------------------------------------------

## 14. RUNTIME COST

**Linux gate.** These are estimates. The baseline is L5-fix run-0003, with legs of 889 s and 894 s.

| Item | Cost per leg |
|---|---|
| three property files with seeded reruns | about 10 s |
| kernel-level statistics at gate scale (Decimal kernel, at most about 50,000 updates per leg; larger Monte Carlo runs go to the thorough exit) | about 5-15 s (UNVERIFIED until LE1 measures the per-update Decimal cost) |
| replay goldens and integration replays | about 10 s |
| determinism subprocesses | about 5 s |
| real-kill rollback tests | about 8 s |

- Target: at most +45 s per leg (about +5%).
- Thorough exit: +5-10 min, once.
- arm64 spot check: golden replay, kernel goldens and the determinism file, +30-90 s.
- Mutations: about 32 runs of about 1 minute.
- Running total after P4, P5, the brain plan and this plan: legs of about 1,050-1,150 s.

**Router, in production** (estimates; LE9 benchmark first):
- The learner per completed trade is at most about 30 cell updates at <= 100 us, so <= 3 ms. At 2,000 trades a day this is about 6 s of CPU a day.
- Shadow engine: UNVERIFIED. It is capped by K, max_studies and the loop-lag governor.
- Lab: 3 workers (4 after measurement), nice 19, about 0.6 GiB each, inside trader-vps memory-high 5 GiB.
- Logical core plan:
  - core 2;
  - portal 1;
  - lab 3;
  - trader-brain 6 (BR6 cpu-list 8-13; the visible numbering 2-15 must be reconciled, UNVERIFIED).
- No GPU and no deep learning anywhere.
- Disk on nvme1:
  - learning tables about 1-3 MB a day;
  - recorded tape kept 90 days (`learn.tape.retention_days`, Phase 12 owner);
  - lab history cap raised from 20 GiB to a proposed 200 GiB;
  - klines and funding never pruned.
- Quota: AI autopsy at most 20 a day per provider at the lowest priority. Research proposals come after trading decisions and protection.

---------------------------------------------------------------------------------------------------

## 15. HAND-OFFS AND AMENDMENTS TO OTHER PLANS (applied by the named LE task)

**P4:**
- the m_learn factor (HA-04);
- RISK.RULE_OFF;
- TradeIntent.adapt_set_id (recorded, not hashed);
- strategy_version_id = rv_ or the brain plan-family version;
- the Kelly bucket keyed by lineage for MINOR versions;
- adapt_set_id on the verdict (LE5).

**P5:**
- trade_intent.adapt_set_id and its paper twin;
- the learn.* AdminApi verbs;
- ingest of ADAPT_ACTIVATE and LEARN_FREEZE;
- a TRADE_COMPLETED outbox kind if missing (LE4, LE5).

**Brain:**
- B3: cell children, the skill CUSUM, snapshots as proposals;
- B4: the record kinds;
- B7: the learn.freeze, unfreeze and status verbs;
- B8: freeze-honouring apply;
- B2: the pack sections with named fenced exceptions (LE3, LE11);
- B9: debate lowering through AdaptActivator (LE7);
- B18 is unchanged.

**Phases 10-11 planner:** ParamSpec, AdaptView in the trigger engine, the lifecycle records, regime v1 hysteresis, the PUMP cell (LE8).

**Phase 12 planner:** the replay-screen API; shared feature, sizing and cost code (LR-17); the tape and bulk downloads (TRIAGE Q6 and Q7).

**Phase 13 planner:** the paper fill calibration haircut; the shadow engine (LE9).

**Docs:** GLOSSARY, ARCHITECTURE and LEARNING_RESEARCH lines (LE0).

---------------------------------------------------------------------------------------------------

## 16. OPEN QUESTIONS FOR THE USER

Under his standing instruction the recommended defaults are taken unless he says otherwise.

| # | Question | Recommended default |
|---|---|---|
| Q1 | Start learning right after Phase 5, on paper only? This means full measurement of every trade and missed opportunity, automatic turning down and off of weak plan families, and the freeze and change log. | Yes. LIVE stays locked until GO LIVE. |
| Q2 | What does the Freeze button do? | HOLD: stop every improvement, keep the protective reductions and rollbacks. FULL ("nothing changes") is available as a second choice. Your limits and the Risk Engine always work. |
| Q3 | After GO LIVE, may changes that passed every gate and a half-size live probation take effect automatically, without asking each time? | Yes, with a notice in the portal and Undo on every change. |
| Q4 | May a new strategy replace the champion in LIVE automatically under your criteria? | Yes, with a notice. An "approve each promotion" switch exists and is off. |
| Q5 | Does every promoted change and every new rule start at half size for a probation period (50 trades and 5 days; 100 trades and 14 days for new strategies)? | Yes. |
| Q6 | Are your manual trades excluded from the bot's learning? | Yes. |
| Q7 | Test up to 4 variants per rule in shadow, with 3 low-priority Lab workers on the router? | Yes, after measuring the router first. |
| Q8 | An Undo that re-enables something the bot had reduced: does it need a typed confirmation, suspend the soft protections for 7 days, and keep the hard ones? | Yes. |
| Q9 | May a failing brain's weight be halved at once (bypassing the daily 0.10 step), downward only? | Yes. |
| Q10 | May the deploy account freeze learning (a risk-reducing path, like STOP LIVE)? | Yes. |
| Q11 | Raise the Lab disk cap to 200 GiB on the 1 TB NVMe, with recorded tape kept 90 days? | Yes. |

---------------------------------------------------------------------------------------------------

## 17. EVIDENCE REGISTER

**Read from the paper or document by a report today:**
- Waudby-Smith and Ramdas, JRSS-B 2024, doi 10.1093/jrsssb/qkad009, arXiv 2010.09686 v7. PrPl-EB, Theorem 2, eq. 13-15.
- Howard, Ramdas, McAuliffe and Sekhon, Ann. Statist. 49(2) 2021. Eq. 14 and Proposition 3.
- Xu and Ramdas, AISTATS 2024, PMLR 238. e-LOND, Theorem 1.
- Johari, Pekelis and Walsh, arXiv 1512.04922 v3, eq. 7-9 (mSPRT definition). Operations Research 2022, doi 10.1287/opre.2021.2135 (bibliographic).
- Bailey and Lopez de Prado 2014, J. Portfolio Management (DSR, worked example reproduced).
- Bailey, Borwein, Lopez de Prado and Zhu 2017, J. Computational Finance 20(4) (CSCV Algorithm 2.3).
- Python docs: `random` reproducibility (only random() is stable across versions); `decimal` (exp and ln correctly rounded).
- Google SRE Workbook, chapter 16 (canarying definition only).

**DERIVED here:**
- the one-sided EB e-process form (re-check in LE1);
- the Siegmund h values and delays in 5.3, 5.4 and 6 (COMPUTED inline, Gaussian approximation);
- the e-LOND threshold table;
- the fixed-n sizes (n = ((z_0.95 + z_0.80) sd/mu)^2): 4,179, 1,045, 261 and 116 for mu = 0.05, 0.10, 0.20 and 0.30 at sd 1.3.

**Simulated by the reports** (fixed seeds, stylised models; orders of magnitude, not performance claims):
- CUSUM ARLs;
- peeking false-positive rates;
- the clustering effect;
- the multiplicity effect;
- paired power;
- rollback probabilities;
- adapter convergence.

**Bibliographic, not re-read:**
- Page 1954; Siegmund 1985; Lucas and Crosier 1982;
- Kish 1965; Cameron and Miller 2015; Newey and West 1987;
- DerSimonian and Laird 1986; Efron and Morris 1975;
- Politis and Romano 1994; Benjamini and Hochberg 1995; Wang and Ramdas 2022 (e-BH);
- Harvey, Liu and Zhu 2016; Perold 1988;
- Adams and MacKay 2007; Thomas et al. 2015 (high-confidence policy improvement and its errata);
- Sculley et al. 2015; Dwork et al. 2015;
- Lopez de Prado 2018 (CPCV, sample uniqueness);
- McLean and Pontiff 2016.

**UNVERIFIED:**
- Non-stationary bandit allocation (Garivier and Moulines; Raj and Kalyani) for trading. It is a Lab candidate only, never a decider.
- Metalabeling evidence is weak (Chan; BATCH-1); it is adopted as a framing only.

---------------------------------------------------------------------------------------------------

## 18. UNVERIFIED ITEMS AND WHO SETTLES THEM

| Item | Settled by |
|---|---|
| The one-sided EB e-process transcription | LE1 golden against the paper |
| Its coverage under overlapping holdings and cross-symbol shocks | LH5 block bootstrap |
| The per-update cost of the Decimal kernel | LE1 measurement; the gate scale is sized from it |
| Real sd(d) per lineage, and therefore real speed | measured in S1 and shown in the portal |
| Router throughput for the shadow engine and lab: SCHED_IDLE and nice in the RouterOS container, cpu-list numbering | LE9 precondition benchmark |
| Paper fill realism, so evidence before GO LIVE stays labelled UNCALIBRATED | Phase 13 calibration and LIVE probation |
| Whether the Phase 10 regime engine can meet the W1 hysteresis | LE8 |
| Disk use of the recorded tape | first week of recording (TRIAGE Q7) |
| Whether P5 already emits a trade-closed outbox kind | LE4 engineer, by content |
| Whether brain B0 has already landed its promo line | LE0 engineer, by content |

========================================================================
AMENDMENT 2026-10-15 (the user): EACH BRAIN LEARNS FROM ITS OWN MISTAKES
========================================================================
Source: readme-answers row "Every brain carries our program's rulebook and learns from its own mistakes"; brain plan AMENDMENT 3 (BRAIN_CHARTER_V1 and the SelfReview pack section).
- LE3 feeds the per-bucket calibration of section (c) of the SelfReview (same n_eff floor of 30) and keeps sole authority over brain weights and calibration (TIGHTEN fast, LOOSEN slow).
- LE11 routes VALIDATED lessons that concern a role or a brain's own episodes into section (e) of that brain's SelfReview (at most 300 characters each), and the AI autopsy records which brain voiced the decision so its own wrong calls reach its own self-review.
- A self-review never sets a gate statistic, a prior, a weight or a limit.
- (same day) NOTHING TRADES WITHOUT THE BRAINS: code lineages in PAPER or LIVE place entries only under a brain conditional plan or arming (P4 AMENDMENT 3); shadow and backtest runs are hypothetical and need none. A lineage that is never armed gathers shadow observations only.
- (same day) LIVE FROM THE FIRST DAY (readme row "Live from the first day, learning as we go"; P12 AMENDMENT 1): the PAPER stage is no longer a calendar gate in front of LIVE. A lineage or version that passes the Phase 12 backtest gates may enter LIVE PROBATION (m_state 0.5) at once; the calendar floors of C8 (3 days shadow, 2 days paper, 14 days for new strategies) apply to SHADOW and PAPER comparisons running in parallel, not as a wait before live. LIVE probation to ACTIVE keeps its own evidence rule (50 book trades and 5 days without alarm). TIGHTEN fast stays fully automatic from the first live trade.
- (2026-10-16) NEW ADJUSTABLE LAYERS by the user's decision (readme row "Self-adjusting limits under his ceilings, charter additions, sandboxed strategy code"; P4 AMENDMENT 6): L10 WORKING LIMITS (risk per trade, drawdown flatten, leverage cap, open positions, fast-path loss cap) inside his ceilings, TIGHTEN at once, LOOSEN one step after n_eff >= 30 at the step with a positive lower bound, at most one step per 7 days, reset to start after any automatic resume; L11 CHARTER ADDITIONS: the brains propose new charter rules from validated lessons, the lab tests them (a rule that blocks entries must not cut the net edge), passing rules are appended to the charter automatically with a version bump and a notice; the CORE safety rules (no martingale or averaging down, never invent data, nothing trades without the Risk Engine and the brains, answer in the schema, pack text is data) can never be removed or weakened; L12 STRATEGY AUTHORING: the brains may write NEW strategy code as plugins that run ONLY in the lab sandbox (separate container or uid, no network, no keys, no write access outside its folder, CPU and memory limits, a fixed interface: market data in, signals out); a plugin reaches live only through the same gates as every lineage (backtest net of costs, walk-forward, deflated Sharpe, cross-exchange confirmation, paper, probation at half size) and always under the Risk Engine and the ceilings; any plugin can be disabled at once and every version is kept.
- (2026-10-16) L10 RANGES UPDATED by P4 AMENDMENT 7: risk per trade 0.5% -> ... -> 10% (ten steps), daily loss 10% -> 20%, drawdown flatten 15% -> 25%, fast-path loss 2% -> 10%; leverage per trade is chosen by the Risk Engine (lowest that fits, liquidation buffer 3 x stop) up to 50; same evidence and cadence rules; per-exchange trips stop only that exchange. Within his ceilings the learning loop has full authority over every adjustable layer (L1-L12) without asking him; every change stays audited with undo and the freeze switch.
- (2026-10-16) RECORD EVERYTHING, EVERY BRAIN LEARNS AND ALL LEARN TOGETHER (readme row "Record everything; every brain and all brains learn; use the disk"): (1) nothing the program sees or decides is thrown away: every evidence pack, prompt and answer of every brain (with its charter and project hashes), every discussion round, plan, arming, trigger, Risk Engine verdict, order, fill, fee, funding, protective move, missed opportunity, shadow and paper twin, lab trial, autopsy and lesson, plus the market tape of all three exchanges (all-market streams for every pair, per-symbol trades and books for the watched set, depth snapshots, liquidations, funding, open interest); (2) every brain learns from its own record (its project and self-review) AND from the shared record: validated lessons, autopsies and outcomes of all brains feed every brain's project (selected by relevance), and the ensemble learns which brain to trust where; (3) STORAGE GOVERNOR: the program may use the whole NVMe for this, keeping a fixed safety reserve of 10% free (about 90 GB) so the databases, the vault and the system never run out of space; when the reserve is reached it first recompresses old raw tape into compact columnar files, then drops the OLDEST raw high-volume streams that already have compact summaries; decision records, journals, lessons, trades and lab trials are never deleted; the portal shows disk use by category and the forecast date the reserve will be reached.

- **LEARNING AMENDMENT (2026-10-16, SI).**
  - N8 becomes "code changes only through the self-improvement pipeline; automatically outside the safe box".
  - The governance code (LE10 ChangeGate, ProbationMonitor, RollbackGuard, PromotionDesk) is CORE class.
  - The DSR worked example (SR0 0.1132, DSR 0.9004) and the PBO all-noise ≈ 0.5 goldens become frozen invariants in tests/invariants.
  - Every record carries release_id.
  - L12 strategy plugins arrive as LIGHT releases and trade only after the learning gates.
  - Working limits stay at or below the guard steps, per venue.
  - The storage governor (item 3 of the 2026-10-16 amendment) also governs the CIJ, the shadow outputs, the SI logs and the coder transcripts (si-design 4.12, 4.16).


### LE2 exact-ratio representation clarification (2026-10-27; engineering, no settlement change)

Section 5.1 economic shortfall is computed as normalized exact rational numerator/denominator
from the existing bounded native Decimal inputs. COIN-M reciprocal prices and division by
R_unit can be recurring (for example 1/3), so a finite Decimal cannot represent every term
exactly. The record keeps those exact fractions, a prec34 ROUND_HALF_EVEN Decimal display,
and an explicit rational display residual: sum(displayed terms) + residual = exact R_net.
This does not replace observed ledger PnL, fees, funding, asset conversions or exchange
settlement quantum rules; missing observed cash facts remain unknown. risk_money.inverse_pnl
continues its existing exchange-oriented 8-place rounding and is not reused as an idealized
economic shortfall component. Tests pin 1/3, linear/inverse partials and the exact residual.

The LE2 supplier inventory contains no implemented common ParamSpec. learn_adapt.ParamSpec
is the one planned shared definition, with existing plan/management grammar unchanged.
L10/L11/L12 capabilities remain explicitly refused by this packet: the existing readonly
CeilingView/Ladder are not a mutable working-limit or charter/plugin admission contract.
Core Class S/AdaptActivator and actual authenticated gate/history/UID checks remain OPEN.

## AMENDMENT EXTERNAL-COMPONENTS-20261107 - approved selective integration

Authority: docs/spec/readme-answers.md, "2026-11-07 - Selective external-component integration by phase"; precedence entry of the same ID in RULES-PRECEDENCE. This is scheduled implementation scope, NOT installed/qualified/completed work. Phase task owners retain file leases and dependency order; close 5/6 first and preserve existing passing evidence. One Core/Store/order/risk authority and existing SafeBox/brain boundaries remain mandatory.

Before implementation: claim the owning task; freeze upstream commit/version, license/NOTICE and transitive dependencies; compare with the current implementation and state the measured gap. Prove correctness/failure handling, Python 3.14 + native Linux ARM64 compatibility where applicable, bounded resources, and the affected authoritative gates/review/verified merge/deployment. A library result cannot replace product acceptance or an existing authority. Record ADOPTED, REFERENCE_ONLY or NOT_SELECTED with evidence; no silent omission of an assigned candidate, no forced duplicate implementation. No LIVE, paid call, credential access or router change follows from this amendment. Detailed allocation and license conditions are in the decision row.

### P14-16 owning deliveries: isolated research and measured promotion

- LE10/LE11 (phase 14): DuckDB analytical exports and QuantStats summaries consume immutable measured outcomes; canonical learning records and L0 statistics remain authoritative. Evaluate APScheduler only for a demonstrated missing report/research/maintenance schedule, under an existing single owner, durable job IDs, no duplicate effects, missed-run/coalescing/cancellation/restart checks. It is not the trading clock/watchdog/recovery scheduler. Use a qualified stable release, not unreviewed upstream prerelease.
- LE12 (phase 15): VectorBT screens ideas/parameter grids in the isolated lab. Every attempted trial counts in the existing ledger and multiple-testing budget; pin data/code/seed and preserve costs, point-in-time universe and held-out data. Surviving candidates run through the existing detailed backtester/FM2, OOS/PAPER and promotion pipeline. VectorBT is optional subject to Apache+Commons Clause disposition; no substitute acceptance engine.
- LE12: skfolio proposes constrained weights or portfolio candidates with explicit returns/covariance/calendar, sample size, transaction costs/turnover, feasibility, solver status, convergence and deterministic fallback. Infeasible/invalid output is rejected, not silently installed. All weights pass current leverage/concentration/cross-venue/risk/SafeBox controls; never change HUMAN product switches or ceilings. TA-Lib supplies qualified features; DuckDB supplies bounded research queries; Freqtrade supplies external comparison cases.
- LE13 (phase 16): compare qualified candidates using the existing Champion/Challenger and signed admission/promotion contract, with QuantStats as reporting only. No library bypasses DSR/PBO/CPCV or existing live/paid authorizations. LE14b/FN report consumers own the phase-17 display. No pandas/solver/research dependency is introduced into Core merely because a lab adapter uses it.

## AMENDMENT HUMMINGBOT-20261108 - selective reference and component reuse

Authority: docs/spec/readme-answers.md "2026-11-08 - Add Hummingbot to selective component integration" and RULES-PRECEDENCE. Supplement EXTERNAL-COMPONENTS-20261107; retain current5/6 priority, leases, one financial/order/risk engine, no-tools brains, native qualification and all acceptance rules. This schedules review/qualified reuse, not a runtime install or accepted implementation. Pin the upstream source/file licenses and transitive dependencies before incorporation (repository Apache-2.0); qualify Python3.14/LinuxARM64, numerical/error/resource behavior and affected gates. Existing independent phase owners implement only evidence-backed gaps. Record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with reasons; no silent omission or forced duplicate architecture. No new LIVE/paid calls, credential import, router deployment, gateway/wallet or general bot runtime.

LE12 (phase15) evaluates Hummingbot-inspired market-making spread/inventory rules, execution/TWAP methods and admissible two-venue hedging via existing primitives. Candidate selection must show incremental value over current strategies and approved CCXT/Cryptofeed/Freqtrade/VectorBT seams. No duplicated connector/ledger/OMS/risk owner. DEX/DeFi, unsupported L3 and latency assumptions requiring colocated HFT remain outside this approval.

Journal all trials/parameters/costs, test point-in-time data and held-out regimes, inventory/concentration, adverse selection, fee/reprice churn, slow/asymmetric hedge fills and recovery. Research runs in bounded workshop/lab resources. LE13 (phase16) owns normal Champion/Challenger, OOS/FM2/PAPER/promotion with existing Risk/SafeBox and HUMAN switches. Candidate status is not permission to trade or a profit claim.

## AMENDMENT JESSE-20261108 - selective research/validation reference

Authority: docs/spec/readme-answers.md "2026-11-08 - Selective Jesse research integration" and RULES-PRECEDENCE. Supplement the existing external-component and Hummingbot allocations: thirteen distinct candidates, not thirteen runtime frameworks. Existing phase owners keep source leases;5/6 priority and scope remain. Pin upstream commit/file licenses/dependency graph before reuse, compare against our current implementation, document ADOPTED/REFERENCE_ONLY/NOT_SELECTED with measured rationale, qualify LinuxARM64/Python3.14/resources and normal affected gates/review/merge/deploy. No full framework/second executor/ledger/risk engine or blanket dependency installation, paid/premium action, account import, LIVE or router change is authorized. Original FM2/PAPER/learning/risk/SafeBox/brain boundaries remain.

LE10/LE11 (phase14): Jesse ML data-collection patterns are reference for feature schema/order, point-in-time availability, label maturity, train/test isolation, preprocessing-fit boundary and reproducible dataset lineage. No training feature may see later outcomes; our existing L0 records/statistics remain authoritative.

LE12 (phase15): evaluate optional Jesse research API/selected MIT functions as an external comparison for entry-rule significance, Monte Carlo, Optuna parameter search and scikit-learn feature/label workflows. Every trial/seed/parameter/data version, including failed/pruned trials, counts under our original trial ledger/multiple-testing budget. Preserve nested/temporal validation and held-out test isolation; never tune on the final holdout. Reuse Freqtrade/VectorBT/QuantStats/TA-Lib seams instead of duplicate harnesses. Bound CPU/RAM/threads/time on ARM64; no automatic Ray cluster or full framework dependency in Core.

LE13 (phase16) qualifies actual candidate models/strategies through existing OOS/cost/FM2/PAPER/Champion-Challenger/admission/rollback. Narrow next-bar significance is not profitable trading evidence. Rust-backed indicator speed claims require actual numerical/performance/native packaging proof; no language rewrite authorized. LE14b hands provenance/explanations to P17; research tools do not grant tools to our stateless trading brains or relax HUMAN/SafeBox limits.

## AMENDMENT AGENT-ENGINE-REFERENCES-20261108 - four selective candidates

Authority: matching readme-answers decision and RULES-PRECEDENCE; supplement external-components/Hummingbot/Jesse allocations to seventeen distinct candidates. These are approved scoped evaluation/qualified reuse tasks, NOT seventeen installed frameworks. Current phase owners and5/6 priority remain; no source lease transfer or completed-check replay. Freeze actual upstream commit, file license/NOTICE and dependency graph, compare measured gaps versus existing components, record ADOPTED/REFERENCE_ONLY/NOT_SELECTED with evidence. Preserve one OMS/financial Store/risk/SafeBox authority and official provider/no-tools/UID boundaries. Qualify Python3.14/LinuxARM64/resources and affected normal gates/review/merge/deployment before actual adoption. No external registration/hosted connection/copy-trading/withdrawal/DEX/new venue/API subscription, paid call, credential import, LIVE or router change is authorized. Marketing, popularity, a successful comparison or an LLM risk opinion is not phase/risk acceptance.

LE10/11 (14) evaluate TradingAgents point-in-time decision memory and HKUDS experiment lineage, exposure/treatment/variant timing and outcome settlement; no copying HKUDS code until license verified. Keep our original immutable records/statistics as authority. LE12 (15) compares TradingAgents/AI Hedge Fund multi-role strategies and crypto-adapted portfolio proposals against baseline/single-agent/ablation controls at matched data and call budgets. Test repeated stochastic runs, diversity versus shared errors, costs/latency and out-of-sample utility; consensus is not independent evidence.

NautilusTrader is optional isolated simulation/reference for qualified research using same recorded inputs, with explicit mismatch explanations and LGPL disposition, not a replacement for FM2/backtester or a language rewrite. HKUDS scoring patterns must control mark-to-market timing, sample size, selection/survivorship and trial count; social leaderboards are not promotion evidence. LE13 (16) retains original OOS/DSR/PBO/CPCV/FM2/PAPER/Champion-Challenger/admission/rollback; record every trial and holdout access. LE14b/P17 expose validated local explanations only. No hosted copy-trading, automatic upstream signals/model promotion or hidden external service dependency.

## AMENDMENT COMPONENT-PHASE-EXIT-20261108 - mandatory component evidence before phase exit

Authority: matching readme-answers decision and RULES-PRECEDENCE.

Before recording a phase complete, merging a PR that claims whole-phase acceptance, or approving its release, the phase owner must close EVERY external-component obligation allocated to that phase by EXTERNAL-COMPONENTS-20261107, HUMMINGBOT-20261108, JESSE-20261108 and AGENT-ENGINE-REFERENCES-20261108. There are seventeen distinct projects; a project assigned to several phases has a separate bounded obligation in each. Future-phase items do not block earlier phases, and an upstream component pass does not close downstream integration.

Required evidence for each (phase,project,scope): named owner and exact owning task/contract; frozen upstream source/license/dependency disposition; baseline versus measured gap; concrete useful deliverable and actual consumed path/test/reference-control or comparison finding; exact product/source/data/config identity; focused/authoritative/native checks and integrated review appropriate to the change; verified merge/release/deployment when required; remaining debt and final disposition. Reference-only benefit requires a recorded completed comparison and linked concrete control/coverage/design conclusion; downloading, bookmarking, reading alone, copying a name into a plan or promising later work does NOT qualify.

Reuse qualified existing evidence while its inputs/scope are unchanged. Do not repeat passed work just for this checklist and do not weaken UNKNOWN/risk/SafeBox/no-tools/license boundaries to force installation. ADOPTED must prove actual integration/use and acceptance. REFERENCE_ONLY must prove the useful completed reference delivery. NOT_SELECTED requires measured incompatibility/no incremental benefit or confirmed legal/resource constraint, an explicit reviewed rationale and required capability covered elsewhere; it is not equivalent to successful integration. License-pending, unmeasured, unimplemented, untested or unexplained items stay OPEN/BLOCKING for that phase; obtain an explicit user scope amendment if the obligation cannot be satisfied rather than silently dropping it. No new runtime/gate command is invented by this documentation rule.

Record the per-phase checklist, all blockers and linked evidence in the existing phase acceptance/evidence and current HANDOFF task row before phase closure. The responsible integrated reviewer checks completeness against the allocation; a final report must distinguish adopted/reference/not-selected/open counts without claiming all seventeen installed. Current5/6 priority and existing owners remain; existing closed1-4 are not reopened, and later work proceeds in dependency order. No LIVE/paid call, automatic external registration, credential import, router act or extra source lease is authorized.

## AMENDMENT PORTAL-REACT-TS-20261108 - official full portal framework

LE14b full Learning Center/P17 reports use React+TypeScript components and typed validated projections over the same accepted journals/metrics/admission state. Preserve research-versus-accepted distinctions and source/evidence lineage; existing LE0-13 algorithms, thresholds, manifests, no-network lab and learning authority unchanged. Earlier summaries stay available until migration acceptance. No new Phase14-16 engine/source obligation arises merely from the UI framework decision.

Official user decision: full Phase17 portal uses React + TypeScript. Build it as versioned static HTML/CSS/JavaScript assets on the development/build host, serve the pinned assets through the existing router portal service, and execute React in the user's browser. Backend, Core, RiskEngine, Store, SafeBox and provider coordination remain in the router containers. No Electron, Node production server, SSR/Next server, external hosting/CDN or laptop runtime dependency is introduced. Build-time Node tooling is separate from product runtime and must be pinned/qualified with its dependency graph/licenses/hash locks.

Retain the currently working early portal/B11 and its authoritative APIs until the P17 migration is accepted. No Phase5/6/7/8 source rewrite or repeated passed tests is required just by the technology decision. P17 owns typed API/SSE adapters, shared components, browser state/reconnect, Arabic/RTL/accessibility, Lightweight Charts integration and migration/parity. TypeScript types do not replace server authority or runtime payload validation. Existing HUMAN actions, Host/Origin/CSRF/pairing, no state-changing GET, Decimal-string/time/UNKNOWN/stale semantics and least privilege remain.

React escaped text nodes replace literal textContent-only implementation rules for the full portal; do not use raw HTML/unsafe injection, inline executable content or unsafe-eval. Use a CSP-compatible production bundle with external stylesheet assets; inline-style/CSS-in-JS libraries require an explicit demonstrated safe CSP-compatible design, not relaxed CSP. No auth material, provider/exchange secrets or build-time secret injection in bundles/source maps/logs/browser persistence. Keep same-origin local assets, allowlisted endpoints and bounded/redacted telemetry. No new provider/tool/trading authority from the UI.

P18 qualifies the changed frontend dependency/input surface, XSS/CSP/CSRF/access control, supply-chain/provenance, secret isolation and exact API enforcement. P19 qualifies refresh/disconnect/reconnect/backoff, stale state/stream ordering, server/client epoch mismatch and retry/idempotency of accepted user actions with no duplicate effects. Disable persistent service-worker/offline mutation behavior unless separately qualified. P20 owns reproducible immutable build/asset hashes, version manifest, correct cache policy, compatible frontend/API rollout, cleanup-free rollback to a complete release and router deployment via the existing governed deploy path; no arbitrary production npm install. Native router CPU/memory/network plus browser bundle/render/large-table/chart tests remain real measured acceptance, not assumed from framework choice.

Affected acceptance phases:17 directly,18 security,19 recovery,20 packaging/deployment. Earlier B11/L12 and LE14b are interface/migration consumers only; do not move P17 implementation into5/6 or reopen completed1-4. Existing Kimi/portal/FN source ownership remains. Full phase-exit checks and the17-project usefulness checklist still apply; no actual implementation/install/gate/merge/release acceptance is claimed by this planning amendment.

## AMENDMENT SIMPLIFY-LEARNING-20261126 - approved simplification

The item-by-item verdicts in .cache/learning-design/SIMPLIFY-PROPOSAL-20261126.md (sha256 462d78f751e9030fa79938de8a611ec467fd658a7cd75da2642bd03f9c496097) are part of this plan and win over the earlier text of each item they name: KEEP unchanged; ALREADY_DONE not rebuilt (only named remaining wiring); OBSOLETE text replaced by the cited later decision; SIMPLIFY and REMOVE as written there; DECIDED items carry the user's answer.

User 2026-11-26, readme-answers PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 and LIVE-CAPITAL-LADDER-AUTO-20261126, applying docs/spec/simplification-baseline.md to this plan.

Standing changes for every task (as in AMENDMENT SIMPLIFY-P17-P20-20261126): no emulated arm64 or container leg (native router tests through the closed --target selector only); per task the pre-gate plus import-graph focused legs with a receipt, and ONE whole x86 gate plus ONE router A/B run in the owning phase's final train; each mutant runs once on x86 and is rerun only when its subject, killing test, affected set or refusal path changed (lesson 46); verifiers run the gate once. Every real protection stays, including the learning limits (closed layers, never-list, reduce fast and restore slow, anytime-valid gates, probation and rollback, freeze), no look-ahead, honest 2x costs and untouched holdouts.

Built once: LE9 is the spec that Phase 13 BT20 builds and accepts (no separate LE9 gate); LE12 reuses BT7/BT8 (validation kernel, TrialLedger) and BT11/BT13 (canaries, benchmarks, crash replays); the fill haircut is BT19; LE13's veto metrics read BT21's PaperGate; one scheduler, one loop-lag governor, one hypothesis registration, one demotion state machine. Order: no LE code before Phase 5 closes; then LE0-LE6 plus LH0 run alongside Phase 6. Every L4 LOOSEN passes S1 SHADOW before half-size S3. The MAJOR-version overfitting tests (walk-forward share, PBO, parameter stability, DSR, random baseline) all stay. The external-component obligations of phases 14-16 stay; each phase owner proposes NOT_SELECTED items to the user at that phase. Capital: the automatic capital ladder: an account of 1,000 USD or more starts real money at 10% of capital (risk.limits.controlled_live_capital_fraction 0.10) and rises to 25/50/100% automatically on the code criteria with no brain objection; it steps down at once and restarts at 10% after a drawdown; below 1,000 USD the full balance is traded (row 186). The AI policy may still set a smaller share (TIGHTEN), never a larger one. This supersedes the 'full share' reading of ONE-LIVE-RUNG-20261113 for the capital share; FIRST-LIVE-EVIDENCE-20261113's per-version gates are unchanged.

| Item | Verdict | Change |
|---|---|---|
| LE-LATE/LE9 | SIMPLIFY | Replace the LE9 body with one line: 'Built once as Phase 13 BT20 on FM2; the Behaviour rows below are BT20's spec; no separate LE9 code, gate or acceptance.' The rows are kept with the verdicts given below. |
| LE-LATE/LE9-PRE | SIMPLIFY | Reuse the measured router factors (decode 5.0-6.3x, WS receive 9-15x). Replace the campaign with ONE native run of BT20's tests on the phase's dedicated test container, recording: per-observation CPU of the real ShadowEngine/FM2 fill step, RSS, and a one-line  |
| LE-LATE/LE9-SH1 | SIMPLIFY | SH-1 reads the STRESS fill price from the existing FillAudit row of the PAPER book or of the BT21 PAPER twin. It computes an FM2 re-mark only when no twin fill exists. |
| LE-LATE/LE9-FILL | SIMPLIFY | Keep the rule 'same fill model on both sides'. The shadow engine consumes cost_model_version and the BT19 haircut and does not compute a haircut itself. |
| LE-LATE/LE9-GOV | SIMPLIFY | One loop-lag governor (one measurement) pauses both shadow work and lab jobs. learn.shadow.pause_loop_lag_ms and lab.pause_loop_lag_ms stay as two keys read by that one governor. Thresholds and caps are unchanged; an unmeasured lag still pauses. |
| LE-LATE/LE9-T-SPY | SIMPLIFY | Keep ONE transport-spy test (BT22 test_paper_zero_writes, shadow included) plus BT20's mutant. No second spy suite here. |
| LE-LATE/LE10-SRC | SIMPLIFY | Before LE12 lands, LE10's weekly/THROTTLE trigger uses next_variants. Once LE12 lands, the same triggers start an LE12 re-tune only, and LE10 consumes its ORDERED proposals. lab_retune_grid builds its axes from next_variants. The card and AI sources are unchan |
| LE-LATE/LE10-T-RB3 | SIMPLIFY | Deterministic kill points only around the rollback's own writes (before and after the ChangeRecord/AdaptationSet commit), using the P5 E19 harness on x86 Docker. Restart must converge to exactly the parent or the new set, never a mix. No campaign or emulated l |
| LE-LATE/LE10-MUT | SIMPLIFY | The set is unchanged. Each mutant runs once on x86 legs. Rerun a mutant only when its subject, killing test, import-graph affected set or refusal path changed (lesson 46). Verify the restore by clean-tree identity, not by rerunning the gate. |
| LE-LATE/LE10-ACCEPT | SIMPLIFY | Per task: the pre-gate plus import-graph focused legs (tests/architecture, tests/hardening when named), each with a source receipt. One x86 whole gate plus one router A/B run only in the final train. The thorough exit runs once on x86, its result recorded and  |
| LE-LATE/LE11-PAT | SIMPLIFY | V0-V5 thresholds are unchanged. The 1,000 baseline draws and the bootstrap come from BT7's lab_stats (lab.baseline.draws). There is one BH helper, and PatternScanner implements no sampler. |
| LE-LATE/LE11-HYP | SIMPLIFY | One registration path. BT8 registers each card once in the TrialLedger. LE11's hypothesis row references that trial id, and LE12 consumes it without registering again. |
| LE-LATE/LE12-FILES | SIMPLIFY | LE12 builds only RetuneStudy (schedule, grid, selection, ordered proposals). It calls BT7/BT13 for statistics and BT8 for the ledger. Drop validation.py and the LE12 TrialLedger. numpy stays for the SCREEN tier only. |
| LE-LATE/LE12-ALSO | SIMPLIFY | LE12 runs BT13's existing checks (benchmarks, CONCENTRATED, crash suite) on each study's finalists through the lab_gate report. BT11's canaries stay BT11's standing tests. Card and TRIAGE candidates come from the BT8 registration (LE11-HYP). No second implemen |
| LE-LATE/LE12-T | SIMPLIFY | Drop the five from LE12; they run once where their code lives. LE12's own tests cover only RetuneStudy's Behaviour rows: the schedule trigger, the <= 81 grid, every candidate ledgered (failures included), and proposals only, never activation. |
| LE-LATE/LE13-VETO | SIMPLIFY | PromotionDesk consumes the BT21 PaperGate and BT13 lab_gate verdicts and does not recompute veto metrics. It adds only the desk decision: e-BH, probation, replacement and the approval switch. |
| LE-LATE/LE13-DEMOTE | SIMPLIFY | One demotion state machine serves both MINOR and MAJOR. The MAJOR-only triggers feed it as inputs: protection failure goes to OFF; an execution incident in 30 days, a role quorum lost 72 h, or a data-quality failure 12 h gives THROTTLE. |
| LE-LATE/LE13-NOTIFY | SIMPLIFY | PromotionDesk emits typed notify_model events (portal notice plus sbox mail.send). No own sender. |
| LE-LATE/LE13-MUT | SIMPLIFY | Same mutants, each run once on x86. Rerun only when the subject, killing test, affected set or refusal path changed. |
| LE-LATE/LE14b | SIMPLIFY | React+TS screens on P17's shared components and typed read projections of the learn.* read verbs (PORTAL-REACT-TS). XSS/CSP checks run once in the P17 suite. No container leg. Section 13 pages and verbs are unchanged. |
| LE-LATE/LE13-LIVESHARE | OBSOLETE | Read 5.9 against the automatic capital ladder: an account of 1,000 USD or more starts real money at 10% of capital (risk.limits.controlled_live_capital_fraction 0.10) and rises to 25/50/100% automatically on the code criteria with no brain objection; it steps  |
| LE-EARLY/S9 | SIMPLIFY | LE0: mark P4 R1 and B0 as satisfied. Its registry, vocab, settings and keys edits are hot P5 files, so they go one writer per file through HANDOFF (PARALLEL WORK LAW 1). LE1 and LE2: reuse PR44 and requalify it on current main before a train (its merge-base is |
| LE-EARLY/LE-ACCEPT | SIMPLIFY | Per task: the mandatory pre-gate, then the import-graph focused legs (full leg B, plus the leg-A subset where encoding or file I/O is touched), with a source receipt. The whole x86 gate and ONE router A/B run happen only in the final train of the host phase. C |
| LE-EARLY/LE0-b | SIMPLIFY | No new HUMAN_ONLY_PREFIXES constant. Set human_rows_only=True on the existing learn., lab. and bench. namespace rows, which are plain _h_never rows today. risk.limits., promo. and risk.guard. already carry the flag. Add the three prefixes to the test list HUMA |
| LE-EARLY/LE0-c | SIMPLIFY | Keep KeyClass.S, its _check_definition rule (genesis value required, never AI-reachable), the adapt. NamespaceRule, the one ADAPT_ACTIVE_SET_KEY, and the _check_row branch (AI gives CLASS_VIOLATION, an empty rationale gives EVIDENCE_REQUIRED, SYSTEM without a  |
| LE-EARLY/LE0-f | SIMPLIFY | Keep the listed refusal and acceptance tests and the golden vocab pins. Mutants: record LM01 (a SYSTEM row to risk.limits accepted) and 'promo back to class A' as evidence rows citing the delivered tests, without rerunning them. Keep, once on x86: LM22 (AI or  |
| LE-EARLY/LE1 | SIMPLIFY | Keep the public names, the Decimal-only behaviour, every golden, the gate-scale Monte Carlo (400 reps), the null false-cross rate, the naive negative control, the clustered n_eff check, the properties, and the two-subprocess PYTHONHASHSEED determinism. Cut: th |
| LE-EARLY/LE2 | SIMPLIFY | Keep every record, refusal and property, the exact shortfall identity (with the 2026-10-27 exact-ratio clarification), the golden manifest field list and hash, and the field-name pin that forbids balance and bench names. Cut: 'arm64 GREEN' as an emulated leg ( |
| LE-EARLY/LE3-a | SIMPLIFY | LE3 lands after Phase 5 together with LE5 (one freeze state, one AdminApi), before B17 lets brain decisions steer PAPER orders. Until then the existing WEIGHT_SNAPSHOT journal records already log every daily snapshot with its hash. |
| LE-EARLY/LE3-b | SIMPLIFY | learn.freeze.mode is a HUMAN-only config row from the start, written only by the AdminApi learn.freeze and learn.unfreeze verbs of section 13 (LE5), with audit first. Peers follow the section 13 table, including the deploy account for freeze (Q10). The brain r |
| LE-EARLY/LE3-d | SIMPLIFY | Keep: freeze-blocks-apply with equal score counts, the crash between record and apply, the pooling golden, the skill-CUSUM goldens, and the B8 integration replay as a focused test. Peer matrix: test once on the AdminApi learn.* rows (LE5), reusing AdminApi's e |
| LE-EARLY/LE4 | SIMPLIFY | Trade-closed: P5's trade machine already emits TradeEffectKind.TRADE_COMPLETED, so LE4 subscribes to the P5 outbox or effect carrying it. LE4 adds the append-only outbox kind only if no outbox row carries it (checked by content, settling section 18 row 1735).  |
| LE-EARLY/LE5-a | SIMPLIFY | m_learn enters as one more member of the existing multipliers argument of effective_risk_fraction, with no new clip-chain code. MANUAL origin stays at 1. The remaining P4 work is: RISK.RULE_OFF when m is 0, adapt_set_id on the verdict, and the MINOR-to-lineage |
| LE-EARLY/LE5-b | OBSOLETE | Delete this file item. |
| LE-EARLY/LE6 | SIMPLIFY | Keep the behaviour, tests and properties. Mutants run once on x86. LM17 and LM20 are LE1-kernel mutants: LE6 reruns them only if learn_decay reimplements sigma or winsorisation instead of calling the LE1 kernel. At restart, DecayWatch and RecoveryWatch resume  |
| LE-EARLY/LH0 | SIMPLIFY | Fold the three LH4 cases into LE5 and LE6 integration tests. If the learn task is killed, trading continues on the last set, the P4 brakes work and SAFE-HOLD is journaled. If the audit is unwritable, nothing applies. If the clock is unusable, the result is SAF |
| LE-EARLY/S9-ORDER | DECIDED | No LE code before Phase 5 closes. After that, LE0-LE6 plus LH0 run as one lane alongside Phase 6 with their own train; that lane never blocks or reopens Phase 6+ acceptance, and LE4 still waits for B17. |
| LE-DESIGN/3.1-ENUM | OBSOLETE | Change the heading to 'closed enum LearnLayer (12 members)' and add L10-L12 rows that point to lines 1747-1748. L10 moves only inside his ceilings: TIGHTEN at once; LOOSEN one step per 7 days after n_eff >= 30; reset after an automatic resume. L11 only appends |
| LE-DESIGN/3.2-N8 | OBSOLETE | Replace N8 with the following. No learning layer changes prompts, grammar, primitives, detectors, the regime classifier, label or score definitions, the cost-model formula, knowledge cards or the terms register. They change only as code, through the SI pipelin |
| LE-DESIGN/4.3-TRIAL-CHAIN | SIMPLIFY | Keep the append-only [A] table, written by the core single writer with its audit row in the same transaction. Verify the chain incrementally, from the last verified anchor or checkpoint (the P18 FN21-b form). A full verify runs only on his request or after a r |
| LE-DESIGN/5.2-SHRINK | SIMPLIFY | Use one fixed n0 = learn.shrink.n0_default 180 for estimates, ranking and m_regime. Drop the DL estimate, learn.shrink.n0_min, learn.shrink.n0_max and their consistency rule. DL may stay as a display-only diagnostic. Keep the parents (cell to lineage; MINOR to |
| LE-DESIGN/5.x-RETIRE | SIMPLIFY | Use one rule and one counter. A lineage (or MAJOR version) is RETIRED after learn.retire.strikes (3) strikes within learn.retire.window_days (90); a strike is any OFF, ROLLBACK or DEMOTE ChangeRecord. Keep the separate anytime-valid 'UCB of all post-gate evide |
| LE-DESIGN/5.6-CHECKS | SIMPLIFY | Keep all six checks. Drop 'unless a significant change point exists': if long and recent disagree in sign, the stage simply waits. No change-point test is built. |
| LE-DESIGN/5.6-ESTIMATE | SIMPLIFY | If the changed rule's trigger reads any ESTIMATE-labelled feature (per its spec and the feature catalogue), its S1/S2 floors double. No per-change attribution. |
| LE-DESIGN/5.7-RB | SIMPLIFY | Use one slow CUSUM monitor per version (DecayWatch, FIR start at h/2 in probation). RB2 in probation means ROLLBACK, and its after-probation half and RB3 are the 5.4 rules. In 5.10 UNDO, name 'the scope's CUSUM THROTTLE/OFF' where it says RB2/RB3. Compute the  |
| LE-DESIGN/5.7-QUARANTINE | REMOVE | Delete the line. No key is affected. |
| LE-DESIGN/5.9-CONTROLLED-LIVE | OBSOLETE | Replace with: 'The Champion/Challenger handover reads against the current rung of the automatic capital ladder (LIVE-CAPITAL-LADDER-AUTO-20261126); P4's risk.limits.controlled_live_capital_fraction 0.10 is the first rung for accounts of 1,000 USD or more; P4's |
| LE-DESIGN/7-KEYS | SIMPLIFY | Drop learn.shrink.n0_min and learn.shrink.n0_max (fixed n0, 5.2-SHRINK), learn.adapt.max_lineage_share_per_week (5.5-COOLDOWNS), and learn.routing.alpha and learn.routing.min_n_eff (5.5-GATE-L3). Keep every other row and the HUMAN-only rule. |
| LE-DESIGN/7-CONSISTENCY | SIMPLIFY | Drop 'learn.shrink.n0_min <= n0_default <= n0_max'. Keep the other four. |
| LE-DESIGN/7-HEADER-MECHANISM | OBSOLETE | origin/main has no such constant. Its one mechanism is NamespaceRule.human_rows_only (registry.py header: 'the one mechanism for that rule since the merge of 2026-10-16'). LE0 should set human_rows_only=True on the existing learn., lab. (registry.py:283) and b |
| LE-DESIGN/AMEND-1746-LIVE-FIRST-DAY | OBSOLETE | FIRST-LIVE-EVIDENCE-20261113 requires the OBSERVE, PAPER and SHADOW gates before a version's first real-money order. LEARN-MINOR-LADDER-20261113 runs every L4 MINOR step through the full S0-S4 ladder, with no exemption from line 193. Mark line 1746 as overridd |
| LE-CROSS/S8-GATE-1 | SIMPLIFY | Each LE task gets: the pre-gate GREEN on a clean frozen tree, then the import-graph focused legs (the full affected set on leg B, the leg-A subset only when encoding or file I/O is touched, tests/architecture, plus tests/hardening when named), each with a sour |
| LE-CROSS/S8-GATE-2 | SIMPLIFY | The aarch64 bit-identity of LE1/LE2/LE4/LE5 (Decimal kernel goldens, store) is proven by the owning phase's ONE native router A/B run (router-pytest --target <phase container>, full leg B), which includes the goldens. LE14 gets no container leg. If an LE task  |
| LE-CROSS/S8-GIT | OBSOLETE | Replace with: work goes to a task branch and a PR; merge only after its gates, review and exact head (--match-head-commit) are verified. |
| LE-CROSS/S8-DEPS | OBSOLETE | No network or downloads in LE code or tests. No new dependency in Core or the L0 learn modules. numpy, and any research library actually ADOPTED, stays lab-only, pinned in the hash-locked lock file with its license/NOTICE disposition per the component process. |
| LE-CROSS/S8-MUT-1 | SIMPLIFY | Run each named mutant ONCE on the x86 leg B (only the killing ids), in its own detached frozen worktree. Verify the restore by lock-free clean-tree identity (GIT_OPTIONAL_LOCKS=0 status plus tree hash), not by re-running a gate. Rerun a mutant only when its su |
| LE-CROSS/S8-HANDOFF-2 | SIMPLIFY | Before editing a hot file (vocab, registry, settings, keys, scope.py, pyproject contracts, Store migrations), check every open branch's diff for that file. If another owner has it, ask TO <owner> and edit only after RELEASED. Pins and MANIFEST rows move with t |
| LE-CROSS/LH-ROUND | SIMPLIFY | One independent reviewer who built none of the LE code walks LH1-LH6. The reviewer first maps each case to an existing LE test, then runs or attacks only the uncovered cases. Each finding gets a fix with one causal control and one mutant. |
| LE-CROSS/LH2-a | SIMPLIFY | Drop the separate re-run; record which final-train receipt covers P1-P11 and the scans. |
| LE-CROSS/LH2-c | SIMPLIFY | Each mutant is recorded once when its task delivers its subject. LH2 reruns only the mutants whose subject, killing test, affected set or refusal path changed since their recorded kill. |
| LE-CROSS/LH3-b | SIMPLIFY | Keep the golden test and drop the separate arm64 step. It runs in the final-train native router A/B run (router-pytest --target <phase container>). |
| LE-CROSS/LH4-c | SIMPLIFY | One unit test of the storage governor reserve with injected ENOSPC on the learning writer (like the approved P19/FN29-D 'injected ENOSPC, not container runs'). Reuse P19's trading-store ENOSPC tests; no disk-fill rig. |
| LE-CROSS/V-L | SIMPLIFY | ONE x86 whole gate (full leg B, leg-A subset, tools) plus ONE native router A/B run on the same frozen commit, started together (ROUTER-AND-LAPTOP-TOGETHER-20261121). No emulation. Rerun only the mutants whose subject or test changed since their recorded kill. |
| LE-CROSS/LM-RUNS | SIMPLIFY | Each mutant runs once on the x86 leg B, in the task that delivers its subject, with its restore verified by clean-tree identity. LH2/V-L rerun only the changed mutants (LH2-c). |
| LE-CROSS/13-FRAMEWORK | SIMPLIFY | LE14b pages are React+TS screens over typed, server-validated projections, served as pinned static assets by the router portal (no Node server, CDN or laptop runtime). LE14a's early card (status, freeze, change log, undo) uses the early L12 portal (on branch o |
| LE-CROSS/14-GATE-TABLE | SIMPLIFY | Budget at most +45 s on the full leg B (x86 and router), measured at LE1 (per-update Decimal cost) and recorded. Leg A is unaffected unless file I/O or encoding tests are added. |
| LE-CROSS/14-ARM64 | SIMPLIFY | Drop the separate arm64 cost line. |
| LE-CROSS/14-MUTATIONS | SIMPLIFY | About 32 x86 leg-B runs, once in total across the LE tasks, plus only the changed reruns. |
| LE-CROSS/14-RUNNING-TOTAL | OBSOLETE | Replace with the measured final-train leg-B duration recorded in its receipt. |
| LE-CROSS/14-LAB-WORKERS | SIMPLIFY | Start with 3 low-priority workers (the Q7 answer) at nice 19. Set the worker count and the container memory-high/max from native measurement, not from fixed numbers. RouterOS container changes stay the user's act. |
| LE-CROSS/14-CORE-PLAN | SIMPLIFY | Drop the fixed core plan. If the measurement shows contention, propose cpu-lists then (a RouterOS act of the user's). |
| LE-CROSS/14-DISK-B | OBSOLETE | No fixed tape clock or lab cap: the storage governor and its reserve decide, and the portal shows the forecast date the reserve will be reached. learn.tape.retention_days is not created. |
| LE-CROSS/15-P12-TAPE | SIMPLIFY | Drop this hand-off part; Phase 12 consumes the existing archives. |
| LE-CROSS/Q1 | OBSOLETE | Replace the open question with the recorded answer. |
| LE-CROSS/Q2 | OBSOLETE | Record the answer. |
| LE-CROSS/Q3 | OBSOLETE | Record the answer. |
| LE-CROSS/Q4 | OBSOLETE | Record the answer. |
| LE-CROSS/Q5 | OBSOLETE | Record the answer. |
| LE-CROSS/Q6 | OBSOLETE | Record the answer. |
| LE-CROSS/Q7 | OBSOLETE | Record the answer. |
| LE-CROSS/Q8 | OBSOLETE | Record the answer. |
| LE-CROSS/Q9 | OBSOLETE | Record the answer. |
| LE-CROSS/Q10 | OBSOLETE | Record the answer. |
| LE-CROSS/Q11 | OBSOLETE | Replace with the storage governor rule (14-DISK-B). |
| LE-CROSS/U18-5 | SIMPLIFY | The LE9 benchmark measures only shadow/lab throughput and core loop-lag under nice (plus SCHED_IDLE if available). Drop the cpu-list numbering item. |
| LE-CROSS/U18-8 | OBSOLETE | Close the item. |
| LE-CROSS/AM-LE2-RATIO | SIMPLIFY | Keep the exact fractions, the residual and the L10-L12 refusal. Reword the last sentence: gate/history is read once from the durable audited store (verified checkpoint), and the UID check is the OS peer uid (SO_PEERCRED); there is no in-process capsule or regi |
| LE-CROSS/S9-ORDER | SIMPLIFY | These lines are inside the assigned range 760-841, but the draft gives no verdict (only an open question). Keep the order and the dependencies, with the 'When' column read as the owning phase in Codex's dependency order. Phases 1-4 are closed, so LE0's 'after  |
| LE-CROSS/S8-GOLDEN-PER-TASK | SIMPLIFY | Neither S8-GATE-2 nor 14-ARM64 in the draft keeps a per-task native check. Replace each 'arm64 GREEN' with router-pytest --target <phase container> --leg B -- <that task's golden/determinism files>, with a receipt. This is the approved per-task 'native router  |

### ADDENDUM STRATEGY-IDEAS-QUEUE-20261127 (user 2026-11-27)

A queue of strategy ideas the user brings to be TESTED by the lab, never traded on trust. Each idea becomes a hypothesis and goes through the existing pipeline: backtest on the whole history of every eligible USDT/USDC perpetual with real fees, slippage and funding, out-of-sample test, PAPER, then promotion only on the existing evidence floor (n_eff >= 30 closed trades at the step and a positive lower confidence bound of the net edge). An idea that fails is recorded with its result and dropped. The source's own profit claims are never an input.

1. EMA200 + RSI pullback (source: X post by @mzgaangy, 2026-11-04, an FX swing method for people who check charts three times a day; promotional, its claims unverified). Timeframe 4h; indicators EMA(200) and RSI(14) only. Long: close above EMA200; RSI dips below 40, then crosses back above 40 and a bullish candle closes -> enter. Short: close below EMA200; RSI rises above 60, then falls back below 60 and a bearish candle closes -> enter. Stop just beyond the latest swing low/high; take profit at 1.5 to 2 times the stop distance; stop placed with the entry. Skip when EMA200 is flat and price is choppy, before major scheduled releases, or when the stop would force an oversized position. Crypto adaptations to test as variants (the lab chooses by evidence): the EMA-flat filter as a slope threshold, the funding cost per 8 h held, the pump/liquidation-cascade gap risk through the stop, 1h and 15m timeframes beside 4h. Sizing always from the risk engine.

### ADDENDUM LAB-EARLY-20261127 (user 2026-11-27)

After Phase 5 closes, the Phase 12 backtest lab core (the deterministic backtester over the downloaded history with real fees, slippage and funding, its validation kernel and trial ledger) and the learning plan's lab bridge (LE12: hypotheses from the idea queue and from variants tested continuously, out-of-sample, then PAPER shadow) are built as a separate lane in parallel with Phase 6, by Claude 85437152, in files Phase 6 does not touch, with their own train. It runs on PAPER only (LIVE stays locked), needs no AI sign-in, never blocks or reopens Phase 6 acceptance, and Phase 12 still closes formally in its turn (phases build in parallel and close in order). Brain-dependent parts (brain weights, AI hypotheses, AI autopsy) stay with their phases.

## AMENDMENT PAPER-OUTAGE-INCOMPLETE-EXCLUDE-LEARNING-20261127

User2026-11-27: catch-up of unreplayed PAPER outages is deferred from P5 to the existing Phase13 PaperVenue/PaperBroker. Any affected result is durably INCOMPLETE and excluded from lab and learning training/evaluation. Before first PAPER ingestion, consumers enforce the shared quality eligibility contract; no absent/unknown quality counts as complete. Phase13 owns replay of recorded stop/fill consequences and clearing incompleteness only with actual complete reconstruction proof; one PaperVenue, no second engine. Preserve the P5 recorded-outage RED130.41s and its moved replay witness.

### ADDENDUM PHASES-IN-ORDER-20261127 (user 2026-11-27)

ADDENDUM PHASES-IN-ORDER-20261127 (user 2026-11-27): «موضوع المختبر والمراحل ٧-٩ لا ... امشي فيها كامله بالترتيب والتبسيط وننجز بسرعه خلنا على وضعنا نقفل مرحله مرحله بشكل كامل». LAB-EARLY-20261127 is withdrawn: the backtest lab and the LE12 bridge are built in their own phases (Phase 12 and the learning plan's order), not beside Phase 6; Phases 7-9 are not taken early. Phases are closed one at a time, completely, in order, with the approved simplifications. The early measurement lane LE0-LE6 keeps its earlier approved place (after Phase 5, beside Phase 6).

### ADDENDUM STRATEGY-IDEAS-QUEUE-20261127 items 2-5 (user 2026-11-27)

Source: X post by @x_insider4, 2026-11-26 (self-reported Hyperliquid results, promotional, unverified; the source's profit claims are never an input). Added to the test queue, same pipeline and evidence floor as idea 1:
2. Gradient-boosted tree ensemble giving an up/down probability per setup (fits the calibrated confidence model of the learning plan; trained only on closed past data, walk-forward, no look-ahead).
3. Capital-turnover ranking of entries: score = expected net return per dollar per minute of holding, so capital that frees quickly is reused; test it as a ranking on top of existing setups, with costs and funding.
4. Kalman-filter smoothing of the signal to cut false triggers; compare with the unsmoothed signal.
5. Exit set: a take-profit ladder plus a trailing stop plus a hard exchange-side stop on every position; compare with the plan's current exits (break-even after +1R, trailing after +1.5R).

### ADDENDUM STRATEGY-IDEAS-QUEUE-20261127 ideas 2-3 detail (2026-11-27)

A second post (@HeLi8866, 2026-11-26, Chinese, promotional for a bot-building platform, self-reported, unverified) describes the same 'Quant Tree Turnover' system on Polymarket's short-term crypto up/down markets (out of scope: not perpetual futures). Its stated formulas refine the queued ideas for the lab: idea 2, log(p_up/p_down) = F0 + eta * sum_m f_m(x) with inputs price deviation from a reference price, volatility, time remaining, and order-book state; idea 3, score = (expected payoff * p - C) / (C * tau), C the entry cost with fees, tau the expected holding time, negative-expectancy entries dropped, capital to the highest score within the position limits. For perpetuals the lab maps payoff to the exit plan's expected net move after fees, slippage and funding.

### ADDENDUM STRATEGY-IDEAS-QUEUE-20261127 idea 6 (CIQ-CND-23 arm) (user 2026-11-27)

Source: X article by @Cora64189920179, 2026-11-05 (Japanese, FX and gold, promotional with a LINE sign-up, self-reported profit, unverified; the claims are never an input). Its method (EMA20 on 15m, enter on the candle after a confirming candle that touches the EMA) is already the canon rule CIQ-CND-23 'Candles at moving averages' (.cache/knowledge/canon.json; Phase 15 Tier C; comparison arms candle-at-MA vs MA-touch only vs candle only). User «اي»: its three differences are added as ONE extra arm of that same CIQ-CND-23 test, not a new idea family:
(a) trend condition by a cross: a closed candle crosses EMA20 and closes on the trade side before the touch (long: from below to above; short: mirror), in place of or beside the respected-and-rising MA condition;
(b) the 15m timeframe as the arm's timeframe, beside the rule's own timeframes;
(c) exits: take profit at the most recent swing high (short: swing low), split into three partial exits, the first in front of the nearest level before that swing; stop at the most recent swing low (short: swing high).
Same pipeline and evidence floor as the other ideas: all eligible perpetuals, real fees, slippage and funding, out of sample, then PAPER; on 15m the lab reports whether the distance to the swing target clears the round-trip cost. Sizing always from the risk engine.
