"""H4 probe (review copy only): a watched symbol fed with a CAPTURED arrival pattern of real-time tops.

Warm-up: 10 minutes at about 9 top changes per second (the mean rate of BTCUSD_PERP in
live-shapes c3), so that the activity rate is warm. Then 3 minutes that replay the inter-arrival
times of the 718 captured btcusd_perp@bookTicker rows of live-shapes/captures/c3.log (80 s, looped)
as rows of ETHUSDT on its per-symbol stream. Nothing else changes: the link is alive, marks flow,
the REST row always equals the local top (the reconciler proves it every 60 s).
"""

import gzip
import json
from pathlib import Path

from tests.unit.marketdata.hubrig import make_hub, run_hub
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.market_quality import DataState, InputKind

S = NS_PER_S
SYMBOL = "ETHUSDT"
GAPS = Path(__file__).with_name("h4_c3_gaps.json.gz")
STEP_S = 0.1


def test_captured_pattern_on_a_watched_symbol() -> None:
    gaps_ms = json.loads(gzip.decompress(GAPS.read_bytes()))
    rig = make_hub()
    shown: list[DataState] = []
    raw_stale = 0
    gate_closed = 0

    async def main() -> None:
        nonlocal raw_stale, gate_closed
        await rig.hold(15)
        assert SYMBOL in rig.hub.watched, rig.hub.watched
        uid = 50_000
        for _ in range(600):  # warm-up: 9 changes per second
            for _ in range(9):
                uid += 1
                rig.rest.set_top(SYMBOL, uid)
                rig.push_top(SYMBOL, uid, stream="ethusdt@bookTicker")
            await rig.hold(1)
        t = 0.0
        next_row = 0.0
        index = 0
        while t < 180:
            while next_row <= t:
                uid += 1
                rig.rest.set_top(SYMBOL, uid)
                rig.push_top(SYMBOL, uid, stream="ethusdt@bookTicker")
                next_row += gaps_ms[index % len(gaps_ms)] / 1000
                index += 1
            await rig.hold(STEP_S, step_s=STEP_S)
            t += STEP_S
            verdict = rig.hub.view.verdict(SYMBOL)
            top = next(item for item in verdict.inputs if item.kind is InputKind.BOOK_TOP)
            shown.append(top.state)
            if not verdict.gate_open:
                gate_closed += 1

    run_hub(rig, main)
    stale = sum(1 for state in shown if state is DataState.STALE)
    print(
        f"\n{len(shown)} samples of {STEP_S} s: BOOK_TOP shown STALE {stale / len(shown):.0%}, "
        f"gate closed {gate_closed / len(shown):.0%}; states {sorted({s.value for s in shown})}"
    )
    assert stale == 0
