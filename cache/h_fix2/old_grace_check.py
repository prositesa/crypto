"""Scratch: the new throttled replay with the OLD grace (8000 ms) must show GAPs (H1-01)."""

import collections
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")

from tests.integration.marketdata import test_replay_throttled as t  # noqa: E402
from tests.integration.marketdata.replay import Replay  # noqa: E402
from tests.integration.marketdata.throttled import throttled_recording  # noqa: E402
from trader_domain.contract_family import ContractVenue  # noqa: E402
from trader_domain.market_quality import DataState, InputKind  # noqa: E402

for shift in t.SHIFTS_MS:
    for grace in (8000, 30000):
        result = Replay(
            throttled_recording(shift),
            watch=(t.NOT_TRADING,),
            policy_overrides={"verify_interval_s": 10, "verify_grace_throttled_ms": grace},
        ).run()
        bad = collections.defaultdict(list)
        for second in result.trace.seconds:
            for symbol, verdict in result.trace.symbols[second].items():
                if verdict.excluded:
                    continue
                top = next(i for i in verdict.inputs if i.kind is InputKind.BOOK_TOP)
                if top.state in (DataState.GAP, DataState.DESYNC):
                    bad[symbol].append(second // 1000)
        late = t.catch_ups_ms(result, "TSLAUSDT", ContractVenue.USD_M)
        perp = t.catch_ups_ms(result, "BTCUSD_PERP", ContractVenue.COIN_M)
        c = result.diagnostics.reconcile
        print(shift, grace, dict(bad), "gaps", c.gaps, "reseeds", c.reseeds, "passes", c.passes)
        print("   TSLA catch-ups", late, "PERP", perp, "delivered", result.delivered,
              "unsub", result.dropped_unsubscribed, "samples", len(result.trace.seconds))
