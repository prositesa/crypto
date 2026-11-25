"""E19 physical RC-FT20 slice: two concurrent retries of a durably terminal PRIMARY.

No kill point, outage/RV variant or complete RC-U02/U03/U07/U08 claim is made here.
The complete required campaign matrix remains open in the delivery packet.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.sim.campaign_support import (
    assert_public_loopback_only,
    assert_same_primary,
    environment,
    started,
    submit_ioc,
)
from trader.execution.engine import ExecStatus
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_rc_ft20_concurrent_duplicate_keeps_one_physical_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch) as case:
                terminal = await submit_ioc(case)
                deadline = case.deadline()
                first, second = await asyncio.gather(
                    case.bootstrap.submit_paper(terminal.intent, deadline_ns=deadline),
                    case.bootstrap.submit_paper(terminal.intent, deadline_ns=deadline),
                )
                expected = (ExecStatus.DUPLICATE, RiskCode("RISK.DUPLICATE_INTENT"))
                assert (first.status, first.code) == expected
                assert (second.status, second.code) == expected
                await assert_same_primary(case, terminal)
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())
