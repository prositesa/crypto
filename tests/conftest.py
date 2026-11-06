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


# ---- THROWAWAY DIAGNOSTIC (Claude 85437152, DB_WRITE_FAILED class); never pushed or merged ----
import time as _dg_time
import threading as _dg_threading
from collections import Counter as _DgCounter

from trader.store import writer_thread as _dg_wt

_DG = {"calls": 0, "timeouts": [], "slow": [], "wait": _DgCounter(), "bounded": _DgCounter(), "bslow": [], "rf": _DgCounter(), "op": _DgCounter(), "test": [""]}
_DG_B = (1, 5, 10, 25, 50, 100, 200, 300, 500, 1000, 2000, 5000)


def _dg_bucket(ms: float) -> int:
    for b in _DG_B:
        if ms <= b:
            return b
    return 99999


_dg_orig_call = _dg_wt.WriterThread.call
_dg_orig_rf = _dg_wt.require_full
_dg_local = _dg_threading.local()


def _dg_rf(writer):  # type: ignore[no-untyped-def]
    t0 = _dg_time.monotonic()
    try:
        return _dg_orig_rf(writer)
    finally:
        rec = getattr(_dg_local, "rec", None)
        if rec is not None:
            rec["rf"] = (_dg_time.monotonic() - t0) * 1000


_dg_wt.require_full = _dg_rf


def _dg_call(self, operation, *, wait_timeout_ms=None):  # type: ignore[no-untyped-def]
    if _dg_threading.get_ident() == self._owner:
        return _dg_orig_call(self, operation, wait_timeout_ms=wait_timeout_ms)
    rec = {"submit": _dg_time.monotonic(), "start": None, "end": None, "rf": None,
           "q": self._executor._work_queue.qsize(), "op": getattr(operation, "__qualname__", type(operation).__name__)}

    def timed(writer):  # type: ignore[no-untyped-def]
        rec["start"] = _dg_time.monotonic()
        _dg_local.rec = rec
        try:
            return operation(writer)
        finally:
            rec["end"] = _dg_time.monotonic()
            _dg_local.rec = None

    _DG["calls"] += 1
    try:
        return _dg_orig_call(self, timed, wait_timeout_ms=wait_timeout_ms)
    except TimeoutError:
        now = _dg_time.monotonic()
        st = rec["start"]
        import sys as _dg_sys
        import traceback as _dg_tb
        wid = self._executor._threads and next(iter(self._executor._threads)).ident
        frame = _dg_sys._current_frames().get(wid) if wid else None
        stack = [] if frame is None else [f"{f.filename.rsplit('/', 2)[-1]}:{f.lineno}:{f.name}" for f in _dg_tb.extract_stack(frame)[-14:]]
        _DG["timeouts"].append({
            "test": _DG["test"][0], "op": rec["op"], "budget": wait_timeout_ms, "queued_before": rec["q"],
            "queue_wait_ms": None if st is None else round((st - rec["submit"]) * 1000, 1),
            "not_started_after_ms": round((now - rec["submit"]) * 1000, 1) if st is None else None,
            "exec_so_far_ms": None if st is None else round((now - st) * 1000, 1),
            "require_full_ms": rec["rf"], "writer_stack": stack,
        })
        raise
    finally:
        if rec["start"] is not None:
            w = (rec["start"] - rec["submit"]) * 1000
            _DG["wait"][_dg_bucket(w)] += 1
            if rec["end"] is not None:
                e = (rec["end"] - rec["start"]) * 1000
                _DG["op"][_dg_bucket(e)] += 1
                if rec["rf"] is not None:
                    _DG["rf"][_dg_bucket(rec["rf"])] += 1
                if wait_timeout_ms is not None:
                    _DG["bounded"][(wait_timeout_ms, _dg_bucket(w + e))] += 1
                    if w + e > 100:
                        _DG["bslow"].append((_DG["test"][0][-90:], rec["op"], wait_timeout_ms, round(w, 1), round(e, 1)))
                if w + e > 150:
                    _DG["slow"].append((_DG["test"][0][-90:], rec["op"], round(w, 1), round(e, 1), rec["rf"] and round(rec["rf"], 1), rec["q"]))


_dg_wt.WriterThread.call = _dg_call


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):  # type: ignore[no-untyped-def]
    _DG["test"][0] = item.nodeid


def pytest_terminal_summary(terminalreporter):  # type: ignore[no-untyped-def]
    w = terminalreporter.write_line
    w(f"DGDIAG calls={_DG['calls']} timeouts={len(_DG['timeouts'])} slow>150ms={len(_DG['slow'])}")
    w(f"DGDIAG queue_wait_hist={sorted(_DG['wait'].items())}")
    w(f"DGDIAG op_exec_hist={sorted(_DG['op'].items())}")
    w(f"DGDIAG require_full_hist={sorted(_DG['rf'].items())}")
    w(f"DGDIAG bounded_hist(budget,total_ms_bucket)={sorted(_DG['bounded'].items())}")
    for b in sorted(_DG["bslow"], key=lambda b: -(b[3] + b[4]))[:40]:
        w(f"DGDIAG BSLOW {b}")
    for t in _DG["timeouts"][:50]:
        w(f"DGDIAG TIMEOUT {t}")
    for s in sorted(_DG["slow"], key=lambda s: -(s[2] + s[3]))[:60]:
        w(f"DGDIAG SLOW {s}")
