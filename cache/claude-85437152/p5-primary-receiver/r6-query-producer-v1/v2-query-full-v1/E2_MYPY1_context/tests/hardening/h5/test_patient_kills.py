"""P5 H5 patient witnesses over the original functional Writer wait contract.

The original failure and 500 ms twin are retained in Git and native receipts.
Current engine_rig already uses FUNCTIONAL_JOURNAL_WAIT_MS. This adapter requires
that exact captured fixture input and passes the same value to the real runtime.
It never changes a product timeout subject, payload, assertion or native guard.
"""

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution import test_engine as engine_cases
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import Clock

RIG_WAIT_MS: Final = FUNCTIONAL_JOURNAL_WAIT_MS
PATIENT_WAIT_MS: Final = FUNCTIONAL_JOURNAL_WAIT_MS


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
