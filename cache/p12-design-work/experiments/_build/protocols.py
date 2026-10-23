"""Layered test protocols of the P12-P6 drafts: the general CIQ-VAL rules and the family addenda.

CANON E6: "Validation rules stay layered: CIQ-VAL-01..12 are general; SS-08, VWV-M02 and
CIQ-CND-07 are family addenda." Every clause this module returns is copied verbatim from
``canon.json``; a clause the canon no longer holds stops the build (``SystemExit``), so a canon
change can never pass silently. The family of a rule decides its addendum: swing-structure rules
take SS-08, volume-wyckoff-vsa rules take VWV-M02, the candle rules (``CIQ-CND-*``) take
CIQ-CND-07, and every other rule takes the general protocol alone.
"""

import re
from collections.abc import Mapping
from typing import Any, Final

Json = dict[str, Any]

SS: Final = "SS-08"
VWV: Final = "VWV-M02"
CND: Final = "CIQ-CND-07"
GENERAL: Final = "CIQ-VAL"
FAMILY_OF: Final[dict[str, str]] = {
    "swing-structure": SS,
    "volume-wyckoff-vsa": VWV,
}
CANDLE_PREFIX: Final = "CIQ-CND-"
SENTENCE_END: Final = re.compile(r"(?<=\.) (?=[A-Z])")
NUMBERED: Final = re.compile(r"\((\d)\) ")
INHERITED: Final = "[inherited"
TF_TOKEN: Final = re.compile(
    r"(?<![\w.])(1m|5m|15m|30m|1h|2h|4h|6h|8h|12h|1d|3d|1w|1M|daily|weekly|monthly)(?!\w)"
)
PERCENT: Final = re.compile(r"\d+(?:\.\d+)?\s?%")
DAY_COUNT: Final = re.compile(
    r"\b\d+(?:\s?[-/]\s?\d+)?\s(?:calendar\s|trading\s)?(?:days?|weeks?)\b"
)
PRECEDENCE: Final = (
    "the rule's own definition, arms and ledger trial_rule > its family addendum (SS-08, VWV-M02 "
    "or CIQ-CND-07) > the general protocol (CIQ-VAL-01..09) > the P12 4.5 Lab defaults; a "
    "promo.lab.* key is never loosened by any of them (class H, P12 S7)"
)
SS_CLAUSES: Final[dict[str, str]] = {
    "timeframes": "Timeframes:",
    "raw_vol": "Every printed percentage",
    "dollar_offsets": "Dollar offsets",
    "day_counts": "Day counts:",
    "universe_fills_costs": "Universe, fills, costs",
    "inference": "Inference:",
    "trial_unit": "Ledger:",
    "stage1": "Stage 1:",
    "stage2": "Stage 2:",
    "acceptance_checklist": "Acceptance checklist:",
}
VWV_METHOD_FIELDS: Final = (
    "data",
    "universe_and_tiers",
    "timeframes",
    "splits_and_holdout",
    "parameter_discipline",
    "denominator_and_reports",
)
VWV_PASS_FIELDS: Final = (
    "statistics",
    "baselines",
    "base_rates_and_nulls",
    "robustness",
    "promotion",
)
CND_METHOD_CLAUSES: Final = (1, 2, 3, 4, 6)
CND_PASS_CLAUSES: Final = (5, 7, 8)
GENERAL_CLAUSES: Final[dict[str, tuple[str, str]]] = {
    "trial_unit": ("CIQ-VAL-03", "Each rule x variant"),
    "defaults_first_and_cap": ("CIQ-VAL-03", "Defaults run first"),
    "ledger_statistics": ("CIQ-VAL-03", "Gate statistics over the whole ledger"),
    "stage2_budget": ("CIQ-VAL-03", "Stage-2 budget"),
    "combining": ("CIQ-VAL-03", "Combining indicators multiplies trials"),
    "walk_forward": ("CIQ-VAL-04", "Rolling walk-forward"),
    "floors": ("CIQ-VAL-05", "Gate floors"),
    "below_floor": ("CIQ-VAL-05", "Below a floor"),
    "inference": ("CIQ-VAL-05", "Inference uses"),
    "scope_of_pass": ("CIQ-VAL-08", "A rule is used only in the families and timeframes"),
}
GENERAL_REPORT_ROWS: Final = (
    "CIQ-VAL-07 (ADOPT): every Stage-2 report shows its rows (1)-(11): profit concentration, "
    "plateau, sub-periods, cross-symbol, bar-boundary anchors, regime split with BTC-beta-adjusted "
    "and equal-weight excess returns, long and short apart, the full denominator, capture ratio, "
    "objectivity, R accounting (summary of the canon text; the canon rule is the authority)"
)
PAPER_CLAUSE_NOTE: Final = (
    "A canon 'then PAPER' or 'PAPER for at least ...' step is read under P12 AMENDMENT 1: paper "
    "and shadow run in parallel as comparison data, never as a gate in front of GO LIVE; the M§77 "
    "GO LIVE confirmation is unchanged (see success_keys.canon_gate_superseded_part)."
)
RELATION_TO_PROMO_LAB: Final = (
    "The family floors are registered success criteria on top of the promo.lab.* keys; where both "
    "set a floor the stricter one applies; neither ever loosens a class H key (P12 BT13, S7)."
)
# Stop buffers the canon defines outside shared.conventions (quoted; the build finds each quote in
# its rule's definition.rule).
RX02_BUFFER: Final = (
    "buf = max(0.1 x ATR14, 2 ticks, spread) (arm: 0.2 x ATR14 + max(1 tick, spread))"
)
CND00_BUFFER: Final = "buf = max(2 ticks, 0.2 ATRr)"
CONVENTIONS_SCOPE: Final[dict[str, str]] = {
    VWV: (
        "INHERITED: canon shared.conventions are the VWV family conventions, written into each "
        "VWV rule (CANON.md overview: the VWV rules take their inputs, units and guard from the "
        "family conventions); a VWV definition's 'buffer' is stop_buffer and its stop-entry "
        "offset is stop_entry_delta."
    ),
    SS: (
        "REFERENCE: canon shared.conventions are written from the VWV family (they cite VWV-M01, "
        "VWV-P01 and VWV-G01). For this family the family_overrides win: SS-08 timeframes, and "
        "the RX-02 structural-stop buffer (the same value as stop_buffer). rr_min is owned by "
        "risk-execution (canon text: WYK-G04); the grammar line is CANON E13 and brains_role "
        "restates CIQ-VAL-10, both canon-wide. stop_entry_delta applies only where a rule names "
        "a stop-entry without its own offset (lead to confirm)."
    ),
    CND: (
        "REFERENCE: canon shared.conventions are written from the VWV family (they cite VWV-M01, "
        "VWV-P01 and VWV-G01). For candle rules the family_overrides win: CIQ-CND-07 timeframes "
        "and the CIQ-CND-00 buf in every 'buf' of a candle definition. rr_min is owned by "
        "risk-execution (canon text: WYK-G04); the grammar line is CANON E13 and brains_role "
        "restates CIQ-VAL-10, both canon-wide. stop_entry_delta applies only where a rule names "
        "a stop-entry without its own offset (lead to confirm)."
    ),
    GENERAL: (
        "REFERENCE: canon shared.conventions are written from the VWV family (they cite VWV-M01, "
        "VWV-P01 and VWV-G01). For this family the timeframes line does not apply (no family "
        "addendum; see universe_rule.timeframes) and a structural-stop buffer is the RX-02 one "
        "(the same value as stop_buffer). rr_min is owned by risk-execution (canon text: "
        "WYK-G04); the grammar line is CANON E13 and brains_role restates CIQ-VAL-10, both "
        "canon-wide. stop_entry_delta applies only where a rule names a stop-entry without its "
        "own offset (lead to confirm)."
    ),
}
SAFETY_NOTE: Final = (
    "shared.safety is canon-wide. Its PAPER step is read under P12 AMENDMENT 1 (paper and shadow "
    "in parallel, never a gate in front of GO LIVE); see success_keys.canon_gate_superseded_part."
)


def family_key(rule: Mapping[str, Any]) -> str:
    """SS-08, VWV-M02, CIQ-CND-07 or CIQ-VAL (general only) for a canonical rule."""
    if str(rule["canonical_id"]).startswith(CANDLE_PREFIX):
        return CND
    return FAMILY_OF.get(str(rule["family"]), GENERAL)


def sentences(text: str) -> list[str]:
    """Split canon prose at '. ' followed by a capital letter (the canon's sentence style)."""
    return SENTENCE_END.split(text)


def clause(text: str, prefix: str, owner: str) -> str:
    """The one sentence of ``text`` that starts with ``prefix``; stop the build otherwise."""
    found = [s for s in sentences(text) if s.startswith(prefix)]
    if len(found) != 1:
        raise SystemExit(f"{owner}: clause {prefix!r} found {len(found)} times in the canon")
    return found[0]


def numbered(text: str, owner: str) -> dict[int, str]:
    """The '(n) ...' clauses of a canon rule text, by number."""
    parts = NUMBERED.split(text)
    out = {int(n): body.strip() for n, body in zip(parts[1::2], parts[2::2], strict=True)}
    if sorted(out) != list(range(1, len(out) + 1)):
        raise SystemExit(f"{owner}: numbered clauses are not 1..n")
    return out


class Protocols:
    """The canon protocol rules read once; every getter returns verbatim canon text."""

    def __init__(self, canon: Mapping[str, Any]) -> None:
        self.rules: dict[str, Json] = {r["canonical_id"]: r for r in canon["rules"]}
        for rule_id in (SS, VWV, CND, "CIQ-VAL-03", "CIQ-VAL-04", "CIQ-VAL-05", "CIQ-VAL-08"):
            verdict = self.rules[rule_id]["verdict"]
            if verdict not in {"ADOPT", "ALREADY PLANNED"}:
                raise SystemExit(f"{rule_id}: protocol rule has verdict {verdict}")
        e6 = next(c for c in canon["conflicts"] if c["id"] == "E6")
        self.layering = clause(e6["resolution"], "Validation rules stay layered", "CANON E6")
        ss_text = self._rule_text(SS)
        self.ss = {key: clause(ss_text, prefix, SS) for key, prefix in SS_CLAUSES.items()}
        self.vwv: Json = dict(self.rules[VWV]["definition"])
        self.cnd = numbered(self._rule_text(CND), CND)
        self.general = {
            key: clause(self._rule_text(owner), prefix, owner)
            for key, (owner, prefix) in GENERAL_CLAUSES.items()
        }

    def _rule_text(self, rule_id: str) -> str:
        return str(self.rules[rule_id]["definition"]["rule"])

    def _source(self, rule_id: str) -> str:
        rule = self.rules[rule_id]
        return f"{rule_id} {rule['name']} ({rule['verdict']}; canon.json definition)"

    # --- the general protocol (every draft) ------------------------------------------------------

    def general_block(self) -> Json:
        return {
            "source": "CIQ-VAL-01..09 (general; frozen with defaults before wave 1, CANON.md "
            "testing order first note)",
            **{
                key: {"owner": GENERAL_CLAUSES[key][0], "text": text}
                for key, text in self.general.items()
            },
            "report_rows": GENERAL_REPORT_ROWS,
        }

    # --- the family addendum ---------------------------------------------------------------------

    def family_block(self, key: str) -> Json | None:
        if key == SS:
            return {
                "source": self._source(SS),
                "applies": "canon SS-08 ledger.text: " + str(self.rules[SS]["ledger"]["text"]),
                **{k: self.ss[k] for k in SS_CLAUSES if k != "acceptance_checklist"},
            }
        if key == VWV:
            return {
                "source": self._source(VWV),
                "applies": "every VWV rule (canon VWV-M02 phase: "
                f"'{self.rules[VWV]['phase']}'; ledger note: "
                f"'{self.rules[VWV]['ledger']['note']}')",
                **{k: self.vwv[k] for k in VWV_METHOD_FIELDS},
                "trial_rule": self.rules[VWV]["ledger"]["trial_rule"],
            }
        if key == CND:
            return {
                "source": self._source(CND),
                "applies": "every candle rule CIQ-CND-* (canon CIQ-CND-07: 'each family x "
                "timeframe is a separate hypothesis')",
                **{f"clause_{n}": self.cnd[n] for n in CND_METHOD_CLAUSES},
            }
        return None

    def test_protocol(self, rule: Mapping[str, Any]) -> Json:
        key = family_key(rule)
        return {
            "layering": f"CANON E6: {self.layering}",
            "family": key,
            "general": self.general_block(),
            "family_addendum": self.family_block(key),
            "precedence": PRECEDENCE,
        }

    # --- pieces the other draft sections read ----------------------------------------------------

    def timeframes(self, rule: Mapping[str, Any], *, standalone: bool) -> Json:
        """Family default and the rule's own tokens; ``standalone`` False = it rides consumers."""
        key = family_key(rule)
        named = timeframe_tokens(rule)
        if key == SS:
            default: str | None = self.ss["timeframes"]
        elif key == VWV:
            default = str(self.vwv["timeframes"])
        elif key == CND:
            default = self.cnd[2]
        else:
            default = None
        out: Json = {
            "family_default": default,
            "source": f"{key} (family addendum, CANON E6)"
            if default
            else (
                "no family addendum names timeframes for this family (CANON E6); the general "
                "CIQ-VAL-04 walk-forward is declared on 4h and 1d with shorter windows on 1h and "
                "15m"
            ),
            "named_in_rule": named,
            "rule": "timeframes named in the rule's own definition or arms win over the family "
            "default; the canon shared.conventions timeframes line is the VWV family line and is "
            "not applied to other families",
            "named_scan": "engineer's scan of the definition and arms for timeframe tokens "
            "(includes data granularities such as 1m path data)",
        }
        if default is None and not named:
            out["status"] = (
                "OPEN: neither the rule nor a family addendum names a timeframe; the lead sets it "
                "before registration"
                if standalone
                else "CONSUMERS: a gate, size factor, exit, overlay or feature runs on the "
                "timeframes of the consumer or parent rules it is tested on"
            )
        return out

    def trial_rule(self, rule: Mapping[str, Any]) -> tuple[str, str]:
        own = rule["ledger"].get("trial_rule")
        key = family_key(rule)
        if own:
            return str(own), f"canon {rule['canonical_id']} ledger.trial_rule"
        if key == SS:
            return self.ss["trial_unit"], "SS-08 (family addendum): the structure-family trial unit"
        if key == CND:
            return (
                self.general["trial_unit"],
                (
                    "CIQ-VAL-03 (general); CIQ-CND-07 (2): each family x timeframe is a separate "
                    "hypothesis"
                ),
            )
        return self.general["trial_unit"], "CIQ-VAL-03 (general protocol)"

    def family_arms(self, rule: Mapping[str, Any]) -> list[Json]:
        key = family_key(rule)
        if key == SS:
            pct = percent_tokens(rule)
            days = day_count_tokens(rule)
            return [
                {
                    "arm": "RAW versus VOL thresholds",
                    "source": "SS-08 (family addendum)",
                    "rule": self.ss["raw_vol"],
                    "printed_percentages_found": pct,
                    "status": "counted arm: RAW and VOL for each printed percentage"
                    if pct
                    else "no printed percentage found by the engineer's scan: one arm "
                    "(the registry re-checks)",
                },
                {
                    "arm": "day-count translation",
                    "source": "SS-08 (family addendum)",
                    "rule": self.ss["day_counts"],
                    "day_counts_found": days,
                    "status": "counted arms: calendar-day primary, 5/7 bar count, trading days "
                    "x1.4 with the literal count"
                    if days
                    else "no day or week count found by the engineer's scan: no translation arm",
                },
            ]
        if key == CND:
            return [
                {
                    "arm": "reference pattern definitions",
                    "source": "CIQ-CND-07 (6)",
                    "rule": self.cnd[6],
                    "status": "reference arms of every candle family",
                }
            ]
        return []

    def stage2_budget(self, rule: Mapping[str, Any]) -> str:
        if family_key(rule) == SS:
            return self.ss["stage2"]
        return self.general["stage2_budget"]

    def family_requirements(self, rule: Mapping[str, Any]) -> Json:
        key = family_key(rule)
        general = {
            "floors": self.general["floors"],
            "below_floor": self.general["below_floor"],
            "scope_of_pass": self.general["scope_of_pass"],
        }
        out: Json = {"family": key, "general": general}
        if key == SS:
            out["addendum"] = {
                "source": self._source(SS),
                "acceptance_checklist": self.ss["acceptance_checklist"],
                "stage2_budget": self.ss["stage2"],
                "inference": self.ss["inference"],
            }
        elif key == VWV:
            out["addendum"] = {
                "source": self._source(VWV),
                **{k: self.vwv[k] for k in VWV_PASS_FIELDS},
                "paper_clause": PAPER_CLAUSE_NOTE,
            }
        elif key == CND:
            out["addendum"] = {
                "source": self._source(CND),
                **{f"clause_{n}": self.cnd[n] for n in CND_PASS_CLAUSES},
                "paper_clause": PAPER_CLAUSE_NOTE,
            }
        out["relation_to_promo_lab"] = RELATION_TO_PROMO_LAB
        return out

    def candle_preconditions(self) -> list[str]:
        return [f"PRE-CANARY (CIQ-CND-07 (1)): {self.cnd[1]}"]

    def conventions(self, shared: Mapping[str, Any], rule: Mapping[str, Any]) -> Json:
        """canon shared.conventions and shared.safety with the family's scope and overrides."""
        key = family_key(rule)
        overrides: Json = {}
        if key == SS:
            overrides["timeframes"] = {"text": self.ss["timeframes"], "source": "SS-08"}
        elif key == CND:
            overrides["timeframes"] = {"text": self.cnd[2], "source": "CIQ-CND-07 (2)"}
            overrides["stop_buffer"] = {
                "text": self._quoted("CIQ-CND-00", CND00_BUFFER),
                "source": "CIQ-CND-00 (ADOPT): the buf of every candle definition",
            }
        elif key == VWV:
            overrides["timeframes"] = {
                "text": str(self.vwv["timeframes"]),
                "source": "VWV-M02 (the same order; adds the bar-anchor rebuilds)",
            }
        else:
            overrides["timeframes"] = {
                "text": None,
                "source": "no family addendum names timeframes; see universe_rule.timeframes",
            }
        if key in {SS, GENERAL}:
            overrides["stop_buffer"] = {
                "text": self._quoted("RX-02", RX02_BUFFER),
                "source": "RX-02 (ALREADY PLANNED): the structural stop; the same value as "
                "shared.conventions.stop_buffer",
            }
        return {
            "canon_shared_conventions": dict(shared["conventions"]),
            "canon_shared_safety": shared["safety"],
            "scope": CONVENTIONS_SCOPE[key],
            "family_overrides": overrides,
            "safety_note": SAFETY_NOTE,
        }

    def _quoted(self, rule_id: str, quote: str) -> str:
        if quote not in self._rule_text(rule_id):
            raise SystemExit(f"{rule_id}: {quote!r} is not in its canon definition.rule")
        return quote


# --- scans of a rule's own text (reported as found, never used to change a canon value) --------


def _rule_strings(rule: Mapping[str, Any]) -> list[str]:
    out = [
        str(v)
        for v in rule["definition"].values()
        if isinstance(v, str) and not v.startswith(INHERITED)
    ]
    out += [str(a.get("setting", "")) for a in rule["arms"]]
    out += [str(a.get("arm", "")) for a in rule["arms"]]
    return out


def _unique(pattern: re.Pattern[str], texts: list[str]) -> list[str]:
    seen: list[str] = []
    for text in texts:
        for match in pattern.finditer(text):
            token = match.group(0)
            if token not in seen:
                seen.append(token)
    return seen


def timeframe_tokens(rule: Mapping[str, Any]) -> list[str]:
    """Timeframe tokens named in the rule's own definition and arms, in first-seen order."""
    return _unique(TF_TOKEN, _rule_strings(rule))


def percent_tokens(rule: Mapping[str, Any]) -> list[str]:
    """Printed percentages in the rule's own definition and arms (SS-08 RAW/VOL scope)."""
    return _unique(PERCENT, _rule_strings(rule))


def day_count_tokens(rule: Mapping[str, Any]) -> list[str]:
    """Day and week counts in the rule's own definition and arms (SS-08 day-count scope)."""
    return _unique(DAY_COUNT, _rule_strings(rule))
