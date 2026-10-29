"""Monte Carlo sizes of the LE1 seeded worlds, chosen by the loaded Hypothesis profile.

PLAN LE1 Tests and section 14: the gate runs 400 repetitions (Siegmund within 20 percent, the EB
null false-cross rate at most 0.08); the thorough exit runs 4,000 (7 percent, 0.06) and adds the
two ARL0 2,000 OFF detectors, about 800,000 CUSUM updates each at gate scale, which section 14
sends to the thorough exit. The house rule (``tests/unit/risk/strategies.py``) reads the profile
Hypothesis actually loaded, so ``HYPOTHESIS_PROFILE=thorough`` and the AR-P-04 exit invocation
``--hypothesis-profile=thorough`` select the same sizes. This module, not a test file, imports
Hypothesis: the seeded worlds are no property test (``tests/unit/scaffold/test_hypothesis.py``).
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
    off_detectors: tuple[tuple[Decimal, str], ...]


GATE_SIZES = WorldSizes(400, D("0.20"), D("0.08"), ())
THOROUGH_SIZES = WorldSizes(
    4000, D("0.07"), D("0.06"), ((D("-0.05"), "slow"), (D("-0.5"), "fast"))
)


def world_sizes(profile: str | None) -> WorldSizes:
    return THOROUGH_SIZES if profile == THOROUGH_PROFILE else GATE_SIZES


def active_world_sizes() -> WorldSizes:
    return world_sizes(settings.get_current_profile_name())
