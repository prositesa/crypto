"""Monte Carlo sizes of the LE1 seeded worlds, chosen by the loaded Hypothesis profile.

PLAN LE1 Tests: the gate runs 400 repetitions (Siegmund within 20 percent, the EB null
false-cross rate at most 0.08); the thorough exit runs 4,000 (7 percent, 0.06). PLAN sections 14
and 18 size the gate from the measured per-update Decimal cost, at most about 50,000 kernel
updates per leg, and send larger Monte Carlo runs to the thorough exit. Measured on the laptop
(evidence LE-0-extract): one EB update costs about 100 us, so 400 null streams watched for 500
observations took 49 s of one Windows leg against about 10 s for 100. Hence:

* gate: each EB null stream is watched for 100 observations (40,000 updates);
* thorough: for 500, the window of the plan's COMPUTED negative-control figure (0.39 within 500
  trades), and the two ARL0 2,000 OFF detectors (about 800,000 CUSUM updates each) are added.

The house rule (``tests/unit/risk/strategies.py``) reads the profile Hypothesis actually loaded,
so ``HYPOTHESIS_PROFILE=thorough`` and the AR-P-04 exit invocation ``--hypothesis-profile=thorough``
select the same sizes. This module, not a test file, imports Hypothesis: the seeded worlds are no
property test (``tests/unit/scaffold/test_hypothesis.py`` reruns those under fixed seeds).
"""

from dataclasses import dataclass
from decimal import Decimal

from hypothesis import settings

D = Decimal
THOROUGH_PROFILE = "thorough"


@dataclass(frozen=True, slots=True)
class WorldSizes:
    repetitions: int
    siegmund_tolerance: Decimal
    eb_null_limit: Decimal
    eb_null_horizon: int
    off_detectors: tuple[tuple[Decimal, str], ...]


GATE_SIZES = WorldSizes(400, D("0.20"), D("0.08"), 100, ())
THOROUGH_SIZES = WorldSizes(
    4000, D("0.07"), D("0.06"), 500, ((D("-0.05"), "slow"), (D("-0.5"), "fast"))
)


def world_sizes(profile: str | None) -> WorldSizes:
    return THOROUGH_SIZES if profile == THOROUGH_PROFILE else GATE_SIZES


def active_world_sizes() -> WorldSizes:
    return world_sizes(__import__("os").environ.get("HYPOTHESIS_PROFILE"))
