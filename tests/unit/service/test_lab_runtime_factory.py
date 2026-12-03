"""Core factory binding preserves actual recipe custody and ordinary admission."""

from __future__ import annotations

import hashlib
import os
from contextlib import ExitStack
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_process import ALLOCATION, RECIPE, WAIT_NS, transport_storage
from tests.unit.lab.test_lab_runtime import run
from tests.unit.lab.test_lab_spool import registered
from tests.unit.sys.service.test_backtest_channel import CONTROL, STDERR, fixture_request
from trader.learn.lab.model_channel import ChannelBudget
from trader.learn.lab.process import immutable_recipe, open_registered_inputs
from trader.sys.service.lab_runtime import make_backtest_runtime
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path


def test_unused_runtime_close_preserves_the_original_recipe(tmp_path: Path) -> None:
    async def scenario() -> None:
        spool, evidence = transport_storage(tmp_path)
        batch, clock = registered(), ManualClock(0)
        with immutable_recipe(
            RECIPE, expected_sha256=hashlib.sha256(RECIPE).hexdigest(), max_bytes=ALLOCATION
        ) as recipe:
            with open_registered_inputs(
                spool, batch.batch_id, batch.jobs[0].digest(), recipe, max_recipe_bytes=ALLOCATION
            ) as inputs:
                request = fixture_request(inputs, clock)
            prior = tuple(evidence.directory.iterdir())
            runtime = make_backtest_runtime(
                spool,
                evidence,
                clock,
                model_path=tmp_path / "unused-model.sock",
                batch=batch,
                request=request,
                budget=ChannelBudget(CONTROL, STDERR, 3 * WAIT_NS),
                recipe=recipe,
                wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert await runtime.close() is None
            assert runtime.result is None
            assert runtime.release_ready
            assert os.pread(recipe.descriptor, ALLOCATION, 0) == RECIPE
            assert tuple(evidence.directory.iterdir()) == prior

    run(scenario())


def test_factory_keeps_binding_between_two_actual_recipe_captures(tmp_path: Path) -> None:
    async def scenario() -> None:
        spool, evidence = transport_storage(tmp_path)
        batch, clock = registered(), ManualClock(0)
        with ExitStack() as captures:
            original = captures.enter_context(
                immutable_recipe(
                    RECIPE,
                    expected_sha256=hashlib.sha256(RECIPE).hexdigest(),
                    max_bytes=ALLOCATION,
                )
            )
            other_bytes = RECIPE + b"\n"
            other = captures.enter_context(
                immutable_recipe(
                    other_bytes,
                    expected_sha256=hashlib.sha256(other_bytes).hexdigest(),
                    max_bytes=ALLOCATION,
                )
            )
            with open_registered_inputs(
                spool,
                batch.batch_id,
                batch.jobs[0].digest(),
                original,
                max_recipe_bytes=ALLOCATION,
            ) as inputs:
                request = fixture_request(inputs, clock)
            with pytest.raises(ValueError, match="LAB_RUNTIME_ORIGINAL_REGISTERED_INPUTS_REQUIRED"):
                make_backtest_runtime(
                    spool,
                    evidence,
                    clock,
                    model_path=tmp_path / "unused-model.sock",
                    batch=batch,
                    request=request,
                    budget=ChannelBudget(CONTROL, STDERR, 3 * WAIT_NS),
                    recipe=other,
                    wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            assert os.pread(original.descriptor, ALLOCATION, 0) == RECIPE
            assert os.pread(other.descriptor, ALLOCATION, 0) == other_bytes

    run(scenario())
