"""The not-queued Lab cards appendix of the P12-P6 drafts (data only).

P12 6.0 P6 and BT8 speak of "the 211 card test rules". The canon gives 8 STRATEGY-LAB CANDIDATE
cards a home whose verdict is ADOPT or ALREADY PLANNED without a Lab row of its own, so no queued
draft carries them as home cards. This appendix carries each of them verbatim (test_rule, pages,
warnings) with its canonical home, the home's verdict and ledger, the drafts that cite it, and a
draft parse status, under queue status NOT_QUEUED: traceable, never queued twice. (W6-S15, the
ninth such card, is carried by companion ``C1-VWV-E01.json``.)
"""

from collections.abc import Mapping, Sequence
from typing import Any, Final

Json = dict[str, Any]
FILE: Final = "A1-NOT-QUEUED-LAB-CARDS.json"
SCHEMA: Final = "p12.lab_card_appendix_draft/1"
LAB: Final = "STRATEGY-LAB CANDIDATE"
NOT_QUEUED_HOMES: Final = frozenset({"ADOPT", "ALREADY PLANNED"})
REASON: Final[dict[str, str]] = {
    "ADOPT": "an ADOPT home makes the card a measurement, filter or protocol row tested inside "
    "that home's harness, never a trade by itself; its trials, if run, count where the home's "
    "canon ledger text puts them (canon_home_ledger_text)",
    "ALREADY PLANNED": "an ALREADY PLANNED home keeps the card in that rule's existing plan; its "
    "trials, if run, count where the home's canon ledger text puts them (canon_home_ledger_text)",
}

# Draft parse of each card's own test (the same reading as p6_tables.NEEDS):
# id -> (TV v1 kinds used, core gaps, arm-only gaps, note), or None for a harness test.
CardNeeds = tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], str] | None
PB: Final = ("SWING_PIVOT", "PATTERN_EVENT", "BREAK_STATE")
CARD_NEEDS: Final[dict[str, CardNeeds]] = {
    "W6-F04": (
        ("S4",),
        ("SWING_PIVOT", "MOVING_AVERAGE"),
        ("VSA_EVENT",),
        (
            "variants run inside the VWV-W05, S02 and S03 event studies; the new-ground windows "
            "N_f in {100, 500} need an N-bar extreme with a lookback (S5 DONCHIAN_BREAK has no "
            "lookback field in plan_vocab)"
        ),
    ),
    "WYK-G02": (
        (),
        ("VSA_EVENT", "BARS_SINCE", "CROSS_LINEAGE_VETO"),
        (),
        "a warning gate that blocks other entries after a preliminary stop or climax",
    ),
    "B7P3-09": None,
    "B8-R08": (
        ("P1",),
        (*PB, "LEVEL_REGISTRY", "BARS_SINCE", "MULTI_STATE_PLAN"),
        (),
        (
            "move away, return within 30 bars, then a confirming close: more stages than ARM then "
            "TRIGGER"
        ),
    ),
    "B8-P03-88": (
        (),
        PB,
        (),
        (
            "the time exits map to the TIME_STOP exit; the entries they are tested on are pattern "
            "breakouts (B8-R06) and carry the pattern gaps"
        ),
    ),
    "B8P02-29": (
        (),
        ("SWING_PIVOT",),
        (),
        (
            "the 1.5 x mean range floor is a stop resolved at fire by a code rule (P10 6.6); the "
            "trail below each new confirmed pivot low needs the pivots"
        ),
    ),
    "B8-P01-014": (
        ("S10",),
        PB,
        ("N_BAR_RETURN", "BARS_SINCE"),
        "S10 BREADTH semantics (universe-wide or an underlyingSubType basket) are unverified",
    ),
    "B8P10-62": (
        (),
        ("N_BAR_RETURN",),
        (),
        (
            "the return relative to BTC over N in {5, 10, 20} bars exceeds the P3 window on 1h and "
            "above; the INVALIDATION exit itself exists"
        ),
    ),
}


def appendix_rows(
    rules: Mapping[str, Json],
    cards: Mapping[str, tuple[int, int, Json]],
    card_map: Mapping[str, Json],
    drafted_files: Mapping[str, str],
    parse: Any,  # noqa: ANN401 - build_drafts._parse_needs, passed in to keep one parser
) -> list[Json]:
    """One row per LAB card whose home is ADOPT or ALREADY PLANNED and has no draft."""
    rows = []
    for cid, (batch, _, card) in cards.items():
        if card["verdict"] != LAB:
            continue
        home = card_map[cid]["home"]
        if home in drafted_files:
            continue
        home_rule = rules[home]
        verdict = home_rule["verdict"]
        if verdict not in NOT_QUEUED_HOMES:
            raise SystemExit(f"Lab card {cid}: home {home} has verdict {verdict} and no draft")
        if cid not in CARD_NEEDS:
            raise SystemExit(f"Lab card {cid}: no draft parse reading in appendix.CARD_NEEDS")
        source = card["source"]
        cited = list(card_map[cid]["also_cited_in"])
        rows.append(
            {
                "id": cid,
                "batch": batch,
                "title": card["title"],
                "kind": card["kind"],
                "batch_verdict": card["verdict"],
                "evidence": card["evidence_quality"],
                "document": source.get("document"),
                "pages": source.get("pages"),
                "summary_en": card.get("summary_en"),
                "warnings": card.get("warnings", []),
                "test_rule": card.get("test_rule"),
                "canon_home": home,
                "canon_home_name": home_rule["name"],
                "canon_home_verdict": verdict,
                "canon_home_ledger": home_rule["ledger"].get("proposed_triage"),
                "canon_home_ledger_text": home_rule["ledger"].get("text"),
                "also_cited_in": cited,
                "cited_by_drafts": [drafted_files[r] for r in cited if r in drafted_files],
                "moved_by": card_map[cid]["moved_by"],
                "queue_status": "NOT_QUEUED",
                "reason": REASON[verdict],
                "parse": parse(CARD_NEEDS[cid]),
            }
        )
    return rows


def build(rows: Sequence[Json], hashes: Mapping[str, str], drafted: str, task: str) -> Json:
    """The appendix document (the caller adds the hash)."""
    return {
        "schema": SCHEMA,
        "file": FILE,
        "status": "DRAFT, data only; every row NOT_QUEUED",
        "drafted": drafted,
        "task": task,
        "purpose": "the STRATEGY-LAB CANDIDATE cards whose canonical home is ADOPT or ALREADY "
        "PLANNED without a Lab row of its own, carried verbatim so that all 211 card test rules "
        "are traceable with a parse status (P12 6.0 P6, BT8, BT16 item 8) and none is queued "
        "twice; W6-S15 is carried by companion C1-VWV-E01.json",
        "count": len(rows),
        "cards": list(rows),
        "provenance": {
            "inputs_sha256": {f".cache/knowledge/{k}": v for k, v in hashes.items()},
            "generator": ".cache/p12-design-work/experiments/_build/build_drafts.py (appendix.py)",
        },
    }
