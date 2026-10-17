"""Scratch (P4-R6): append property part three to the property file (docstring, imports, body)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TARGET = ROOT / "tests" / "unit" / "risk" / "test_risk_math_properties.py"
BODY = Path(__file__).with_name("props_part3_body.py").read_text(encoding="utf-8")

EDITS = [
    (
        "  sum of ``min(|N| s, |N| / L) + fees`` (ISOLATED) and ``|N| s + fees`` (CROSSED), each "
        "rounded up.\n\nOracles are",
        "  sum of ``min(|N| s, |N| / L) + fees`` (ISOLATED) and ``|N| s + fees`` (CROSSED), each "
        "rounded up.\n\n"
        "Part three, task R6 (sizing):\n\n"
        "* KS-07: the brakes only reduce: the effective risk fraction is ``min(request, Kelly cap,"
        " per-trade\n  cap)`` times the product of multipliers in [0, 1], cut down to 1E-12, then"
        " at most the re-entry\n  cap; it is never above any of its caps.\n"
        "* VT-02/03: the volatility brake is ``clamp(sigma_ref / sigma_now, floor, 1)`` and never"
        " rises when\n  ``sigma_now`` does; the drawdown brake is the plan's line from 1 to its"
        " floor and never rises\n  with the drawdown.\n"
        "* LQ-03/LQ-05: the chosen leverage is the smallest integer that fits the margin budget"
        " and the\n  stress share when one exists below the caps, and leverage never enlarges the"
        " notional.\n"
        "* KL (M§26, M§44): one more closed loss never raises the Kelly cap of the evidence ladder,"
        " the\n  plan's LIVE counterexample included.\n\nOracles are",
    ),
    (
        "from tests.unit.risk.stats_support import ceil_quantum, oracle_components, oracle_cvar\n"
        "from tests.unit.risk.support import make_method\n",
        "from tests.unit.risk.input_support import make_outcome\n"
        "from tests.unit.risk.stats_support import ceil_quantum, oracle_components, oracle_cvar\n"
        "from tests.unit.risk.support import CREATED_UTC_NS, make_limits, make_method\n",
    ),
    (
        "from trader_domain.risk_inputs import BracketBasis, BracketTable\n",
        "from trader_domain.clock import NS_PER_S\n"
        "from trader_domain.contract_family import ContractVenue\n"
        "from trader_domain.risk_inputs import (\n    BracketBasis,\n    BracketSource,\n"
        "    BracketTable,\n    BracketTier,\n    TradeOutcome,\n)\n",
    ),
    (
        "from trader_domain.venue_liquidation import VenueMarginTerms\n",
        "from trader_domain.risk_sizing import (\n    LeverageCase,\n    choose_leverage,\n"
        "    drawdown_multiplier,\n    effective_risk_fraction,\n    kelly_cap,\n"
        "    kelly_start,\n    kelly_terms,\n    vol_multiplier,\n)\n"
        "from trader_domain.venue_liquidation import VenueMarginTerms\n",
    ),
]

text = TARGET.read_text(encoding="utf-8")
if "Part three (task R6)" in text:
    raise SystemExit("already appended")
for old, new in EDITS:
    if text.count(old) != 1:
        raise SystemExit(f"anchor not unique: {old[:60]!r}")
    text = text.replace(old, new)
TARGET.write_text(text.rstrip("\n") + "\n" + BODY, encoding="utf-8")
print("appended")
