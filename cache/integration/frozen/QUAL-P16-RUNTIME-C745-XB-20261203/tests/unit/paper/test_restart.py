"""Real close/reopen preserves all native fills/financial state and finite liquidity."""

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.paper import DEADLINE, order, rig
from trader.adapters.paper.settings import PaperSettings
from trader.store.repos.base import RepositoryConflictError
from trader_domain.paper_ports import PaperSaved, PaperTransition
from trader_domain.venue_ports import DispatchToken


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"seed": 2}, id="seed"),
        pytest.param({"fault_rate": Decimal("0.003")}, id="fault-rate"),
        pytest.param({"rtt_max_age_ns": 10**12 - 1}, id="rtt-age"),
        pytest.param({"market_max_age_ns": 10**12 + 1}, id="market-age"),
    ],
)
def test_restart_under_changed_settings_is_refused(
    tmp_path: Path, change: dict[str, object]
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            await r.venue.refresh()
            original = r.settings
            # Same scope and instrument set: only the complete GENESIS digest differs.
            r.settings = PaperSettings.model_validate({**dict(original), **change}, strict=True)
            with pytest.raises(ValueError, match="configuration changed across restart"):
                r.restart()
            r.settings = original
            assert r.restart().scope == original.scope

    asyncio.run(scenario())


def test_store_refuses_a_transition_older_than_the_previous_one(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            latest = await r.venue.refresh()

            def successor(operation_id: str, utc_ns: int) -> PaperTransition:
                return latest.transition.model_copy(
                    update={
                        "operation_id": operation_id,
                        "expected_revision": latest.revision,
                        "utc_ns": utc_ns,
                    }
                )

            older = successor("MARKET:older", latest.transition.utc_ns - 1)
            with pytest.raises(RepositoryConflictError, match="PAPER_TIME_REGRESSION"):
                await r.repo.commit(older)
            assert r.repo.latest(r.settings.scope) == latest
            same: PaperSaved = await r.repo.commit(
                successor("MARKET:same-instant", latest.transition.utc_ns)
            )
            assert same.revision == latest.revision + 1

    asyncio.run(scenario())


def test_restart_keeps_consumed_liquidity_and_does_not_reapply_funding(tmp_path: Path) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "paper") as r:
            p = r.settings.profiles[0]
            req = order(p)
            await r.venue.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
            r.inputs.publish()
            await r.venue.refresh()
            funding = await r.venue.funding(
                p.key, "actual-test-funding-1", Decimal("0.001"), utc_ns=r.clock.now_utc_ns()
            )
            assert funding.amount == Decimal("-0.1")
            before = r.repo.latest(r.settings.scope)
            assert before is not None
            engine = before.transition.state.engines[0]
            assert engine.quantity == 1
            assert engine.funding_ids == ("actual-test-funding-1",)
            assert engine.wallet == Decimal("99999.8495")
            restart = r.restart()
            same = await restart.funding(
                p.key,
                "actual-test-funding-1",
                Decimal("0.001"),
                utc_ns=funding.event_time_ms * 1_000_000,
            )
            assert same == funding
            assert r.repo.latest(r.settings.scope) == before
            second = order(p, serial=2)
            result = await restart.submit_order(
                DispatchToken(second.dispatch_key), second, deadline_ns=DEADLINE
            )
            assert result.outcome.data_trustworthy
            r.inputs.publish()
            await restart.refresh()
            found = (
                await restart.order_by_client_id(p.key, second.client_id, deadline_ns=DEADLINE)
            ).snapshot
            assert found is not None
            assert found.executed_quantity == 0
            after = r.repo.latest(r.settings.scope)
            assert after is not None
            assert after.transition.state.engines[0].quantity == 1
            assert len(after.transition.state.engines[0].fills) == 1

    asyncio.run(scenario())
