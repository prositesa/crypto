"""Render INDEX.md of the P12-P6 ExperimentSpec drafts (queue order, parse gaps, card coverage)."""

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any, Final

from _build import p6_tables as t

Json = dict[str, Any]
LAB: Final = "STRATEGY-LAB CANDIDATE"


def _cell(text: object) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


def _gaps(draft: Json, key: str) -> list[str]:
    return [g["token"] for g in draft["parse"][key]]


def _header() -> list[str]:
    return [
        "# P12-P6: Strategy Lab ExperimentSpec drafts (data only)",
        "",
        (
            "> **ملخص للمستخدم.** هذه مسودات بيانات فقط لاختبارات مختبر الاستراتيجيات: ملف لكل "
            "اختبار، "
            "بترتيب الاختبار المعتمد في الـ CANON (المقارنات الأساسية أولًا: Donchian والزخم "
            "والسعر مقابل "
            "متوسطه وتقاطع المتوسطات). 111 اختبارًا مرقّمًا و4 اختبارات مرافقة داخل سجلاتها القائمة، "
            "وكل بطاقة من بطاقات المختبر الـ 211 مربوطة بمكانها. لا شيء هنا يعمل أو يتداول: كل "
            "اختبار "
            "يحتاج أولًا أن تُكتب قاعدته كودًا في إصدار يراجعه إنسان، وكلها اليوم ناقصة كلمات في لغة "
            "الشروط (الجدول في القسم 5 يبين ما يفتح كل موجة). النتائج حين تأتي افتراضية، وأغلب "
            "الطرق متوقع أن تفشل بعد التكاليف. التداول الافتراضي عقود آجلة فقط. وكل اختبار يحمل "
            "بروتوكول عائلته كما في الـ CANON (الأطر الزمنية وطريقة عدّ التجارب والمرحلة الأولى "
            "قبل الثانية)، والبطاقات الثماني التي لا تُختبر وحدها محفوظة بنصها في ملف ملحق."
        ),
        "",
        f"- Task: {t.TASK}. Drafted {t.DRAFTED}. Schema `{t.SCHEMA}`.",
        (
            "- Status: DRAFT, data only. Nothing is REGISTERED (the P12 BT8 ExperimentRegistry "
            "does "
            "that), nothing runs, nothing arms or trades. No tracked file was edited."
        ),
        (
            "- Unit: one draft per canonical Strategy Lab candidate of "
            "`.cache/knowledge/canon.json` "
            "(the canon merged the 211 STRATEGY-LAB CANDIDATE cards into 111 candidates and counts "
            "each trial once, CANON E2/E6); every one of the 211 cards is traced in section 6."
        ),
        (
            '- Queue order: the CANON "Strategy Lab testing order" (CANON.md and canon.json '
            "`lab_order`, checked equal by the generator)."
        ),
        "",
    ]


def _files_section() -> list[str]:
    return [
        "## 1. Files and how to regenerate them",
        "",
        "- `NNN-<canonical id>.json`: the 111 queued drafts, NNN = queue position.",
        (
            "- `C<n>-<canonical id>.json`: the 4 companions (ALREADY PLANNED rules whose Lab rows "
            "run "
            "inside their existing ledgers, CANON.md testing order second note)."
        ),
        (
            "- `A1-NOT-QUEUED-LAB-CARDS.json`: the 8 STRATEGY-LAB CANDIDATE cards whose canonical "
            "home is ADOPT or ALREADY PLANNED without a draft, verbatim with a draft parse status, "
            "queue status NOT_QUEUED (section 6)."
        ),
        (
            "- `_build/p6_tables.py` (cited tables: TV v1, gap vocabulary, the per-rule parse "
            "mapping, roles and hypotheses, shared blocks), `_build/protocols.py` (the layered "
            "test protocols of CANON E6, copied verbatim from the canon), "
            "`_build/ledger_scopes.py` (deflation scopes per arm), `_build/appendix.py` (the "
            "NOT_QUEUED cards), `_build/build_drafts.py` (generator), `_build/index_md.py` (this "
            "page), `_build/check_drafts.py` (independent checker)."
        ),
        (
            "- Each draft carries `draft_hash_sha256` = SHA-256 of the canonical JSON "
            "(`trader_domain.canonical_json`) of the draft without that field."
        ),
        "",
        "```",
        (
            "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I "
            ".cache/p12-design-work/experiments/_build/build_drafts.py"
        ),
        (
            "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I "
            ".cache/p12-design-work/experiments/_build/check_drafts.py"
        ),
        "```",
        "",
    ]


def _inputs_section(hashes: Mapping[str, str]) -> list[str]:
    lines = [
        "## 2. Inputs (read only) and their SHA-256",
        "",
        "| File | SHA-256 |",
        "|---|---|",
    ]
    lines += [f"| `.cache/knowledge/{name}` | `{digest}` |" for name, digest in hashes.items()]
    lines += [
        "",
        (
            "Plans read: `.cache/p12-design/PLAN.md` (4.2, 4.4, 4.5, 6.0 P6, BT1, BT8, BT12, BT13, "
            "BT16, AMENDMENTS 1-2), `.cache/p10-design/PLAN.md` (6.6 TV v1, OP12, AMENDMENTS 1-3), "
            "`.cache/kr-design/PLAN.md` (BT-16 four venues), `.cache/fv-design/PLAN.md` (2.4, 8.3; "
            "no P12 AMENDMENT FV text exists), `.cache/techniques/TRIAGE.md` (T162-T167 assigned), "
            "`docs/spec/readme-answers.md` (rows :143, :154, :155, :166, :174; 2026-10-23)."
        ),
        "",
    ]
    return lines


def _queue_section(queued: Sequence[Json]) -> list[str]:
    lines = [
        '## 3. The queue (CANON "Strategy Lab testing order")',
        "",
        (
            "Within a wave the listed order is the run order. Stages: S1 = descriptive "
            "replication or "
            "event study first, S2 = tradable backtest, AB = ablation on consumers with twins, FT "
            "= "
            "feature lift and consumer ablation. Protocol = the family addendum on top of the "
            "general CIQ-VAL rules (CANON E6: SS-08, VWV-M02, CIQ-CND-07; CIQ-VAL = general "
            "only). Cards = home cards that were STRATEGY-LAB CANDIDATE / all home cards."
        ),
        "",
    ]
    abbrev = {
        "STAGE1_DESCRIPTIVE_REPLICATION": "S1",
        "STAGE2_TRADABLE_BACKTEST": "S2",
        "ABLATION_ON_CONSUMERS_WITH_TWINS": "AB",
        "FEATURE_LIFT_AND_CONSUMER_ABLATION": "FT",
    }
    current = None
    for d in queued:
        q = d["queue"]
        if q["wave"] != current:
            current = q["wave"]
            lines += [
                "",
                f"**Wave {current}: {q['wave_title']}**",
                "",
                (
                    "| # | Draft | Id | Rule | Ledger | Evidence | Role | Protocol | Stages "
                    "| Core gaps | Cards |"
                ),
                "|---|---|---|---|---|---|---|---|---|---|---|",
            ]
        rule = d["rule"]
        stages = "+".join(abbrev[s] for s in q["stages"]) or "-"
        cards = d["cards"]
        lines.append(
            f"| {q['position']} | `{d['file']}` | {rule['canonical_id']} | {_cell(rule['name'])} "
            f"| {_cell(d['ledger'].get('proposed_triage', ''))} "
            f"| {rule['evidence']['grade']} | {d['hypothesis']['role']} "
            f"| {d['test_protocol']['family']} | {stages} "
            f"| {', '.join(_gaps(d, 'core_gaps'))} "
            f"| {cards['home_lab_candidate_count']}/{cards['home_count']} |"
        )
    return [*lines, ""]


def _companion_section(companions: Sequence[Json]) -> list[str]:
    lines = [
        "## 4. Companions (not numbered; run inside their existing ledgers)",
        "",
        "| Draft | Id | Rule | Where it runs | Runs with wave | Role | Core gaps | Cards |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for d in companions:
        rule = d["rule"]
        cards = d["cards"]
        runs_with = d["queue"].get("runs_with_wave")
        lines.append(
            f"| `{d['file']}` | {rule['canonical_id']} | {_cell(rule['name'])} "
            f"| {_cell(d['queue']['order_source'])} "
            f"| {runs_with if runs_with is not None else '-'} | {d['hypothesis']['role']} "
            f"| {', '.join(_gaps(d, 'core_gaps'))} "
            f"| {cards['home_lab_candidate_count']}/{cards['home_count']} |"
        )
    return [*lines, ""]


def _gap_table(drafts: Sequence[Json]) -> list[str]:
    core: Counter[str] = Counter()
    arm: Counter[str] = Counter()
    first: dict[str, int] = {}
    for d in drafts:
        pos = d["queue"]["position"]
        for g in _gaps(d, "core_gaps"):
            core[g] += 1
            if pos is not None:
                first[g] = min(first.get(g, pos), pos)
        for g in _gaps(d, "arm_only_gaps"):
            arm[g] += 1
    order = sorted(t.GAPS, key=lambda g: (first.get(g, 10_000), g))
    lines = [
        (
            "| Gap | First queue # (core) | Drafts needing it (core / arm only) | E13 | Owner | "
            "What is missing |"
        ),
        "|---|---|---|---|---|---|",
    ]
    for g in order:
        missing, owner, e13 = t.GAPS[g]
        lines.append(
            f"| {g} | {first.get(g, '-')} | {core[g]} / {arm[g]} | {'yes' if e13 else 'no'} "
            f"| {_cell(owner)} | {_cell(missing)} |"
        )
    return lines


def _wave_unlocks(queued: Sequence[Json]) -> list[str]:
    seen: set[str] = set()
    lines = [
        "| Wave | Drafts | New core gaps to close before any draft of the wave can run |",
        "|---|---|---|",
    ]
    waves: dict[int, list[Json]] = {}
    for d in queued:
        waves.setdefault(d["queue"]["wave"], []).append(d)
    for wave, members in waves.items():
        needed: set[str] = set()
        for d in members:
            needed.update(_gaps(d, "core_gaps"))
        new = sorted(needed - seen)
        seen |= needed
        lines.append(f"| {wave} | {len(members)} | {', '.join(new) or '-'} |")
    return lines


def _parse_section(drafts: Sequence[Json], queued: Sequence[Json]) -> list[str]:
    verdicts = Counter(d["parse"]["verdict"] for d in drafts)
    wave1: set[str] = set()
    for d in queued:
        if d["queue"]["wave"] == 1:
            wave1.update(_gaps(d, "core_gaps"))
    return [
        "## 5. Parse status against TV v1 (draft) and what unblocks each wave",
        "",
        t.PARSE_BASIS,
        "",
        (
            f"Result: {dict(sorted(verdicts.items()))} over {len(drafts)} drafts. No draft is "
            "SUPPORTED by the 34 TV v1 kinds alone: every one needs at least one new primitive, so "
            "no Strategy Lab card can be backtested through the shared decision path (P12 law S5) "
            "until a human-reviewed release adds them (CANON E13). Wave 1 needs: "
            f"{', '.join(sorted(wave1))}."
        ),
        "",
        "Gaps in the order the queue first needs them as core:",
        "",
        *_gap_table(drafts),
        "",
        "Cumulative release plan by wave (each row lists only gaps not needed by an earlier wave):",
        "",
        *_wave_unlocks(queued),
        "",
    ]


def _cards_section(drafts: Sequence[Json], dispositions: Sequence[Json], extra: Json) -> list[str]:
    in_queued = {c["id"] for d in drafts if not d["queue"]["companion"] for c in d["cards"]["home"]}
    in_companions = {c["id"] for d in drafts if d["queue"]["companion"] for c in d["cards"]["home"]}
    by_verdict = Counter(r["home_verdict"] for r in dispositions)
    queued_lab = [r for r in dispositions if r["id"] in in_queued]
    companion_lab = [r["id"] for r in dispositions if r["id"] in in_companions]
    elsewhere = [r for r in dispositions if r["id"] not in in_queued | in_companions]
    non_lab_in_drafts = sum(
        1 for d in drafts for c in d["cards"]["home"] if c["batch_verdict"] != LAB
    )
    lines = [
        "## 6. The 211 STRATEGY-LAB CANDIDATE cards",
        "",
        f"- Cards with batch verdict STRATEGY-LAB CANDIDATE: {len(dispositions)} (batches 1-8).",
        f"- Their canonical home verdicts: {dict(sorted(by_verdict.items()))}.",
        (
            f"- Carried as home cards (with their test_rule) by the queued drafts: "
            f"{len(queued_lab)}; "
            f"by a companion draft: {len(companion_lab)} ({', '.join(companion_lab) or '-'})."
        ),
        (
            "- Carried by no draft as a home card (an ADOPT or ALREADY PLANNED home without a Lab "
            f"row of its own): {len(elsewhere)}, carried verbatim (test_rule, pages, warnings, "
            f"canon home and verdict, draft parse status) by `{extra['file']}` with queue status "
            "NOT_QUEUED, below."
        ),
        (
            f"- The drafts also carry {non_lab_in_drafts} home cards whose batch verdict was not "
            "STRATEGY-LAB CANDIDATE (priors, rejected arms, adopted parts the canon merged in)."
        ),
        (
            "- Every cited card row carries its test_rule and pages too, with "
            "`hypothesis_row_owner` naming the one file that loads it as a hypothesis row."
        ),
        "",
        (
            "| Card | Batch | Canonical home | Home verdict | Home ledger (canon text) "
            "| Cited by drafts | Parse |"
        ),
        "|---|---|---|---|---|---|---|",
    ]
    by_id = {row["id"]: row for row in extra["cards"]}
    for r in elsewhere:
        row = by_id[r["id"]]
        cited = ", ".join(f"`{f}`" for f in row["cited_by_drafts"]) or "-"
        lines.append(
            f"| {r['id']} | {r['batch']} | {r['home']} | {r['home_verdict']} "
            f"| {_cell(row['canon_home_ledger_text'])} | {cited} | {row['parse']['verdict']} |"
        )
    lines += [
        "",
        (
            "These cards follow the canon: an ADOPT home makes them a measurement or filter "
            "(never a "
            "trade by itself); an ALREADY PLANNED home keeps them in that rule's ledger (W6-S15 is "
            "carried by companion `C1-VWV-E01.json`). Their trials, if run, count in the home's "
            "ledger; none is queued twice."
        ),
        "",
    ]
    return lines


def _defaults_section() -> list[str]:
    return [
        "## 7. Defaults these drafts take (each can be changed by the lead or the user)",
        "",
        (
            "1. Product scope: Binance USD-M crypto perpetuals (primary) and COIN-M perpetuals "
            "(secondary, VIRTUAL_WALLET in BACKTEST); futures only by default (readme 2026-10-23, "
            "FV-L1); a lineage passes only for the products it was tested on (FV 8.3). VWV drafts "
            "report and gate COIN-M as its own group and use the VWV-M02 T1/T2 tiers with "
            "listing-age floors."
        ),
        (
            "1a. Test protocol: every draft carries the general CIQ-VAL rules plus its family "
            "addendum (CANON E6), copied verbatim: SS-08 for swing structure (timeframes 1d "
            "primary, 4h secondary, 1h cost-stress only, 1w only for weekly patterns; RAW/VOL and "
            "day-count arms; its trial unit), VWV-M02 for volume/Wyckoff/VSA, CIQ-CND-07 for "
            "candles (Stage 1 event study before Stage 2; n_eff >= 300 per family x timeframe). "
            "Timeframes the rule itself names win over the family default."
        ),
        (
            "2. Dated futures and TradFi perpetuals are excluded from the card universes (same "
            "underlyings; session breaks break the 24/7 candle and gap conventions). Each needs "
            "its "
            "own registration."
        ),
        (
            "3. Window and splits: CANON E8 as taken by P12 AMENDMENT 1: DEV before 2025-10-01, "
            "one "
            "final holdout from 2025-10-01 looked at once, rolling walk-forward 12 months train / "
            "3 "
            "months test inside DEV, CPCV(10, 2) with purge and embargo."
        ),
        (
            "4. Cross-venue confirmation over Bybit, OKX and Kraken (Kraken never confirms alone); "
            "CONFIRMED / BINANCE_ONLY / OTHER_VENUE_CANDIDATE as in P12 AMENDMENT 1."
        ),
        (
            "5. On a pass: live at PROBATION (m_state 0.5) only while armed by the brains (P12 "
            "AMENDMENT 1, P4 AMENDMENT 3); the canon's 'then PAPER as a Challenger' gate step is "
            "superseded (paper and shadow run in parallel)."
        ),
        (
            "6. Seeds: `master_seed_hex` = first 16 hex digits of sha256(schema | canonical id); "
            "lab_rng "
            "streams keyed by (seed, experiment, trial, purpose)."
        ),
        (
            "7. Wave 1 grids are written out (`grid.structured`) from the canon arm settings; "
            "every "
            "other draft keeps the canon arms as text until its ParamSpecs exist."
        ),
        (
            "8. Wave 8 (open interest, funding, long/short): our own recordings, shadow first; the "
            "proposed once-only holdout is the newest 3 months of the recorded window."
        ),
        "",
    ]


def _open_points_section(drafts: Sequence[Json]) -> list[str]:
    no_tf = [
        d["file"]
        for d in drafts
        if d["universe_rule"]["timeframes"].get("status", "").startswith("OPEN")
    ]
    return [
        "## 8. Open points for the lead",
        "",
        (
            '1. Granularity: P12 BT8 and BT16 item 8 speak of registering "the 211 knowledge-card '
            'hypotheses" with a parse status. The canon (2026-10-15, bound into P12 by AMENDMENT '
            "1) merged them into 111 candidates so each trial is counted once. These drafts are "
            "one per canonical rule and carry every card; recommended as the BT8 registration "
            "unit. P10 OP12 `cards.py` loads LAB cards as hypothesis rows: the 9 LAB cards with a "
            "non-Lab canonical home (W6-S15 in companion C1 and the 8 of section 6, carried by "
            "`A1-NOT-QUEUED-LAB-CARDS.json` as NOT_QUEUED) should follow that home, or they are "
            "queued twice."
        ),
        (
            "2. Walk-forward windows: CANON E8 (12 months / 3 months, every family) against the "
            "P12 "
            "4.5 class table, which differs for class B (1h: 180/30/30 d) and class D (1d: "
            "anchored "
            "from 730 d, 180 d test). The drafts follow P12 AMENDMENT 1 (E8); `lab.wf.<class>.*` "
            "are human-owned keys. E8 itself still needs the GOVERN owner's sign-off."
        ),
        (
            "3. Wave 8 data: the canon waits for 6-12 months of our own recordings, but the P12 "
            "Stage 2 "
            "archive already holds 12 months of daily `metrics` (open interest and long/short "
            "ratios; "
            "columns UNVERIFIED until the BT5 header check). Using it would start wave 8 earlier; "
            "the lead decides. The recorded-window holdout (newest 3 months) needs sign-off."
        ),
        (
            "4. The same rule lives in two places: SS-17 and P10 lineage `buc01_turtle20`; SS-24 "
            "and "
            "`crp4_range_revert` (= SL-C5, BT16 item 6); DRV-03 and `b4r24_crowding`. Their trials "
            "must be counted once (one ledger row per (spec_hash, window, universe))."
        ),
        (
            "5. TV v1 has no 1w timeframe: VWV-G01's S4h stack, SS-39 (weekly pipes) and several "
            "arms "
            "read 1w bars (gap TIMEFRAME_OUTSIDE_TV1). Either append 1w to the tf enum in the E13 "
            "release or drop those arms before registration."
        ),
        (
            "6. The parse mapping is the engineer's draft reading; the BT8/BT16 parser against the "
            "merged plan_vocab is authoritative. `src/trader_domain/plan_vocab.py` now exists "
            "uncommitted in the worktree (OP6 lane E) and agrees with the draft's kinds, codes, "
            "BarFrame and WINDOWS_S (checked by `check_drafts.py`); re-run the parse when it is "
            "merged. S3 REGIME_IS and S7 COMPRESSION are listed as used where the canon defines "
            "its own regime or squeeze; their semantics must be checked against the canon "
            "definitions."
        ),
        (
            "7. Nothing needs registering in a tracked file now (data only). When P12 BT1 lands "
            "`lab_spec.ExperimentSpec`, a converter maps these fields (section 9); no new module, "
            "contract row or architecture rule is implied by these drafts."
        ),
        (
            "8. CPCV: the general CIQ-VAL-03 names CPCV (6 groups, 2 test) for PBO; the drafts "
            "follow P12 4.5 (N 10, k 2, with N >= 6 as the fallback floor)."
        ),
        (
            "9. Timeframes outside a family addendum: no addendum names timeframes for the "
            "trend/momentum, oscillator, band, regime, exit, cycle, quant and derivatives rules "
            "(CANON E6); their drafts take the timeframes their own definition or arms name. "
            "Drafts naming none (the lead sets them before registration): "
            f"{', '.join(f'`{f}`' for f in no_tf) or 'none'}."
        ),
        (
            "10. Shared conventions: canon `shared.conventions` is the VWV family block. The "
            "drafts carry it in `definition_conventions` as INHERITED for VWV and as REFERENCE "
            "elsewhere, with the family's own values winning (SS-08 and CIQ-CND-07 timeframes, "
            "the CIQ-CND-00 candle buf, the RX-02 structural-stop buffer). Whether "
            "stop_entry_delta reaches non-VWV rules is for the lead to confirm."
        ),
        (
            "11. Deflation: the union T162 + T165 (CANON E2, written for breakout-type rules) is "
            "applied to every T162 and T165 rule, a superset that never loosens; SS-24's ledger "
            "text names 'T029 / T069': the drafts deflate over T069 (proposed) and leave the T029 "
            "sharing to the lead."
        ),
        "",
    ]


def _glossary_section() -> list[str]:
    rows = [
        ("schema, draft_id, file, status, origin", "header; origin = KNOWLEDGE (P12 BT1 Origin)"),
        ("queue", "position, wave, order source, preconditions, stages (canon testing order)"),
        ("rule", "the canonical rule: id, name, family, kind, side, evidence, brain card"),
        ("hypothesis", "role, H1, H0, verdict values (ExperimentSpec: hypothesis)"),
        ("rule_spec_ref", "the Phases 10-11 RuleSpec and ParamSpec by hash (pending)"),
        ("definition", "the canon definition verbatim (inputs, units, rule, look-ahead guard)"),
        (
            "definition_conventions",
            "canon shared.conventions and shared.safety with the family's scope and overrides",
        ),
        (
            "test_protocol",
            "CANON E6 layering: the general CIQ-VAL clauses and the family addendum, verbatim",
        ),
        ("parse", "draft parse status against TV v1 with the named gaps (BT8 parse status)"),
        (
            "grid",
            (
                "canon arms, structured wave 1 grids with canon quotes, family arms, trial rule "
                "and its source (ExperimentSpec: grid)"
            ),
        ),
        ("ledger", "family ledger, deflation scopes per arm with canon quotes, global DSR"),
        (
            "universe_rule",
            "point-in-time product scope, eligibility, tiers, family timeframes, cross-venue",
        ),
        (
            "window, split_plan",
            "DEV, final holdout, walk-forward, CPCV (ExperimentSpec: window, SplitPlan)",
        ),
        ("costs, comparators", "CM-1 and FM2 STRESS; the rule's comparators and twins"),
        (
            "success_keys",
            (
                "promo.lab.* cited, family requirements, canon gate, FM2, crash suite, "
                "cross-venue, capacity"
            ),
        ),
        ("risk_guard", "the rule's guard plus the Phase 4 sizing and no-martingale laws"),
        ("model_versions, seeds, labels", "bound at registration; lab_rng seed; S8 labels"),
        (
            "cards",
            (
                "home cards with test_rule (hypothesis rows) and cited cards with test_rule, pages "
                "and hypothesis_row_owner"
            ),
        ),
        ("canon_notes, provenance", "open issues, disagreements, input hashes, plan citations"),
        ("draft_hash_sha256", "SHA-256 of the canonical JSON of the draft without this field"),
    ]
    lines = [
        "## 9. Field glossary (maps to P12 4.2 `lab_spec.ExperimentSpec`)",
        "",
        "| Field | Content |",
        "|---|---|",
    ]
    lines += [f"| `{a}` | {b} |" for a, b in rows]
    return [*lines, ""]


def render(
    hashes: Mapping[str, str],
    drafts: Sequence[Json],
    dispositions: Sequence[Json],
    extra: Json,
) -> str:
    """The whole INDEX.md text (``extra`` is the NOT_QUEUED appendix)."""
    queued = [d for d in drafts if not d["queue"]["companion"]]
    companions = [d for d in drafts if d["queue"]["companion"]]
    lines = [
        *_header(),
        *_files_section(),
        *_inputs_section(hashes),
        *_queue_section(queued),
        *_companion_section(companions),
        *_parse_section(drafts, queued),
        *_cards_section(drafts, dispositions, extra),
        *_defaults_section(),
        *_open_points_section(drafts),
        *_glossary_section(),
    ]
    return "\n".join(lines).rstrip("\n") + "\n"
