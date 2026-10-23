"""Build the P12-P6 ExperimentSpec drafts from the knowledge canon (data only, task P12-P6).

Run with the project venv (``-I`` ignores PYTHONPATH, so the script puts the worktree's ``src`` and
the experiments folder on ``sys.path`` itself)::

    C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I \
        .cache/p12-design-work/experiments/_build/build_drafts.py [--knowledge DIR]

It reads (never writes) ``canon.json``, ``CANON.md`` and ``cards-batch-1..8.json`` of the knowledge
library and writes ``NNN-<id>.json`` (the 111 queued Strategy Lab candidates in the CANON "Strategy
Lab testing order"), ``C<n>-<id>.json`` (the four ALREADY PLANNED rules with their own Lab rows),
``A1-NOT-QUEUED-LAB-CARDS.json`` (the 8 Lab cards with an ADOPT or ALREADY PLANNED home and no
draft) and ``INDEX.md`` into the experiments folder. Deterministic: no clock, no randomness, no
environment; the same inputs give the same bytes. Every draft carries the SHA-256 of its canonical
JSON (``trader_domain.canonical_json``) without the hash field. Each draft carries its layered test
protocol (CANON E6: the general CIQ-VAL rules plus the SS-08, VWV-M02 or CIQ-CND-07 addendum).
"""

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

sys.dont_write_bytecode = True  # scratch tool: leave no __pycache__ in the data folder
HERE: Final = Path(__file__).resolve().parent
EXPERIMENTS: Final = HERE.parent
WORKTREE: Final = next(p for p in HERE.parents if (p / "src/trader_domain").is_dir())
sys.path[:0] = [str(WORKTREE / "src"), str(EXPERIMENTS)]

from _build import appendix, ledger_scopes, protocols  # noqa: E402
from _build import p6_tables as t  # noqa: E402
from trader_domain.canonical_json import canonical_sha256  # noqa: E402

Json = dict[str, Any]

LAB: Final = "STRATEGY-LAB CANDIDATE"
BATCHES: Final = range(1, 9)
EXPECTED_QUEUE: Final = 111
EXPECTED_LAB_CARDS: Final = 211
SEED_HEX_DIGITS: Final = 16
HOLDOUT_FROM: Final = "2025-10-01T00:00:00Z"
RECORDED_WAVE: Final = 8
BLOCKED_WAVE: Final = 9
WAVE_AFTER_BASELINES: Final = 2
WAVE_AFTER_TREND_STATE: Final = 3
STAGE1: Final = "STAGE1_DESCRIPTIVE_REPLICATION"
STAGE2: Final = "STAGE2_TRADABLE_BACKTEST"
ABLATION: Final = "ABLATION_ON_CONSUMERS_WITH_TWINS"
FEATURE: Final = "FEATURE_LIFT_AND_CONSUMER_ABLATION"
COMPANIONS: Final = (
    ("VWV-E01", "T058", "effort versus result, run with wave 4"),
    ("SS-10", "T083 and T029", "the round-number bounce test"),
    ("SS-11", "T029", "trap flags, fade versus follow on the same events"),
    ("SS-54", "T083", "the levels revisit test of Phase 15"),
)
DRAFT_PATTERN: Final = re.compile(r"^(\d{3}|C\d|A\d)-[A-Z0-9-]+\.json$")
ORDER_LINE: Final = re.compile(r"^(\d+)\. ([A-Z]+-[A-Z0-9]+(?:-[0-9]+)?): ", re.MULTILINE)
# "Stage 1" is matched case-sensitively: the RSI "two-step: stage 1" of CIQ-OSC-03 and CIQ-EXIT-01
# is a signal step, not a Stage 1 study.
EVENT_STUDY: Final = re.compile(r"(?i:event[- ]stud)|\bStage 1\b")
RESEARCH_REASON: Final = "a research rule: a descriptive study only, it produces no trading rule"
GROUPED_ROLES: Final = frozenset({t.GATE, t.SIZE})
STANDALONE_ROLES: Final = frozenset({t.ENTRY, t.BASELINE, t.RESEARCH, t.BLOCKED})


# --- inputs ---------------------------------------------------------------------------------------


def _read_json(path: Path) -> Any:  # noqa: ANN401 - parsed input of any shape
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _default_knowledge() -> Path:
    for candidate in (WORKTREE / ".cache/knowledge", WORKTREE.parents[2] / ".cache/knowledge"):
        if (candidate / "canon.json").is_file():
            return candidate
    raise SystemExit("knowledge library not found; pass --knowledge DIR")


class Inputs:
    """The canon, its testing order and the cards, read once."""

    def __init__(self, knowledge: Path) -> None:
        self.knowledge = knowledge
        self.canon: Json = _read_json(knowledge / "canon.json")
        self.canon_md = (knowledge / "CANON.md").read_text(encoding="utf-8")
        self.rules: dict[str, Json] = {r["canonical_id"]: r for r in self.canon["rules"]}
        self.card_map: dict[str, Json] = self.canon["card_map"]
        self.cards: dict[str, tuple[int, int, Json]] = {}
        for batch in BATCHES:
            path = knowledge / f"cards-batch-{batch}.json"
            for index, card in enumerate(_read_json(path)):
                self.cards[card["id"]] = (batch, index, card)
        self.hashes: dict[str, str] = {
            "canon.json": _sha256_file(knowledge / "canon.json"),
            "CANON.md": _sha256_file(knowledge / "CANON.md"),
        }
        for batch in BATCHES:
            name = f"cards-batch-{batch}.json"
            self.hashes[name] = _sha256_file(knowledge / name)
        self.protocols = protocols.Protocols(self.canon)

    def lab_cards(self) -> list[str]:
        return [cid for cid, (_, _, c) in self.cards.items() if c["verdict"] == LAB]

    def home_cards(self, rule_id: str) -> list[str]:
        found = [cid for cid, m in self.card_map.items() if m["home"] == rule_id]
        return sorted(found, key=lambda cid: self.cards[cid][:2])

    def cited_cards(self, rule_id: str) -> list[str]:
        found = [cid for cid, m in self.card_map.items() if rule_id in m["also_cited_in"]]
        return sorted(found, key=lambda cid: self.cards[cid][:2])


def queue_from_canon(inputs: Inputs) -> list[tuple[int, int, str, str]]:
    """(position, wave, wave title, rule id) in canon.json lab_order, checked against CANON.md."""
    queue: list[tuple[int, int, str, str]] = []
    for wave in inputs.canon["lab_order"]:
        for rule_id in wave["rules"]:
            queue.append((len(queue) + 1, wave["wave"], wave["title"], rule_id))
    section = inputs.canon_md.split("## Strategy Lab testing order", 1)[1].split("\n## ", 1)[0]
    from_md = [(int(n), rule_id) for n, rule_id in ORDER_LINE.findall(section)]
    if from_md != [(pos, rule_id) for pos, _, _, rule_id in queue]:
        raise SystemExit("CANON.md testing order differs from canon.json lab_order")
    for pos, wave, _, rule_id in queue:
        rule = inputs.rules[rule_id]
        if rule["verdict"] != LAB or rule["lab"] != {"wave": wave, "seq": pos}:
            raise SystemExit(f"{rule_id}: verdict or lab position disagrees with the order")
    if len(queue) != EXPECTED_QUEUE:
        raise SystemExit(f"queue has {len(queue)} rules, expected {EXPECTED_QUEUE}")
    return queue


# --- draft sections -------------------------------------------------------------------------------


def _stage1_reasons(inputs: Inputs, rule: Json) -> list[str]:
    """Why a Stage 1 (descriptive replication or event study) precedes the next stage."""
    reasons = []
    if rule["ledger"].get("proposed_triage", "").startswith("T165"):
        reasons.append(
            "a chart pattern (T165): Stage 1 precedes Stage 2 for every chart pattern (CANON.md "
            "testing order, third note); SS-08 Stage 1 = descriptive replication against the book "
            "cells"
        )
    if protocols.family_key(rule) == protocols.CND:
        reasons.append(
            "a candle rule: CIQ-CND-07 (3) Stage 1 event study at each completion bar before the "
            "(4) Stage 2 strategy"
        )
    own = json.dumps(rule["definition"]) + rule["phase"] + json.dumps(rule["comparators"])
    if EVENT_STUDY.search(own):
        reasons.append(
            "the rule's own definition, phase or comparators name a Stage 1 or an event study"
        )
    for cid in inputs.home_cards(rule["canonical_id"]):
        card = inputs.cards[cid][2]
        if card["verdict"] == LAB and EVENT_STUDY.search(card.get("test_rule") or ""):
            reasons.append(f"home LAB card {cid}: its test_rule asks for an event study")
    return reasons


def _stages(role: str, reasons: Sequence[str]) -> list[str]:
    if role == t.BLOCKED:
        return []
    if role == t.RESEARCH:
        return [STAGE1]
    if role == t.STATE:
        return [FEATURE]
    if role in GROUPED_ROLES:
        return [STAGE1, ABLATION] if reasons else [ABLATION]
    return [STAGE1, STAGE2] if reasons else [STAGE2]


def _preconditions(
    inputs: Inputs,
    rule: Json,
    wave: int | None,
    stages: Sequence[str],
    reasons: Sequence[str],
) -> list[str]:
    rule_id = rule["canonical_id"]
    out = [
        (
            f"PRE-HARNESS: measurements and harness frozen with defaults only before wave 1 "
            f"({t.HARNESS_FREEZE}) (CANON.md testing order, first note)."
        ),
        (
            "PRE-CODE: the rule exists as a Phases 10-11 RuleSpec with ParamSpecs in a "
            "human-reviewed "
            "release that closes every core grammar gap listed under parse (E13); until then the "
            "draft can be REGISTERED, never run (P12 BT8, law S5)."
        ),
        "PRE-LAB: Phase 12 BT1-BT13 exist and the Stage 1 archive manifest is approved (Q2).",
    ]
    if wave is not None and wave >= WAVE_AFTER_BASELINES:
        out.append(
            "PRE-BASELINES: the wave 1 baselines have run, so their out-of-sample "
            "comparator series exist (every later rule must beat them)."
        )
    if wave is not None and wave >= WAVE_AFTER_TREND_STATE:
        out.append(
            "PRE-TREND-STATE: the production trend state per (symbol, timeframe) is "
            "chosen by the wave 2 ablation (CANON E4); until then with-trend splits are "
            "reported under the frozen default."
        )
    if protocols.family_key(rule) == protocols.CND:
        out.extend(inputs.protocols.candle_preconditions())
    if STAGE1 in stages and len(stages) > 1:
        out.append(
            f"PRE-STAGE1: Stage 1 (descriptive replication or event study) runs and is reported "
            f"before {stages[1]}: " + "; ".join(reasons) + "."
        )
    if wave == RECORDED_WAVE:
        out.append(
            "PRE-RECORDED-DATA: >= 6-12 months of our own OI, long/short-ratio and "
            "liquidation tapes (BT4 recorder); shadow first (CANON wave 8)."
        )
    if wave == BLOCKED_WAVE:
        out.append("PRE-FORMULA: a verified reference implementation exists (BLOCKED).")
    if rule["family"] == "volume-wyckoff-vsa":
        out.append("PRE-VOLUME: VWV-P04 volume validity gate; NO_TRADE on flagged volume.")
    out.extend(t.EXTRA_PRECONDITIONS.get(rule_id, ()))
    return out


def _gap_rows(tokens: Iterable[str]) -> list[Json]:
    rows = []
    for token in tokens:
        missing, owner, e13 = t.GAPS[token]
        rows.append({"token": token, "missing": missing, "owner": owner, "named_in_e13": e13})
    return rows


def _parse(rule_id: str) -> Json:
    return _parse_needs(t.NEEDS[rule_id])


def _parse_needs(needs: appendix.CardNeeds) -> Json:
    if needs is None:
        return {
            "basis": t.PARSE_BASIS,
            "verdict": "NOT_APPLICABLE",
            "note": "a harness test (truncation invariance), not a rule: no RuleSpec to parse",
        }
    uses, core, arms, note = needs
    unknown = [g for g in (*core, *arms) if g not in t.GAPS] + [
        k for k in uses if k not in t.TV1_KINDS
    ]
    if unknown:
        raise SystemExit(f"unknown parse tokens {unknown}")
    return {
        "basis": t.PARSE_BASIS,
        "grammar": t.TV1_GRAMMAR,
        "verdict": "REFUSED" if core else "SUPPORTED",
        "tv1_kinds_used": [f"{k} {t.TV1_KINDS[k]}" for k in uses],
        "exits_available": list(t.RULESPEC_EXITS),
        "core_gaps": _gap_rows(core),
        "arm_only_gaps": _gap_rows(arms),
        "note": note,
    }


def _hypothesis(rule: Json, role: str) -> Json:
    rule_id = rule["canonical_id"]
    override = t.HYPOTHESIS_OVERRIDES.get(rule_id)
    if override is not None:
        h1, h0, source = override
    else:
        h1, h0 = t.HYPOTHESIS[role]
        source = f"role template {role}; the comparators are canon {rule_id} comparators"
    name = f"{rule_id} ({rule['name']})"
    return {
        "role": role,
        "h1": h1.format(name=name),
        "h0": h0.format(name=name),
        "source": source,
        "side": rule["side"],
        "verdicts": "PASS, FAIL or INSUFFICIENT_DATA from lab_gate.evaluate (P12 BT13); a REJECT "
        "is a valid result (P12 BT16).",
        "honest_prior": "CANON: of the 111 Lab candidates 100 have weak evidence and 11 moderate, "
        "none strong; most are expected to fail after costs. Results are hypothetical.",
    }


def _ledger(rule: Json) -> Json:
    ledger = dict(rule["ledger"])
    record = json.dumps(rule, ensure_ascii=False)
    scopes = ledger_scopes.deflation(rule)
    for row in scopes:
        if row["quote"] not in record:
            raise SystemExit(f"{rule['canonical_id']}: deflation quote not in the canon record")
    ledger["deflation"] = scopes
    ledger["global"] = "DSR_global >= 0.50 over every trial of the program (Q12)"
    ledger["triage"] = "TRIAGE.md 'Ledger numbers T162-T167 assigned (2026-10-15)'"
    ledger["batch_local_names"] = (
        "card test_rule ledger names are batch-local (for example 'T163 ledger' in NIS cards); "
        "the binding ledger is proposed_triage (CANON E1 alias table)"
    )
    return ledger


def _structured(rule: Json) -> object:
    grid = t.STRUCTURED_GRIDS.get(rule["canonical_id"])
    if grid is None:
        return None
    record = json.dumps(rule["definition"], ensure_ascii=False) + json.dumps(
        rule["arms"], ensure_ascii=False
    )
    quotes = grid.get("quotes")
    if not isinstance(quotes, list) or not quotes:
        raise SystemExit(f"{rule['canonical_id']}: a structured grid needs canon quotes")
    for quote in quotes:
        if json.dumps(quote, ensure_ascii=False)[1:-1] not in record:
            raise SystemExit(f"{rule['canonical_id']}: grid quote {quote!r} not in the canon")
    return grid


def _grid(inputs: Inputs, rule: Json) -> Json:
    trial_rule, trial_source = inputs.protocols.trial_rule(rule)
    return {
        "arms": rule["arms"],
        "arm_count": rule["arm_count"],
        "arms_total": rule["arms_total"],
        "structured": _structured(rule),
        "family_arms": inputs.protocols.family_arms(rule),
        "trial_rule": trial_rule,
        "trial_rule_source": trial_source,
        "stage2_budget": inputs.protocols.stage2_budget(rule),
        "lab_trial_identity": "a trial = a distinct (spec_hash, window, universe); cost variants "
        "of one trial are the same trial; failed and aborted runs count; N never decreases "
        "(P12 4.5)",
        "trial_count": "fixed at registration = the expanded grid (P12 BT8: trial count = "
        "registered grid)",
        "param_specs": "PENDING: one ParamSpec (lo, hi, step, default, direction when raised) per "
        "tunable value, human-approved code (LE2; P10 OP12)",
    }


def _universe(inputs: Inputs, rule: Json, wave: int | None) -> Json:
    family = rule["family"]
    universe: Json = {
        "venue": "BINANCE",
        "product_scope": [
            {"segment": "USD_M", "family": "CRYPTO_PERPETUAL", "role": "primary"},
            {
                "segment": "COIN_M",
                "family": "COIN_M_PERPETUAL",
                "role": "secondary: inverse PnL in coin; VIRTUAL_WALLET in BACKTEST (Q16)",
            },
        ],
        "excluded_products": list(t.PRODUCT_EXCLUSIONS),
        "scope_rule": "a lineage passes only for the products it was tested on (FV PLAN 8.3, "
        "BT-16 venue_scope widened to product_scope); futures-only by default (readme "
        "2026-10-23; FV-L1)",
        "point_in_time": "UniverseAt(t) (P12 BT6): listed_from <= t, delisted symbols included, "
        "SETTLED folders as separate epochs, dead bars never tradable, no exclusion from a future "
        "delist date, never ranked by today's volume",
        "eligibility_at_t": "P4-eligible at t by the P4 AMENDMENT 1 liquidity limits (24 h quote "
        "volume >= 5,000,000 USD, size <= 0.1% of 24 h volume and <= 10% of visible depth, spread "
        "caps); spread and depth from LIQUIDITY_PROXY before book history exists (Q6)",
        "liquidity_tiers": "BTC/ETH, top-50, median, tail by trailing quote volume at t (CM-1)",
        "timeframes": inputs.protocols.timeframes(
            rule, standalone=t.role_of(rule["canonical_id"]) in STANDALONE_ROLES
        ),
        "cost_floor": "a rule x timeframe x tier cell is not run when its median round-trip cost "
        "exceeds 0.15 R (CM-1)",
        "data_tier": "T0 (1m trade, mark and index klines plus funding) for bar-close rules; T1 "
        "(aggTrades) at the gate for an intrabar level-cross entry with a median hold < 60 min "
        "(P12 4.4)",
        "cross_venue_confirmation": t.CROSS_VENUE,
    }
    if family == "volume-wyckoff-vsa":
        universe["liquidity_tiers"] = {
            "tiers": inputs.protocols.vwv["universe_and_tiers"],
            "source": "VWV-M02 (family addendum, ADOPT): its point-in-time T1/T2 tiers with the "
            "listing-age floors replace the CM-1 tier names for VWV results; the CM-1 slippage "
            "buckets still price the costs",
        }
        universe["product_groups"] = (
            "VWV-M02: TradFi, COIN-M and delivery are separate groups. COIN-M perpetual results "
            "are reported and gated as their own group, never pooled with USD-M; TradFi and "
            "delivery are excluded by default (excluded_products) and would each be a separate "
            "group with its own registration."
        )
        universe["family_note"] = (
            "volume in quote notional (COIN-M contracts x face value); NO_TRADE when VWV-P04 "
            "flags the volume; ANOMALY volume bars block live trading until cross-checked (E12)"
        )
    elif family == "candles-indicators-quant" and rule["canonical_id"].startswith("CIQ-CND"):
        universe["family_note"] = "24/7 translations only: no gap-dependent clause (CIQ-CND-08)"
    elif family == "swing-structure":
        universe["family_note"] = (
            "a wick-defined pivot must be confirmed on markPriceKlines, else UNVERIFIED and "
            "NO_TRADE for patterns using it (SS-01 guard)"
        )
    if wave == RECORDED_WAVE:
        universe["data_tier"] = (
            "recorded FuturesStat (OI, taker, long/short ratios) with first_seen_ns, funding "
            "history and LiquidationPrint (SAMPLE) from the BT4 recorder; USD-M perpetuals"
        )
    return universe


def _window(wave: int | None) -> Json:
    if wave == BLOCKED_WAVE:
        return {"status": "BLOCKED: no window until a verified formula exists"}
    if wave == RECORDED_WAVE:
        return {
            "source": "our own recorded tapes (CANON wave 8); the archive holdout date does not "
            "apply",
            "earliest_registration": ">= 6-12 months of recorded OI, long/short and liquidation "
            "data after the recorder's verified start",
            "final_holdout_proposal": "DRAFT DEFAULT (needs sign-off): the newest 3 months of the "
            "recorded window, frozen at registration and looked at once",
            "route_until_then": "shadow first (FORWARD_ONLY, DATA_WINDOW_LIMITED)",
        }
    return {
        "data_start": "per instrument epoch: first bar with volume > 0 or onboardDate (BT6); "
        "Binance USD-M monthly 1m klines from 2020-01, BTCUSDT 1m from 2019-09-08 through the "
        "Stage 0 REST gap fill",
        "dev": {"from": "epoch start", "to_exclusive": HOLDOUT_FROM},
        "final_holdout": {
            "from": HOLDOUT_FROM,
            "to": "end of data, frozen at registration",
            "looks": 1,
            "rule": "one fixed final holdout for every family, looked at once then burned "
            "(lab.max_test_looks 1)",
        },
        "burned": [],
        "source": "CANON E8 (default taken; needs the GOVERN owner's sign-off) and P12 "
        "AMENDMENT 1 (E8 taken)",
    }


def _split_plan(wave: int | None) -> Json:
    if wave in {RECORDED_WAVE, BLOCKED_WAVE}:
        return {"status": "set at registration (see window)"}
    return {
        "partition": ["DEV (all selection)", "FINAL_HOLDOUT (once)", "FORWARD (shadow, paper)"],
        "walk_forward": {
            "mode": "rolling",
            "train_months": 12,
            "test_months": 3,
            "step_months": 3,
            "source": "CANON E8 and P12 AMENDMENT 1; the P12 4.5 class table differs for class B "
            "(1h: 180/30/30 d) and class D (1d: anchored from 730 d, 180 d test), and the general "
            "CIQ-VAL-04 declares shorter windows 6m/1m on 1h and 2m/2w on 15m: open point",
            "min_train_trades": "lab.wf.min_train_trades 100",
            "min_test_trades": "lab.wf.min_test_trades 20",
            "selection": "plateau selection in train; positive-window fraction >= 0.6; "
            "degradation >= 0.5; anchored walk-forward as a diagnostic (REGIME_DRIFT)",
        },
        "cpcv": {
            "groups": 10,
            "test_groups": 2,
            "splits": 45,
            "paths": 9,
            "statistic": "the 10th percentile of path mean R_net",
            "fallback": "groups shorter than 3 x embargo: N = floor(window / (3 x embargo)) >= 6, "
            "else NOT_APPLICABLE",
            "canon_note": "the general CIQ-VAL-03 names CPCV (6 groups, 2 test) for PBO; the "
            "drafts follow P12 4.5 (N 10, k 2, with N >= 6 as the fallback floor): open point",
        },
        "purge": "drop i if t_i < b1 and e_i + 15 s >= b0",
        "embargo": "h = max(max_hold, feature lookback, 1% of the window) (CPCV only)",
        "unit": "episode (lineage, source, P4 correlation cluster, 1-hour bucket); n_eff = Kish / "
        "DEFF / HAC (LP 5.2)",
    }


def _comparators(inputs: Inputs, rule: Json) -> Json:
    shared = inputs.canon["shared"]["comparators"]
    out: Json = {
        "rule": rule["comparators"],
        "standard_set": shared["COMP-STD (CIQ-VAL-02)"],
        "COMP-TSMOM": shared["COMP-TSMOM (E5)"],
        "COMP-PMA": shared["COMP-PMA (E10)"],
    }
    key = t.FAMILY_COMPARATOR_KEY.get(rule["family"])
    if key is not None:
        out["family_set"] = shared[key]
    return out


def _success(inputs: Inputs, rule: Json) -> Json:
    shared = inputs.canon["shared"]
    return {
        "authority": "promo.lab.* are class H, human-owned keys (P12 BT13, S7); values are the "
        "plan "
        "defaults, cited here, never set",
        "lab_gate_keys": t.LAB_GATE_KEYS,
        "family_requirements": inputs.protocols.family_requirements(rule),
        "lab_to_paper_extra": "OOS LCB >= 0 at 1x and 2x costs; zero leakage flags (incl. "
        "STALE_SIGNAL); the locked test passed; >= 3 regimes and >= 5 symbols (P12 4.5)",
        "canon_gate": shared["gate"],
        "canon_gate_superseded_part": t.SUPERSEDED_GATE_TEXT,
        "cost_pass_condition": shared["cost_model"]["pass_condition"],
        "fm2": list(t.FM2_RULES),
        "crash_suite": list(t.CRASH_SUITE),
        "regime_reports": "point-in-time labels; >= 3 regime_v0 buckets with n_eff >= 30; no "
        "bucket with n_eff >= 50 and UCB90 < 0 unless pre-registered; not CONCENTRATED (P12 4.5)",
        "cross_venue": t.CROSS_VENUE["verdicts"],
        "capacity": t.CAPACITY,
        "on_pass": t.ROUTE_AFTER_GATES,
    }


def _risk(inputs: Inputs, rule: Json) -> Json:
    text = rule["risk_guard"]
    if text.startswith("RISK_STD"):
        text = inputs.canon["shared"]["risk"]
    return {"rule": text, "always": list(t.RISK_ALWAYS)}


def _costs(inputs: Inputs, rule: Json) -> Json:
    shared = inputs.canon["shared"]
    return {
        "rule": rule["costs"],
        "standard_cm1": shared["cost_model"],
        "costs_must_clear": shared["costs_must_clear"],
        "fills": shared["fills"],
        "fm2_stress": list(t.FM2_RULES),
    }


def _feature_library(rule: Json) -> str:
    family = rule["family"]
    if family == "swing-structure":
        return "FEAT-SS detector library (SS-01, SS-03, SS-04, SS-06, SS-22)"
    if family == "volume-wyckoff-vsa":
        return "VWV-P01, VWV-P02, VWV-P04, VWV-M01 bar and wave primitives"
    if rule["canonical_id"].startswith("CIQ-CND"):
        return (
            "CIQ-CND-00 anatomy with the CIQ-CND-04 context gate and the CIQ-CND-06 vetoes and "
            "exit-only targets (the CIQ-CND-07 protocol is in test_protocol)"
        )
    if family == "derivatives-positioning":
        return "DRV-01 open-interest conventions and DRV-07 liquidity gate"
    return "CIQ-IND-00 indicator formula registry and CIQ-REG-01/03"


def _model_versions(rule: Json) -> Json:
    return {
        "rule_spec_hash": None,
        "param_spec_hash": None,
        "plan_vocab": "TV v1 (P10 PLAN 6.6); hash pending OP6",
        "fill_model_version": None,
        "cost_model_version": None,
        "latency_model_version": None,
        "regime_model": "regime_v0 labels for reports (P12 4.5); regime v1 (P10) where S3 is used",
        "trend_state": "the CIQ-REG-03 production state chosen in wave 2 (CANON E4)",
        "feature_library": _feature_library(rule),
        "data_manifest_hash": None,
        "limit_set_hash": None,
        "code_version": None,
        "lab_rng": "SplitMix64 counter streams (P12 BT1 lab_rng)",
        "status": "every null is bound at registration (P12 BT8); results of different model "
        "versions are never pooled (LR-18)",
    }


def _seeds(rule_id: str) -> Json:
    digest = hashlib.sha256(f"{t.SCHEMA}|{rule_id}".encode()).hexdigest()
    return {
        "master_seed_hex": digest[:SEED_HEX_DIGITS],
        "derivation": f"first {SEED_HEX_DIGITS} hex digits of sha256('{t.SCHEMA}|<canonical id>'); "
        "deterministic, no randomness",
        "streams": "lab_rng SplitMix64 keyed by (seed, experiment, trial, purpose)",
        "purposes": {
            "matched_random_baseline": "lab.baseline.draws 1000",
            "stationary_bootstrap": "lab.mc.draws 5000; Politis-White block 5-100",
            "cost_latency_slippage_mc": "lognormal sigma_ln 0.54 until calibrated",
            "param_perturbation": "+/-1 grid step; stability >= 0.6",
            "stop_failure_injection": "rate 0.002 per stop",
            "latency_sampling": "inverse CDF of the latency model",
        },
    }


def _labels(wave: int | None) -> list[str]:
    labels = list(t.LABELS_ALWAYS)
    if wave == RECORDED_WAVE:
        labels += ["DATA_WINDOW_LIMITED", "FORWARD_ONLY (until enough recorded data)", "SAMPLE"]
    return labels


def _card_row(inputs: Inputs, cid: str, role: str) -> Json:
    batch, _, card = inputs.cards[cid]
    source = card["source"]
    return {
        "id": cid,
        "batch": batch,
        "title": card["title"],
        "kind": card["kind"],
        "batch_verdict": card["verdict"],
        "evidence": card["evidence_quality"],
        "document": source.get("document"),
        "pages": source.get("pages"),
        "role_in_rule": role,
        "moved_by": inputs.card_map[cid]["moved_by"],
        "warnings": card.get("warnings", []),
        "test_rule": card.get("test_rule"),
    }


def _hypothesis_row_owner(inputs: Inputs, cid: str, drafted: Mapping[str, str]) -> str | None:
    """The file that loads a card as a hypothesis row: its home's draft or the appendix."""
    home_id = inputs.card_map[cid]["home"]
    if home_id in drafted:
        return drafted[home_id]
    if inputs.cards[cid][2]["verdict"] == LAB:
        return appendix.FILE
    return None


def _cards(inputs: Inputs, rule: Json, drafted: Mapping[str, str]) -> Json:
    roles = {s["id"]: s.get("role", "") for s in rule["sources"]}
    home = [
        _card_row(inputs, cid, roles.get(cid, ""))
        for cid in inputs.home_cards(rule["canonical_id"])
    ]
    cited = []
    for cid in inputs.cited_cards(rule["canonical_id"]):
        batch, _, card = inputs.cards[cid]
        home_id = inputs.card_map[cid]["home"]
        cited.append(
            {
                "id": cid,
                "batch": batch,
                "title": card["title"],
                "batch_verdict": card["verdict"],
                "evidence": card["evidence_quality"],
                "pages": card["source"].get("pages"),
                "role_in_rule": roles.get(cid, ""),
                "home_rule": home_id,
                "home_verdict": inputs.rules[home_id]["verdict"],
                "test_rule": card.get("test_rule"),
                "hypothesis_row_owner": _hypothesis_row_owner(inputs, cid, drafted),
            }
        )
    return {
        "home": home,
        "cited": cited,
        "home_count": len(home),
        "home_lab_candidate_count": sum(1 for c in home if c["batch_verdict"] == LAB),
        "hypothesis_rows": "P10 OP12 cards.py loads each home LAB card as a hypothesis row (id, "
        "source pages, test_rule, status QUEUED) under this draft",
        "cited_rows": "a cited card carries its test_rule and pages for traceability only; its "
        "hypothesis row stays with hypothesis_row_owner (its home's draft, or the NOT_QUEUED "
        "appendix), so no card is queued twice",
    }


def _canon_notes(rule: Json) -> Json:
    notes: Json = {
        "open_issues": rule["open_issues"],
        "disagreements": rule["disagreements"],
        "cross_refs": rule["cross_refs"],
        "absorbed": rule.get("absorbed", []),
        "adopted_parts": rule.get("adopted_parts"),
    }
    related = t.RELATED_LINEAGES.get(rule["canonical_id"])
    if related is not None:
        notes["related_lineage"] = related
    return notes


def _rule_block(rule: Json) -> Json:
    return {
        "canonical_id": rule["canonical_id"],
        "name": rule["name"],
        "family": rule["family"],
        "subfamily": rule["subfamily"],
        "kind": rule["kind"],
        "side": rule["side"],
        "aliases": rule.get("aliases", []),
        "phase": rule["phase"],
        "canon_verdict": rule["verdict"],
        "verdict_reason": rule["verdict_reason"],
        "evidence": rule["evidence_quality"],
        "brain_card": rule["brain_card"],
        "origin_register": rule["origin"],
    }


def build_draft(
    inputs: Inputs, rule: Json, queue: Json, wave: int | None, drafted: Mapping[str, str]
) -> Json:
    rule_id = rule["canonical_id"]
    role = t.role_of(rule_id)
    reasons = _stage1_reasons(inputs, rule)
    if role == t.RESEARCH:
        reasons = [RESEARCH_REASON, *reasons]
    stages = _stages(role, reasons)
    effective_wave = wave if wave is not None else queue.get("runs_with_wave")
    queue = {
        **queue,
        "stages": stages,
        "stage1_reasons": reasons if STAGE1 in stages else [],
        "preconditions": _preconditions(inputs, rule, effective_wave, stages, reasons),
    }
    status = "DRAFT (BLOCKED)" if role == t.BLOCKED else "DRAFT"
    draft: Json = {
        "schema": t.SCHEMA,
        "draft_id": queue["draft_id"],
        "file": queue["file"],
        "status": status,
        "status_note": "data only: not REGISTERED (the P12 BT8 ExperimentRegistry registers), "
        "never run; nothing here activates, arms or trades anything",
        "origin": "KNOWLEDGE",
        "drafted": t.DRAFTED,
        "task": t.TASK,
        "queue": {k: v for k, v in queue.items() if k not in {"draft_id", "file"}},
        "rule": _rule_block(rule),
        "hypothesis": _hypothesis(rule, role),
        "rule_spec_ref": {
            "kind": "Phases 10-11 RuleSpec and LE2 ParamSpec, by hash; lab_spec defines no rule "
            "grammar of its own (P12 4.2)",
            "rule_spec_hash": None,
            "param_spec_hash": None,
            "status": "PENDING: written as code in a human-reviewed release (P10 OP12; CANON E13)",
        },
        "definition": rule["definition"],
        "definition_conventions": inputs.protocols.conventions(inputs.canon["shared"], rule),
        "test_protocol": inputs.protocols.test_protocol(rule),
        "parse": _parse(rule_id),
        "grid": _grid(inputs, rule),
        "ledger": _ledger(rule),
        "universe_rule": _universe(inputs, rule, wave),
        "window": _window(wave),
        "split_plan": _split_plan(wave),
        "costs": _costs(inputs, rule),
        "comparators": _comparators(inputs, rule),
        "success_keys": _success(inputs, rule),
        "risk_guard": _risk(inputs, rule),
        "model_versions": _model_versions(rule),
        "seeds": _seeds(rule_id),
        "labels": _labels(wave),
        "cards": _cards(inputs, rule, drafted),
        "canon_notes": _canon_notes(rule),
        "provenance": {
            "inputs_sha256": {f".cache/knowledge/{k}": v for k, v in inputs.hashes.items()},
            "plans": [
                (
                    ".cache/p12-design/PLAN.md 4.2, 4.4, 4.5, 6.0 P6, BT8, BT12, BT13, BT16, "
                    "AMENDMENT 1"
                ),
                ".cache/p10-design/PLAN.md 6.6, OP12, AMENDMENTS 1-2",
                ".cache/kr-design/PLAN.md BT-16 amendment; .cache/fv-design/PLAN.md 2.4, 8.3",
                "docs/spec/readme-answers.md rows :143, :154, :155, :166, :174 and 2026-10-23",
            ],
            "generator": ".cache/p12-design-work/experiments/_build/build_drafts.py",
        },
    }
    draft["draft_hash_sha256"] = canonical_sha256(draft)
    return draft


# --- assembling all drafts ------------------------------------------------------------------------


def _companion_wave(note: str, rule_id: str) -> int | None:
    """The wave a companion runs with, when the canon note names one ('<id> in T058 (wave 4)')."""
    found = re.search(rf"{re.escape(rule_id)} in T\d+ \(wave (\d+)\)", note)
    return int(found.group(1)) if found else None


def drafted_files(inputs: Inputs) -> dict[str, str]:
    """rule id -> draft file name, for the queue and the companions."""
    out = {rule_id: f"{pos:03d}-{rule_id}.json" for pos, _, _, rule_id in queue_from_canon(inputs)}
    for n, (rule_id, _, _) in enumerate(COMPANIONS, start=1):
        out[rule_id] = f"C{n}-{rule_id}.json"
    return out


def build_all(inputs: Inputs) -> list[Json]:
    drafts = []
    drafted = drafted_files(inputs)
    for pos, wave, title, rule_id in queue_from_canon(inputs):
        seq = inputs.rules[rule_id]["lab"]["seq"]
        queue = {
            "draft_id": f"XSD-{pos:03d}",
            "file": f"{pos:03d}-{rule_id}.json",
            "position": pos,
            "of": EXPECTED_QUEUE,
            "wave": wave,
            "wave_title": title,
            "seq": seq,
            "order_source": f"CANON.md 'Strategy Lab testing order' item {pos} (= canon.json "
            "lab_order)",
            "companion": False,
        }
        drafts.append(build_draft(inputs, inputs.rules[rule_id], queue, wave, drafted))
    note = inputs.canon["lab_order_notes"][1]
    for n, (rule_id, ledger, where) in enumerate(COMPANIONS, start=1):
        if rule_id not in note:
            raise SystemExit(f"companion {rule_id} is not in the canon lab_order_notes")
        runs_with = _companion_wave(note, rule_id)
        queue = {
            "draft_id": f"XSD-C{n}",
            "file": f"C{n}-{rule_id}.json",
            "position": None,
            "of": EXPECTED_QUEUE,
            "wave": None,
            "wave_title": None,
            "seq": None,
            "runs_with_wave": runs_with,
            "order_source": f"CANON.md testing order, second note: {where}, inside the existing "
            f"ledger {ledger}; not numbered in the queue",
            "companion": True,
        }
        drafts.append(build_draft(inputs, inputs.rules[rule_id], queue, None, drafted))
    return drafts


def build_appendix(inputs: Inputs) -> Json:
    """The NOT_QUEUED appendix of the Lab cards with an ADOPT or ALREADY PLANNED home."""
    rows = appendix.appendix_rows(
        inputs.rules, inputs.cards, inputs.card_map, drafted_files(inputs), _parse_needs
    )
    doc = appendix.build(rows, inputs.hashes, t.DRAFTED, t.TASK)
    doc["draft_hash_sha256"] = canonical_sha256(doc)
    return doc


def write_drafts(drafts: Sequence[Json], out: Path) -> None:
    for stale in out.iterdir():
        if DRAFT_PATTERN.match(stale.name):
            stale.unlink()
    for draft in drafts:
        text = json.dumps(draft, ensure_ascii=False, indent=1) + "\n"
        (out / draft["file"]).write_text(text, encoding="utf-8", newline="\n")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--knowledge", type=Path, default=None)
    args = parser.parse_args(argv)
    knowledge = args.knowledge or _default_knowledge()
    inputs = Inputs(knowledge)
    drafts = build_all(inputs)
    extra = build_appendix(inputs)
    write_drafts([*drafts, extra], EXPERIMENTS)
    from _build import index_md  # noqa: PLC0415 - kept apart to keep this module small

    text = index_md.render(inputs.hashes, drafts, lab_card_dispositions(inputs), extra)
    (EXPERIMENTS / "INDEX.md").write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(
        f"wrote {len(drafts)} drafts, {extra['file']} and INDEX.md into {EXPERIMENTS}\n"
    )
    return 0


def lab_card_dispositions(inputs: Inputs) -> list[Json]:
    """Every STRATEGY-LAB CANDIDATE card with its canonical home and that home's verdict."""
    rows = []
    for cid in inputs.lab_cards():
        mapping: Mapping[str, Any] = inputs.card_map[cid]
        home = mapping["home"]
        rows.append(
            {
                "id": cid,
                "batch": inputs.cards[cid][0],
                "home": home,
                "home_verdict": inputs.rules[home]["verdict"],
                "also_cited_in": list(mapping["also_cited_in"]),
            }
        )
    if len(rows) != EXPECTED_LAB_CARDS:
        raise SystemExit(f"{len(rows)} Lab cards, expected {EXPECTED_LAB_CARDS}")
    return rows


if __name__ == "__main__":
    raise SystemExit(main())
