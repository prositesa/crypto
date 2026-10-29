"""Shared pytest configuration (Step 1b scaffold).

* Applies the directory marker (``unit``, ``contract``, ...) to every collected test, so
  ``-m unit`` and the default ``-m "not probes and not soak"`` work without per-test decoration.
* Registers the Hypothesis profiles. ``deadline`` is off because wall-clock deadlines are flaky on
  a laptop and the code rules forbid timing-based synchronisation; the example database and the
  rest of Hypothesis's storage (constants cache, scratch files) live under ``.cache/hypothesis`` so
  no ``.hypothesis`` directory appears in the tree (the example database alone was not enough:
  Hypothesis wrote ``.hypothesis/constants`` and ``.hypothesis/tmp`` into the project root).

Which profile is for what (select with ``HYPOTHESIS_PROFILE``):

* ``dev`` (default): random examples, 100 per property, and the local example database, so a
  failure found once is replayed on every later run until it is fixed. If a stored example fails
  because the TEST was wrong (not the code), delete ``.cache/hypothesis/examples``.
* ``ci``: 500 random examples and NO example database, so a run never depends on what an earlier
  run left behind. The failing example is printed as a ``@reproduce_failure`` blob.
* ``gate``: the profile for the Step 1b exit-key run (``regression_green``). Derandomized (the
  examples are a function of the test source only) and without a database: two runs of the same
  tree give the same verdict, which is what a gate needs. Exploration is the job of ``ci`` and
  ``thorough``; ``tests/unit/scaffold/test_hypothesis.py`` runs every property test under two
  fixed seeds so that a test that only fails for some seeds cannot hide behind this profile.
* ``thorough``: 10000 random examples (AR-P-04 exit profile), no database.
"""

import os
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings
from hypothesis.configuration import set_hypothesis_home_dir
from hypothesis.database import DirectoryBasedExampleDatabase

TESTS_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_ROOT.parent
MARKED_DIRECTORIES = frozenset(
    {"unit", "contract", "integration", "sim", "probes", "security", "soak", "architecture"}
)

HYPOTHESIS_PROFILE_ENV = "HYPOTHESIS_PROFILE"
DEFAULT_PROFILE = "dev"
# AR-P-04 asks for 10000 property cases at its exit gate; "thorough" is that profile.
EXAMPLES_BY_PROFILE = {"dev": 100, "ci": 500, "gate": 500, "thorough": 10_000}
# Only the local developer profile keeps an example database (SWSC-03: a stored example that
# fails because of a wrong test makes every later run fail until the directory is deleted).
PROFILES_WITH_DATABASE = frozenset({"dev"})
# The gate profile fixes the examples so that two runs of one tree agree.
DERANDOMIZED_PROFILES = frozenset({"gate"})

HYPOTHESIS_HOME = PROJECT_ROOT / ".cache" / "hypothesis"
HYPOTHESIS_DATABASE_DIRECTORY = HYPOTHESIS_HOME / "examples"
set_hypothesis_home_dir(HYPOTHESIS_HOME)
_DATABASE = DirectoryBasedExampleDatabase(HYPOTHESIS_DATABASE_DIRECTORY)
for _name, _examples in EXAMPLES_BY_PROFILE.items():
    settings.register_profile(
        _name,
        max_examples=_examples,
        deadline=None,
        database=_DATABASE if _name in PROFILES_WITH_DATABASE else None,
        derandomize=_name in DERANDOMIZED_PROFILES,
        # Without a database a failure cannot be replayed from disk: print how to reproduce it.
        print_blob=_name not in PROFILES_WITH_DATABASE,
        suppress_health_check=[HealthCheck.too_slow],
    )
settings.load_profile(os.environ.get(HYPOTHESIS_PROFILE_ENV, DEFAULT_PROFILE))


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Add the marker named like the top-level test directory."""
    del config
    for item in items:
        try:
            relative = Path(str(item.path)).resolve().relative_to(TESTS_ROOT)
        except ValueError:
            continue
        top = relative.parts[0]
        if top in MARKED_DIRECTORIES:
            item.add_marker(getattr(pytest.mark, top))
