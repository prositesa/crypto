"""E19 IOC/reopen baseline: preserve the terminal order before another submit.

This is a prerequisite vertical slice, not closure of an EX fault row. The current
shared recovery join is a known product blocker; this case has no skip or xfail.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.sim.campaign_support import (
    assert_public_loopback_only,
    assert_same_primary,
    environment,
    reopened,
    started,
    submit_ioc,
)
from trader.execution.engine import ExecStatus
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_ioc_same_files_recovery_preserves_terminal_and_never_resends_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch, exchange=actual.exchange) as case:
                terminal = await submit_ioc(case)
                await assert_same_primary(case, terminal)
            async with reopened(actual, monkeypatch) as restored:
                await assert_same_primary(restored, terminal)
                report = await restored.bootstrap.submit_paper(
                    terminal.intent, deadline_ns=restored.deadline()
                )
                assert report.status is ExecStatus.DUPLICATE
                assert report.code is RiskCode("RISK.DUPLICATE_INTENT")
                await assert_same_primary(restored, terminal)
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())
