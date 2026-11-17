"""P5 H5 patient twins: designated killing tests whose rig still waits 500 ms for the Core writer.

Independent review RV-H5-A-12b3d1caf: test_engine.py::test_indeterminate_answer_stays_unknown_
with_the_cid failed on UNMUTATED code in a baseline (SinkFailureError DB_WRITE_FAILED: the
DbJournal reserve waited more than its 500 ms budget for the writer thread while two other gate
slots were busy). The harness rightly refused credit (BASELINE_RED), and the GREEN-before/after
rule is never relaxed; but a designated test that depends on a 500 ms writer wait can turn a row
(and so a whole gate) RED by load alone. The cause was later measured: the writer thread sits in
SQLite's FULL-sync COMMIT (fsync) on a loaded development volume.

PR139 (tests/support/journal_wait.py) gives the functional test rigs a patient writer wait, so
the rows of M5-04, M5-07, NEW-E11-CF-03, NEW-E11-CF-05 and NEW-E11-CF-16 are killed by their
original nodes again and their twins are retired. test_engine.py is open in other PRs and still
builds ``ExecutionStoreRuntime(journal_timeout_ms=500)``, so its row NEW-E11-CF-09 keeps its
twin here until it gets the same change. NEW-E11-CF-06 no longer names a twin: since PR101 the
TX1-boundary K3 check also refuses the cap case, so its killer is test_clock_cap_kills.py; the
refusals twin below is kept as it was and no row designates it.

* test_engine.engine_rig builds its runtime from the module global ``ExecutionStoreRuntime``;
  the twin swaps that global of the rig's own module, for the call only, for a factory that
  refuses any budget but the rig's 500 ms and builds the same runtime with 30 s (and the twin is
  refused if the rig built nothing through it).

Nothing else changes: the product code, the test bodies, their assertions and every other
timeout are the originals. A swapped factory raises ValueError (never an assertion) when the rig
asks for another budget, so a drifted rig is a red baseline, never kill credit.
"""

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from tests.unit.execution import test_engine as engine_cases
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import Clock

RIG_WAIT_MS: Final = 500
PATIENT_WAIT_MS: Final = 30_000


def _rig_budget(budget: int) -> None:
    if budget != RIG_WAIT_MS:
        raise ValueError(f"the rig's writer wait budget is {budget} ms, not {RIG_WAIT_MS} ms")


def _patient_runtime(clock: Clock, *, journal_timeout_ms: int) -> ExecutionStoreRuntime:
    _rig_budget(journal_timeout_ms)
    return ExecutionStoreRuntime(clock, journal_timeout_ms=PATIENT_WAIT_MS)


@contextmanager
def _patient(
    rig: Callable[..., object], name: str, factory: Callable[..., object]
) -> Iterator[None]:
    """``name`` in the module that defines ``rig`` replaced by ``factory`` for the call only.

    The module is the rig's own (``rig.__module__``), whatever name pytest imported it under.
    MonkeyPatch refuses a name the module does not have, and a call that never built anything
    through the factory is refused after it: both are ValueError/AttributeError, never kill
    credit. An exception of the test body (its assertion) passes through unchanged."""
    module = sys.modules[rig.__module__]
    calls: list[str] = []

    def counted(*args: object, **kwargs: object) -> object:
        calls.append(name)
        return factory(*args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, name, counted)
        yield
    if not calls:
        raise ValueError(f"{rig.__qualname__} built nothing through {module.__name__}.{name}")


# --- test_engine, engine_rig: NEW-E11-CF-09 (the refusals twin is no longer designated) --------
@pytest.mark.parametrize("fault", ["risk", "untrusted_clock", "uncertainty_cap"])
def test_patient_refusals_before_tx1_store_and_send_nothing(tmp_path: Path, fault: str) -> None:
    with _patient(engine_cases.engine_rig, "ExecutionStoreRuntime", _patient_runtime):
        engine_cases.test_refusals_before_tx1_store_and_send_nothing(tmp_path, fault)


def test_patient_indeterminate_answer_stays_unknown_with_the_cid(tmp_path: Path) -> None:
    with _patient(engine_cases.engine_rig, "ExecutionStoreRuntime", _patient_runtime):
        engine_cases.test_indeterminate_answer_stays_unknown_with_the_cid(tmp_path)
