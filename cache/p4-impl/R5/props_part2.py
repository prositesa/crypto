"""Scratch (P4-R5): append part two to the property file (run once)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
p = ROOT / "tests/unit/risk/test_risk_math_properties.py"
s = p.read_text(encoding="utf-8")
assert "Part two, task R5" not in s
old_doc_end = '''Oracles are ``fractions.Fraction`` (``money_support``) and never call the engine. Tables and
positions are built by construction, nothing is filtered; edges are ``@example`` cases.
"""'''
new_doc_end = '''Part two, task R5 (statistics):

* CV-01: the FHS CVaR is the mean of the ``ceil(W (1 - alpha))`` worst losses (ties by the earlier
  day), rounded up once; the Euler components add up to it within one quantum per coin.
* CV-07: ``cvar_used`` is positively homogeneous (scaling the book scales it, up to rounding).
* CV-02: ``max_add_under_cvar`` returns a quantity that fits the budget while one more step does
  not (or the upper bound), against an oracle of the CVaR the plan defines.
* CR-01: the clusters are the connected components of the graph ``rho >= threshold``, whatever
  order the pairs come in.
* ``quantize_ratio`` is the exact float rounded half even to 1E-12; the stress loss of a book is the
  sum of ``min(|N| s, |N| / L) + fees`` (ISOLATED) and ``|N| s + fees`` (CROSSED), each rounded up.

Oracles are ``fractions.Fraction`` (``money_support``, ``stats_support``) and never call the engine.
Tables, positions and scenario sets are built by construction, nothing is filtered; edges are
``@example`` cases.
"""'''
assert old_doc_end in s
s = s.replace(old_doc_end, new_doc_end)
s = s.replace(
    "from tests.unit.risk.money_support import (",
    "from tests.unit.risk.stats_support import ceil_quantum, oracle_components, oracle_cvar\n"
    "from tests.unit.risk.support import make_method\n"
    "from tests.unit.risk.money_support import (",
    1,
)
s = s.replace(
    "from trader_domain.exchange_models import PositionDirection\n",
    "from trader_domain.exchange_models import MarginType, PositionDirection\n",
)
s = s.replace(
    "from trader_domain.venue_liquidation import VenueMarginTerms\n",
    """from trader_domain.risk_stats import (
    RATIO_QUANTUM,
    CorrelationMatrix,
    CvarCandidate,
    CvarModel,
    ScenarioSet,
    StressPosition,
    clusters,
    cvar_used,
    max_add_under_cvar,
    portfolio_cvar,
    quantize_ratio,
    stress_loss,
)
from trader_domain.venue_liquidation import VenueMarginTerms
""",
)
s += (ROOT / ".cache/p4-impl/R5/props_part2_body.py").read_text(encoding="utf-8")
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
