"""Check the P12-P6 ExperimentSpec drafts against the canon, independently of the generator.

    C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I \
        .cache/p12-design-work/experiments/_build/check_drafts.py [--knowledge DIR]

It re-derives the queue from CANON.md and canon.json, re-reads every draft with the strict reader
of ``trader_domain.canonical_json`` (no floats, no duplicate keys, UTF-8), recomputes every draft
hash and input hash, checks that each draft carries its canon rule verbatim, that every
STRATEGY-LAB CANDIDATE card is accounted for exactly once (a home card of one draft or a row of
the NOT_QUEUED appendix), and that INDEX.md lists the drafts in queue order. It also checks, from
its own reading of the canon, the family test protocol of each draft (CANON E6: SS-08, VWV-M02,
CIQ-CND-07 or the general CIQ-VAL rules), the Stage 1 rules, the deflation scopes, the hypothesis
claims, the companion wave, the structured-grid quotes, the shared conventions and the agreement
of the parse tables with ``trader_domain.plan_vocab`` while it imports. Exit 0 when every check
passes; otherwise it prints each failure and exits 1.
"""

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

sys.dont_write_bytecode = True  # scratch tool: leave no __pycache__ in the data folder
HERE: Final = Path(__file__).resolve().parent
EXPERIMENTS: Final = HERE.parent
WORKTREE: Final = next(p for p in HERE.parents if (p / "src/trader_domain").is_dir())
sys.path[:0] = [str(WORKTREE / "src"), str(EXPERIMENTS)]

from _build import p6_tables as t  # noqa: E402
from trader_domain.canonical_json import (  # noqa: E402
    CanonicalJsonError,
    canonical_sha256,
    loads_strict,
)

Json = dict[str, Any]
LAB: Final = "STRATEGY-LAB CANDIDATE"
QUEUED: Final = re.compile(r"^(\d{3})-([A-Z0-9-]+)\.json$")
COMPANION: Final = re.compile(r"^C(\d)-([A-Z0-9-]+)\.json$")
APPENDIX: Final = "A1-NOT-QUEUED-LAB-CARDS.json"
ORDER_LINE: Final = re.compile(r"^(\d+)\. ([A-Z]+-[A-Z0-9]+(?:-[0-9]+)?): ", re.MULTILINE)
EXPECTED: Final = {"queued": 111, "companions": 4, "lab_cards": 211, "appendix": 8}
ALLOWED_HOME_VERDICTS_WITHOUT_DRAFT: Final = {"ADOPT", "ALREADY PLANNED"}
STAGE1: Final = "STAGE1_DESCRIPTIVE_REPLICATION"
STAGE2: Final = "STAGE2_TRADABLE_BACKTEST"
TRADING_ROLES: Final = {"ENTRY_RULE", "EXIT_OR_TARGET"}
SECOND_STAGE_ROLES: Final = {
    "BASELINE_COMPARATOR",
    "EXECUTION_MODULE",
    "OVERLAY_ON_A_PASSED_PARENT",
    "GATE_OR_FILTER",
    "SIZE_MODIFIER_DOWNWARD",
}
EVENT_STUDY: Final = re.compile(r"(?i:event[- ]stud)|\bStage 1\b")
T_NUMBER: Final = re.compile(r"\bT\d{3}\b")
VWV_ONLY_TIMEFRAME_LINE: Final = "15m only on the top liquidity tier"
TV1_FRAMES: Final = {"1m", "5m", "15m", "1h", "4h", "1d"}
TV1_MAX_WINDOW_S: Final = 14400


class Checker:
    """Collects failures instead of stopping at the first one."""

    def __init__(self) -> None:
        self.failures: list[str] = []
        self.passed = 0

    def check(self, ok: bool, message: str) -> None:  # noqa: FBT001 - a predicate, not a flag
        if ok:
            self.passed += 1
        else:
            self.failures.append(message)


def _knowledge(arg: Path | None) -> Path:
    if arg is not None:
        return arg
    for candidate in (WORKTREE / ".cache/knowledge", WORKTREE.parents[2] / ".cache/knowledge"):
        if (candidate / "canon.json").is_file():
            return candidate
    raise SystemExit("knowledge library not found; pass --knowledge DIR")


def _load_drafts(c: Checker) -> tuple[list[Json], list[Json]]:
    queued: list[tuple[int, Json]] = []
    companions: list[tuple[int, Json]] = []
    for path in sorted(EXPERIMENTS.iterdir()):
        match_q, match_c = QUEUED.match(path.name), COMPANION.match(path.name)
        if not (match_q or match_c):
            continue
        try:
            draft = loads_strict(path.read_bytes())
        except CanonicalJsonError as error:
            c.check(False, f"{path.name}: refused by the strict reader: {error}")  # noqa: FBT003
            continue
        c.check(isinstance(draft, dict), f"{path.name}: not a JSON object")
        if not isinstance(draft, dict):
            continue
        c.check(draft.get("file") == path.name, f"{path.name}: file field {draft.get('file')}")
        body = {k: v for k, v in draft.items() if k != "draft_hash_sha256"}
        c.check(
            canonical_sha256(body) == draft.get("draft_hash_sha256"),
            f"{path.name}: draft_hash_sha256 does not match the canonical JSON",
        )
        if match_q:
            queued.append((int(match_q.group(1)), draft))
        elif match_c:
            companions.append((int(match_c.group(1)), draft))
    return [d for _, d in sorted(queued, key=lambda x: x[0])], [
        d for _, d in sorted(companions, key=lambda x: x[0])
    ]


def _check_queue(c: Checker, canon: Json, canon_md: str, queued: Sequence[Json]) -> None:
    section = canon_md.split("## Strategy Lab testing order", 1)[1].split("\n## ", 1)[0]
    md_order = [rule_id for _, rule_id in ORDER_LINE.findall(section)]
    json_order = [r for wave in canon["lab_order"] for r in wave["rules"]]
    waves = {r: wave["wave"] for wave in canon["lab_order"] for r in wave["rules"]}
    drafted = [d["rule"]["canonical_id"] for d in queued]
    c.check(len(queued) == EXPECTED["queued"], f"{len(queued)} queued drafts")
    c.check(md_order == json_order, "CANON.md order differs from canon.json lab_order")
    c.check(drafted == md_order, "draft order differs from the CANON testing order")
    for pos, d in enumerate(queued, start=1):
        q = d["queue"]
        rule_id = d["rule"]["canonical_id"]
        c.check(q["position"] == pos, f"{d['file']}: position {q['position']} != {pos}")
        c.check(d["file"] == f"{pos:03d}-{rule_id}.json", f"{d['file']}: name")
        c.check(q["wave"] == waves.get(rule_id), f"{d['file']}: wave")
        c.check(q["companion"] is False, f"{d['file']}: companion flag")


def _check_rule(c: Checker, rules: dict[str, Json], d: Json) -> None:
    rule_id = d["rule"]["canonical_id"]
    rule = rules.get(rule_id)
    c.check(rule is not None, f"{d['file']}: unknown rule {rule_id}")
    if rule is None:
        return
    name = d["file"]
    c.check(d["schema"] == t.SCHEMA, f"{name}: schema")
    c.check(str(d["status"]).startswith("DRAFT"), f"{name}: status")
    c.check(d["origin"] == "KNOWLEDGE", f"{name}: origin")
    c.check(d["definition"] == rule["definition"], f"{name}: definition differs from canon")
    c.check(d["grid"]["arms"] == rule["arms"], f"{name}: arms differ from canon")
    c.check(d["rule"]["name"] == rule["name"], f"{name}: rule name")
    c.check(d["comparators"]["rule"] == rule["comparators"], f"{name}: comparators")
    parse = d["parse"]
    core = [g["token"] for g in parse["core_gaps"]]
    arms = [g["token"] for g in parse["arm_only_gaps"]]
    c.check(all(g in t.GAPS for g in core + arms), f"{name}: unknown gap token")
    c.check(
        parse["verdict"] == ("REFUSED" if core else "SUPPORTED"),
        f"{name}: parse verdict inconsistent with its core gaps",
    )
    c.check(not set(core) & set(arms), f"{name}: a gap is both core and arm-only")
    c.check(bool(d["risk_guard"]["always"]), f"{name}: risk laws missing")
    c.check("armed by the brains" in d["success_keys"]["on_pass"], f"{name}: brain authority")
    c.check(len(d["seeds"]["master_seed_hex"]) == 16, f"{name}: seed")  # noqa: PLR2004


def _check_cards(
    c: Checker,
    canon: Json,
    cards: dict[str, Json],
    drafts: Sequence[Json],
    extra: Json | None,
) -> None:
    card_map: dict[str, Json] = canon["card_map"]
    rules = {r["canonical_id"]: r for r in canon["rules"]}
    drafted = {d["rule"]["canonical_id"]: d["file"] for d in drafts}
    seen: dict[str, str] = {}
    for d in drafts:
        for row in d["cards"]["home"]:
            cid = row["id"]
            c.check(cid not in seen, f"card {cid} is a home card in two drafts")
            seen[cid] = d["file"]
            c.check(
                card_map[cid]["home"] == d["rule"]["canonical_id"],
                f"{d['file']}: {cid} is not homed in this rule",
            )
            c.check(row["test_rule"] == cards[cid].get("test_rule"), f"{cid}: test_rule differs")
        for row in d["cards"]["cited"]:
            cid = row["id"]
            card = cards[cid]
            c.check(row["test_rule"] == card.get("test_rule"), f"{d['file']}: cited {cid} rule")
            c.check(row["pages"] == card["source"].get("pages"), f"{d['file']}: cited {cid} pages")
            home = card_map[cid]["home"]
            owner = drafted.get(home) or (APPENDIX if card["verdict"] == LAB else None)
            c.check(row["hypothesis_row_owner"] == owner, f"{d['file']}: cited {cid} owner")
    expected_home = {cid for cid, m in card_map.items() if m["home"] in drafted}
    c.check(set(seen) == expected_home, "home cards differ from the canon card_map")
    lab = [cid for cid, card in cards.items() if card["verdict"] == LAB]
    c.check(len(lab) == EXPECTED["lab_cards"], f"{len(lab)} Lab cards")
    in_appendix = {row["id"] for row in extra["cards"]} if extra else set()
    for cid in lab:
        home = card_map[cid]["home"]
        if cid in seen:
            c.check(cid not in in_appendix, f"Lab card {cid} is both a home card and NOT_QUEUED")
            continue
        c.check(
            rules[home]["verdict"] in ALLOWED_HOME_VERDICTS_WITHOUT_DRAFT,
            f"Lab card {cid} (home {home}) is carried by no draft",
        )
        c.check(cid in in_appendix, f"Lab card {cid} (home {home}) is not in {APPENDIX}")
    c.check(in_appendix <= set(lab), f"{APPENDIX} holds a card that is not a Lab card")


def _check_appendix(c: Checker, canon: Json, cards: dict[str, Json], extra: Json | None) -> None:
    c.check(extra is not None, f"{APPENDIX} missing or unreadable")
    if extra is None:
        return
    card_map: dict[str, Json] = canon["card_map"]
    rules = {r["canonical_id"]: r for r in canon["rules"]}
    rows = extra["cards"]
    c.check(len(rows) == EXPECTED["appendix"] == extra["count"], f"{APPENDIX}: {len(rows)} rows")
    for row in rows:
        cid = row["id"]
        card = cards[cid]
        home = card_map[cid]["home"]
        c.check(row["test_rule"] == card.get("test_rule"), f"{APPENDIX}: {cid} test_rule")
        c.check(row["pages"] == card["source"].get("pages"), f"{APPENDIX}: {cid} pages")
        c.check(row["warnings"] == card.get("warnings", []), f"{APPENDIX}: {cid} warnings")
        c.check(row["canon_home"] == home, f"{APPENDIX}: {cid} home")
        c.check(row["canon_home_verdict"] == rules[home]["verdict"], f"{APPENDIX}: {cid} verdict")
        c.check(row["queue_status"] == "NOT_QUEUED", f"{APPENDIX}: {cid} queue status")
        c.check(
            row["parse"]["verdict"] in {"SUPPORTED", "REFUSED", "NOT_APPLICABLE"},
            f"{APPENDIX}: {cid} parse verdict",
        )


# --- family protocols (CANON E6), read from the canon independently of the generator --------------


def _family(rule: Json) -> str:
    if rule["canonical_id"].startswith("CIQ-CND-"):
        return "CIQ-CND-07"
    return {"swing-structure": "SS-08", "volume-wyckoff-vsa": "VWV-M02"}.get(
        rule["family"], "CIQ-VAL"
    )


def _sentence(text: str, start: str) -> str:
    """From ``start`` to the first period that is not a decimal point or an abbreviation."""
    found = re.search(re.escape(start) + r"(?:[^.]|\.(?=\d)|\.(?= [a-z]))*\.", text)
    return found.group(0) if found else f"<{start} not found>"


def _cnd_clause(text: str, n: int) -> str:
    found = re.search(rf"\({n}\) (.*?)(?= \({n + 1}\) |$)", text)
    return found.group(1).strip() if found else f"<clause {n} not found>"


def _check_protocol(c: Checker, canon: Json, d: Json) -> None:
    rules = {r["canonical_id"]: r for r in canon["rules"]}
    rule = rules[d["rule"]["canonical_id"]]
    name = d["file"]
    family = _family(rule)
    tf = d["universe_rule"]["timeframes"]
    grid = d["grid"]
    req = d["success_keys"]["family_requirements"]
    c.check(d["test_protocol"]["family"] == family, f"{name}: protocol family")
    c.check(req["family"] == family, f"{name}: family requirements family")
    val03 = rules["CIQ-VAL-03"]["definition"]["rule"]
    c.check(
        d["test_protocol"]["general"]["trial_unit"]["text"]
        == _sentence(val03, "Each rule x variant"),
        f"{name}: general CIQ-VAL-03 trial unit",
    )
    c.check(VWV_ONLY_TIMEFRAME_LINE not in json.dumps(tf), f"{name}: VWV timeframe line")
    conv = d["definition_conventions"]
    c.check(conv["canon_shared_conventions"] == canon["shared"]["conventions"], f"{name}: conv")
    c.check(conv["canon_shared_safety"] == canon["shared"]["safety"], f"{name}: safety")
    if family == "SS-08":
        ss = rules["SS-08"]["definition"]["rule"]
        c.check(tf["family_default"] == _sentence(ss, "Timeframes:"), f"{name}: SS-08 tf")
        c.check("15m" not in tf["family_default"], f"{name}: SS-08 has no 15m")
        own = rule["ledger"].get("trial_rule")
        c.check(grid["trial_rule"] == (own or _sentence(ss, "Ledger:")), f"{name}: SS-08 trial")
        arms = {a["arm"]: a for a in grid["family_arms"]}
        raw_vol = arms.get("RAW versus VOL thresholds", {})
        c.check(raw_vol.get("rule") == _sentence(ss, "Every printed percentage"), f"{name}: RAW")
        days = arms.get("day-count translation", {})
        c.check(days.get("rule") == _sentence(ss, "Day counts:"), f"{name}: day counts")
        c.check(
            req["addendum"]["acceptance_checklist"] == _sentence(ss, "Acceptance checklist:"),
            f"{name}: SS-08 acceptance checklist",
        )
    elif family == "VWV-M02":
        m02 = rules["VWV-M02"]["definition"]
        c.check(tf["family_default"] == m02["timeframes"], f"{name}: VWV-M02 tf")
        tiers = d["universe_rule"]["liquidity_tiers"]
        c.check(
            isinstance(tiers, dict) and tiers.get("tiers") == m02["universe_and_tiers"],
            f"{name}: VWV-M02 T1/T2 tiers",
        )
        c.check("COIN-M" in d["universe_rule"].get("product_groups", ""), f"{name}: groups")
        c.check(grid["trial_rule"] == rule["ledger"]["trial_rule"], f"{name}: VWV trial rule")
        c.check(req["addendum"]["statistics"] == m02["statistics"], f"{name}: VWV statistics")
    elif family == "CIQ-CND-07":
        cnd = rules["CIQ-CND-07"]["definition"]["rule"]
        c.check(tf["family_default"] == _cnd_clause(cnd, 2), f"{name}: CIQ-CND-07 tf")
        c.check(req["addendum"]["clause_5"] == _cnd_clause(cnd, 5), f"{name}: CND n_eff")
        c.check("n_eff >= 300" in req["addendum"]["clause_5"], f"{name}: CND n_eff 300")
        pre = d["queue"]["preconditions"]
        c.check(
            any(p.startswith("PRE-CANARY") and _cnd_clause(cnd, 1) in p for p in pre),
            f"{name}: CIQ-CND-07 (1) canary precondition",
        )
        if d["hypothesis"]["role"] in TRADING_ROLES:
            c.check(d["queue"]["stages"] == [STAGE1, STAGE2], f"{name}: candle Stage 1 + 2")
            c.check(
                any(p.startswith("PRE-STAGE1") and "CIQ-CND-07" in p for p in pre),
                f"{name}: PRE-STAGE1 cites CIQ-CND-07",
            )
    else:
        c.check(tf["family_default"] is None, f"{name}: no family timeframe default")
        c.check(grid["trial_rule"] == _sentence(val03, "Each rule x variant"), f"{name}: trial")


def _check_stage1(c: Checker, canon: Json, cards: dict[str, Json], d: Json) -> None:
    """Re-derive from the canon whether Stage 1 must precede the next stage (no more, no less)."""
    rule_id = d["rule"]["canonical_id"]
    rule = next(r for r in canon["rules"] if r["canonical_id"] == rule_id)
    card_map: dict[str, Json] = canon["card_map"]
    asked = [
        cid
        for cid, m in card_map.items()
        if m["home"] == rule_id
        and cards[cid]["verdict"] == LAB
        and EVENT_STUDY.search(cards[cid].get("test_rule") or "")
    ]
    own = json.dumps(rule["definition"]) + rule["phase"] + json.dumps(rule["comparators"])
    expected = bool(
        asked
        or rule_id.startswith("CIQ-CND-")
        or rule["ledger"].get("proposed_triage", "").startswith("T165")
        or EVENT_STUDY.search(own)
    )
    role = d["hypothesis"]["role"]
    stages = d["queue"]["stages"]
    if role in TRADING_ROLES | SECOND_STAGE_ROLES:
        c.check((STAGE1 in stages) == expected, f"{d['file']}: Stage 1 expected={expected}")
    if asked and role in TRADING_ROLES:
        c.check(STAGE1 in stages, f"{d['file']}: cards {asked} ask for Stage 1")
    if STAGE1 in stages:
        c.check(bool(d["queue"]["stage1_reasons"]), f"{d['file']}: Stage 1 without a reason")


def _check_deflation(c: Checker, canon: Json, d: Json) -> None:
    rules = {r["canonical_id"]: r for r in canon["rules"]}
    rule = rules[d["rule"]["canonical_id"]]
    rows = d["ledger"]["deflation"]
    record = json.dumps(rule, ensure_ascii=False)
    for row in rows:
        c.check(row["quote"] in record, f"{d['file']}: deflation quote not in the canon")
    scopes = " ".join(f"{row['applies_to']} {row['scope']}" for row in rows)
    if rule["family"] == "volume-wyckoff-vsa":
        c.check(
            all("whole VWV ledger" in row["scope"] for row in rows),
            f"{d['file']}: a VWV rule deflates over the whole VWV ledger",
        )
        return
    named = set(
        T_NUMBER.findall(
            f"{rule['ledger'].get('text', '')} {rule['ledger'].get('proposed_triage', '')}"
        )
    )
    missing = sorted(n for n in named if n not in scopes)
    c.check(not missing, f"{d['file']}: ledger numbers {missing} missing from the deflation")


def _check_hypothesis(c: Checker, canon: Json, d: Json) -> None:
    rules = {r["canonical_id"]: r for r in canon["rules"]}
    rule = rules[d["rule"]["canonical_id"]]
    text = d["hypothesis"]["h1"] + " " + d["hypothesis"]["h0"]
    canon_text = json.dumps(
        [rule["definition"], rule["comparators"], rule["arms"]], ensure_ascii=False
    )
    for phrase, pattern in t.HYPOTHESIS_CLAIMS.items():
        if phrase in text:
            c.check(
                re.search(pattern, canon_text) is not None,
                f"{d['file']}: hypothesis claims '{phrase}' that its canon rule does not hold",
            )


def _check_waves(c: Checker, canon: Json, d: Json) -> None:
    q = d["queue"]
    wave = q["wave"]
    if q["companion"]:
        note = canon["lab_order_notes"][1]
        found = re.search(rf"{re.escape(d['rule']['canonical_id'])} in T\d+ \(wave (\d+)\)", note)
        expected = int(found.group(1)) if found else None
        c.check(q.get("runs_with_wave") == expected, f"{d['file']}: runs_with_wave")
        wave = expected
    pre = " ".join(q["preconditions"])
    if wave is not None and wave >= 2:  # noqa: PLR2004 - canon: every later rule beats wave 1
        c.check("PRE-BASELINES" in pre, f"{d['file']}: PRE-BASELINES missing")
    if wave is not None and wave >= 3:  # noqa: PLR2004 - canon E4: trend state chosen in wave 2
        c.check("PRE-TREND-STATE" in pre, f"{d['file']}: PRE-TREND-STATE missing")


def _check_structured(c: Checker, canon: Json, d: Json) -> None:
    grid = d["grid"]["structured"]
    if grid is None:
        return
    rules = {r["canonical_id"]: r for r in canon["rules"]}
    rule = rules[d["rule"]["canonical_id"]]
    record = json.dumps([rule["definition"], rule["arms"]], ensure_ascii=False)
    for quote in grid["quotes"]:
        c.check(
            json.dumps(quote, ensure_ascii=False)[1:-1] in record,
            f"{d['file']}: grid quote {quote!r} not in the canon",
        )
    if d["rule"]["canonical_id"] == "CIQ-MA-01":
        c.check("neutral_band_atr" not in grid, f"{d['file']}: mislabelled neutral band")
        c.check("double_cross_min_separation_atr" in grid, f"{d['file']}: DOUBLE threshold")


def _check_plan_vocab(c: Checker, drafts: Sequence[Json]) -> str:
    try:
        from trader_domain import plan_vocab  # noqa: PLC0415 - optional, uncommitted module
    except ImportError:
        return "plan_vocab: not importable (agreement not checked)"
    codes = {rule.code: kind.value for kind, rule in plan_vocab.KIND_RULES.items()}
    expected = {code: name.split()[0] for code, name in t.TV1_KINDS.items()}
    c.check(codes == expected, "plan_vocab KIND_RULES codes differ from p6_tables.TV1_KINDS")
    frames = {f.value for f in plan_vocab.BarFrame if f.value != "NONE"}
    c.check(frames == TV1_FRAMES, f"plan_vocab BarFrame {sorted(frames)}")
    c.check(max(plan_vocab.WINDOWS_S) == TV1_MAX_WINDOW_S, "plan_vocab WINDOWS_S max")
    for d in drafts:
        c.check("plan_vocab.py now exists" in d["parse"]["basis"], f"{d['file']}: parse basis")
    return f"plan_vocab: {len(codes)} kinds agree with the draft parse tables"


def _check_index(c: Checker, drafts: Sequence[Json]) -> None:
    text = (EXPERIMENTS / "INDEX.md").read_text(encoding="utf-8")
    row = r"^\| (?:\d+ \| )?`((?:\d{3}|C\d)-[A-Z0-9-]+\.json)` \|"
    listed = re.findall(row, text, flags=re.MULTILINE)
    names = [d["file"] for d in drafts]
    c.check(listed == names, "INDEX.md does not list the drafts once each in queue order")


def _check_hashes(c: Checker, knowledge: Path, drafts: Sequence[Json]) -> None:
    names = ["canon.json", "CANON.md", *(f"cards-batch-{b}.json" for b in range(1, 9))]
    actual = {
        f".cache/knowledge/{n}": hashlib.sha256((knowledge / n).read_bytes()).hexdigest()
        for n in names
    }
    for d in drafts:
        c.check(d["provenance"]["inputs_sha256"] == actual, f"{d['file']}: input hashes stale")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--knowledge", type=Path, default=None)
    knowledge = _knowledge(parser.parse_args(argv).knowledge)
    canon: Json = json.loads((knowledge / "canon.json").read_text(encoding="utf-8"))
    canon_md = (knowledge / "CANON.md").read_text(encoding="utf-8")
    cards: dict[str, Json] = {}
    for batch in range(1, 9):
        path = knowledge / f"cards-batch-{batch}.json"
        for card in json.loads(path.read_text(encoding="utf-8")):
            cards[card["id"]] = card
    c = Checker()
    queued, companions = _load_drafts(c)
    extra = _load_appendix(c)
    c.check(len(companions) == EXPECTED["companions"], f"{len(companions)} companion drafts")
    drafts = [*queued, *companions]
    _check_queue(c, canon, canon_md, queued)
    rules = {r["canonical_id"]: r for r in canon["rules"]}
    for d in drafts:
        try:
            _check_rule(c, rules, d)
            _check_protocol(c, canon, d)
            _check_stage1(c, canon, cards, d)
            _check_deflation(c, canon, d)
            _check_hypothesis(c, canon, d)
            _check_waves(c, canon, d)
            _check_structured(c, canon, d)
        except (KeyError, TypeError, AttributeError) as error:
            c.check(False, f"{d.get('file')}: missing or malformed field {error!r}")  # noqa: FBT003
    for d in companions:
        c.check(d["queue"]["companion"] is True and d["queue"]["position"] is None, d["file"])
    try:
        _check_cards(c, canon, cards, drafts, extra)
        _check_appendix(c, canon, cards, extra)
    except (KeyError, TypeError, AttributeError) as error:
        c.check(False, f"cards: missing or malformed field {error!r}")  # noqa: FBT003
    _check_index(c, drafts)
    _check_hashes(c, knowledge, [*drafts, *([extra] if extra else [])])
    vocab = _check_plan_vocab(c, drafts)
    for failure in c.failures:
        sys.stdout.write(f"FAIL {failure}\n")
    sys.stdout.write(
        f"{len(queued)} queued + {len(companions)} companion drafts + "
        f"{len(extra['cards']) if extra else 0} NOT_QUEUED cards; {vocab}; "
        f"{c.passed} checks passed, {len(c.failures)} failed\n"
    )
    return 1 if c.failures else 0


def _load_appendix(c: Checker) -> Json | None:
    path = EXPERIMENTS / APPENDIX
    try:
        doc = loads_strict(path.read_bytes())
    except (OSError, CanonicalJsonError) as error:
        c.check(False, f"{APPENDIX}: {error}")  # noqa: FBT003
        return None
    if not isinstance(doc, dict):
        c.check(False, f"{APPENDIX}: not a JSON object")  # noqa: FBT003
        return None
    body = {k: v for k, v in doc.items() if k != "draft_hash_sha256"}
    c.check(canonical_sha256(body) == doc.get("draft_hash_sha256"), f"{APPENDIX}: hash")
    c.check(doc.get("file") == APPENDIX, f"{APPENDIX}: file field")
    return doc


if __name__ == "__main__":
    raise SystemExit(main())
