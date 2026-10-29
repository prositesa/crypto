"""The actual keyless Paper native adapter, not a copied Sim/FakeBinance producer."""

import asyncio
from pathlib import Path

from tests.contract.venue.suite import VenueContractSuite
from tests.unit.paper import DEADLINE, order, rig
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_ports import DispatchToken


class TestPaperVenue(VenueContractSuite):
    def test_committed_paper_native_result_has_no_financial_float(self, tmp_path: Path) -> None:
        async def scenario() -> None:
            with rig(tmp_path / "paper") as r:
                req = order(r.settings.profiles[0])
                answer = await r.venue.submit_order(
                    DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
                )
                assert answer.outcome.data_trustworthy
                assert answer.snapshot is not None
                assert answer.snapshot.scope.book is RiskBook.PAPER
                self.no_financial_float(answer.snapshot.model_dump(mode="python"))
                r.restart()
                found = await r.venue.order_by_client_id(
                    req.key, req.client_id, deadline_ns=DEADLINE
                )
                assert found.snapshot == answer.snapshot

        asyncio.run(scenario())
