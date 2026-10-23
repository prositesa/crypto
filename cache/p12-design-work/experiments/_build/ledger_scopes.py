"""Deflation scopes of the P12-P6 drafts, per arm where the canon ledger text splits a rule.

A rule's binding ledger is ``ledger.proposed_triage`` (CANON E1 alias table). Where the canon
ledger text gives an arm its own ledger, or shares the rule's trials with another ledger, the
scope is written out here per arm with the exact canon words (``quote``), which ``build_drafts``
and ``check_drafts`` both find in the rule's canon record. Every other rule takes the default:
the whole VWV ledger with Benjamini-Hochberg for a VWV rule (VWV-M02 and each VWV rule's own
``ledger.trial_rule``), the union T162 + T165 for a T162 or T165 rule (CANON E2, applied to every
rule of the two ledgers: a superset never loosens), otherwise DSR_family over the proposed ledger.
"""

import json
from collections.abc import Mapping
from typing import Any, Final

Json = dict[str, Any]
UNION: Final = "DSR and PBO over the union T162 + T165 (CANON E2)"
WHOLE_VWV: Final = "DSR, PBO and Benjamini-Hochberg over the whole VWV ledger"

# id -> ((applies_to, scope, quote from the canon rule record), ...)
SCOPES: Final[dict[str, tuple[tuple[str, str, str], ...]]] = {
    "CIQ-MA-01": (
        (
            "every arm except the MUR3-068 breakout filter",
            "DSR_family over T167 (trend and momentum; was TB4-b)",
            "T167 (trend and momentum; was TB4-b)",
        ),
        (
            "the MUR3-068 breakout-filter arm",
            f"{UNION}: the arm counts in L-T162",
            "the MUR3-068 breakout-filter arm counts in L-T162",
        ),
    ),
    "CIQ-VOL-01": (
        ("the Keltner arm", f"{UNION}: the Keltner arm counts in T162", "Keltner in L-T162"),
        (
            "the Bollinger fade and squeeze arms",
            "DSR_family over T110 (compression and bands)",
            "T110 (Bollinger fade, squeeze)",
        ),
        (
            "the STARC arm",
            "an ablation counted in each breakout consumer's ledger",
            "STARC as an ablation in each breakout consumer's ledger",
        ),
    ),
    "SS-21": (
        (
            "every trial (an entry overlay)",
            (
                f"{UNION} for its T162 consumers, and inside T167 (TB4-b, trend and momentum; "
                "CANON E1) for its trend and momentum consumers"
            ),
            "entry overlay inside T162 and TB4-b (trend/momentum)",
        ),
    ),
    "SS-24": (
        (
            "every trial",
            (
                "DSR_family over T069 (mean reversion), the proposed ledger; the canon ledger "
                "text also names T029: the lead decides whether trials shared with T029 are "
                "counted once there"
            ),
            "T029 / T069 (mean-reversion) ledger",
        ),
    ),
    "SS-30": (
        ("every trial, pooled across patterns", UNION, "T165, pooled across patterns"),
        (
            "failed_brk (T029)",
            "a comparator only, not a counted trial of this rule",
            "failed_brk (T029) as comparator",
        ),
    ),
    "SS-49": (
        ("every trial", UNION, "T165; crash-bounce limits from T056/T079"),
        (
            "the crash-bounce limits",
            "limits taken from T056/T079; not a ledger of this rule",
            "crash-bounce limits from T056/T079",
        ),
    ),
    "SS-48": (
        ("every trial", UNION, "T165; risk window T008 (ALREADY PLANNED)"),
        (
            "the risk window",
            "the T008 risk window (ALREADY PLANNED); not a ledger of this rule",
            "risk window T008 (ALREADY PLANNED)",
        ),
    ),
    "SS-12": (
        ("the pattern-specific retests", UNION, "pattern-specific retests in T165"),
        (
            "the generic reclaim and reject setup",
            "the MI reclaim_rej setup ledger (no T number in the canon)",
            "MI reclaim_rej setup ledger",
        ),
    ),
    "SS-14": (
        ("the channel screen", UNION, "T165 (= TB4-a) Tier 3 screen"),
        (
            "the VSA entry-filter use",
            f"{WHOLE_VWV}: BATCH-2/6's VSA T164 was merged into T163 by CANON E1",
            "VSA entry-filter use in T164 (VSA)",
        ),
    ),
    "SS-09": (
        ("the level trials", "DSR_family over T083 (levels)", "T083 (levels; sweep arms in T029)"),
        ("the sweep arms", "DSR_family over T029", "sweep arms in T029"),
    ),
    "SS-20": (
        ("every trial", UNION, "T165 (target module; shared with T163)"),
        (
            "the Wyckoff count variant",
            (
                f"shared with the Wyckoff ledger (BATCH-7 T163 = the VWV ledger by CANON E1): "
                f"{WHOLE_VWV}; one row per trial, counted once"
            ),
            "shared with the Wyckoff ledger (BATCH-7 T163)",
        ),
    ),
    "CIQ-QNT-01": (
        (
            "every menu x regime cell",
            (
                "counted with the passed parent's ledger (DSR >= 0.95, PBO <= 0.20 as the "
                "definition says); filed under T016 (regime ablation)"
            ),
            "L-REGIME (counted with the parent's ledger)",
        ),
    ),
    "DRV-03": (
        (
            "the funding-feature arms",
            "DSR_family over T017 (funding feature)",
            "T017 (funding feature)",
        ),
        ("the basis-feature arms", "DSR_family over T024 (basis feature)", "T024 (basis feature)"),
        (
            "the veto",
            "tested like T007: against a random veto of the same rate",
            "the veto is tested like T007, against a random veto of the same rate",
        ),
    ),
    "DRV-04": (
        ("every trial", "DSR_family over T068 (open interest)", "T068; paired with SS-23/T162"),
        (
            "the paired breakouts",
            f"the SS-23 and T162 breakouts it grades keep their trials in the {UNION}",
            "paired with SS-23/T162 breakouts",
        ),
    ),
    "DRV-05": (
        ("the funding arms", "DSR_family over T017 (funding feature)", "T017 (funding feature)"),
        (
            "the long/short-ratio arms",
            "a DRV sub-ledger (no TRIAGE id yet)",
            "the long/short ratios have no TRIAGE id yet (DRV sub-ledger)",
        ),
    ),
    "SS-10": (
        ("the execution grid", "the T031 execution-grid ledger", "T031 (execution grid)"),
        (
            "the bounce test",
            "DSR_family over the T083/T029 level ledger",
            "bounce test in the T083/T029 ledger",
        ),
    ),
    "SS-11": (
        (
            "the trap-flag features",
            "DSR_family over T029 (MI sweep_rev, failed_brk)",
            "T029 features (MI sweep_rev, failed_brk)",
        ),
        ("the trap policy", "the T031 policy ledger", "T031 policy"),
    ),
}


def _rule_record_text(rule: Mapping[str, Any]) -> str:
    return json.dumps(rule, ensure_ascii=False)


def deflation(rule: Mapping[str, Any]) -> list[Json]:
    """The deflation scopes of a rule, per arm where the canon splits it."""
    rule_id = str(rule["canonical_id"])
    ledger = rule["ledger"]
    triage = str(ledger.get("proposed_triage", ""))
    rows = SCOPES.get(rule_id)
    if rows is not None:
        record = _rule_record_text(rule)
        out = []
        for applies_to, scope, quote in rows:
            if quote not in record:
                raise SystemExit(f"{rule_id}: ledger quote {quote!r} is not in the canon record")
            out.append(
                {
                    "applies_to": applies_to,
                    "scope": scope,
                    "source": f"canon {rule_id} ledger",
                    "quote": quote,
                }
            )
        return out
    if rule["family"] == "volume-wyckoff-vsa":
        return [
            {
                "applies_to": "every trial",
                "scope": f"{WHOLE_VWV}; sub-ledger: {ledger.get('text', '')}",
                "source": f"canon {rule_id} ledger.trial_rule and VWV-M02 statistics",
                "quote": "deflated Sharpe, PBO and Benjamini-Hochberg run over the whole VWV "
                "ledger",
            }
        ]
    if triage.startswith(("T162", "T165")):
        return [
            {
                "applies_to": "every trial",
                "scope": UNION,
                "source": f"canon {rule_id} ledger.proposed_triage '{triage}'; CANON E2",
                "quote": triage,
            }
        ]
    return [
        {
            "applies_to": "every trial",
            "scope": f"DSR_family over {triage or 'its consumer ledger'}",
            "source": f"canon {rule_id} ledger.proposed_triage",
            "quote": triage,
        }
    ]
