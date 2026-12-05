"""A healthy throttled feed is never a GAP (hardening findings H1-01 and H4-F2).

The REST ``bookTicker`` row carries the update id of the real-time stream (decision D12), and the
all-symbol ``!bookTicker`` sends a symbol only now and then: a REST read can be AHEAD of a
``!bookTicker``-fed top for a while, and that is no gap. The captures of 2026-10-10 show the
throttled stream catching up with a change after up to 9.05 s (TSLAUSDT, ws-streams w1) and 14.4 s
(ETHUSDT_270326, dq-rules c2); the old grace of 8 s turned those healthy moments into GAP verdicts
that closed the symbol's gate for about 31 s, and a top seeded from REST was stored as REAL-TIME
with a grace of 2 s. The hub here is the real one over fakes (``hubrig``); TSLAUSDT is not watched,
so only the throttled stream feeds it, as for some 800 symbols of the real universe. The catch-up
delays are the captured ones; ids and prices are SYNTHETIC.
"""

from typing import Final

import pytest

from tests.unit.marketdata.hubrig import HubRig, make_hub, run_hub
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import DataState, InputKind, Reason

S: Final = NS_PER_S
TSLA: Final = "TSLAUSDT"
STEP_S: Final = 0.25
MOVED_ID: Final = 9_000
"""The update id of the change the exchange makes just before a REST read."""


def top_of(rig: HubRig) -> tuple[DataState, tuple[Reason, ...], bool]:
    verdict = rig.hub.view.verdict(TSLA)
    top = next(item for item in verdict.inputs if item.kind is InputKind.BOOK_TOP)
    return top.state, top.reasons, verdict.gate_open


async def until_before_the_read(rig: HubRig, lead_s: float) -> None:
    """Hold until ``lead_s`` seconds before the next USD-M proof read."""
    due = rig.hub._reconciler.next_pass_mono_ns(ContractVenue.USD_M)
    wait = (due - rig.clock.monotonic_ns()) / S - lead_s
    if wait > 0:
        await rig.hold(wait)


def catch_up_after(
    delay_s: float | None, *, stream_row_first: bool
) -> list[tuple[float, DataState, tuple[Reason, ...], bool]]:
    """The exchange moves to ``MOVED_ID`` just before a read; the throttled stream delivers the same
    change ``delay_s`` after the read (None: never). Returns (seconds after the read, top state,
    top reasons, gate) every step for 60 s after the read."""
    rig = make_hub()
    log: list[tuple[float, DataState, tuple[Reason, ...], bool]] = []

    async def main() -> None:
        await rig.hold(15)
        if stream_row_first:  # the top came over !bookTicker (else the first read seeded it)
            rig.rest.set_top(TSLA, 5_000)
            rig.push_top(TSLA, 5_000)
        await rig.hold(70)
        snapshot = rig.hub.view.symbol(TSLA)
        assert snapshot is not None
        assert snapshot.top_throttled  # a seeded top is THROTTLED too: TSLAUSDT is not watched
        await until_before_the_read(rig, 0.5)
        rig.rest.set_top(TSLA, MOVED_ID)
        read_at: int | None = None
        pushed = False
        for _ in range(round(60 / STEP_S)):
            await rig.hold(STEP_S, step_s=STEP_S)
            now = rig.clock.monotonic_ns()
            if read_at is None:
                ahead = [
                    proof
                    for proof in rig.hub._reconciler.proofs(TSLA)
                    if proof.rest_update_id == MOVED_ID
                ]
                if ahead:
                    read_at = ahead[-1].verified_at_mono_ns
            if read_at is None:
                continue
            if delay_s is not None and not pushed and now - read_at >= delay_s * S:
                rig.push_top(TSLA, MOVED_ID)
                pushed = True
            log.append(((now - read_at) / S, *top_of(rig)))

    run_hub(rig, main)
    assert log, "the read never came"
    return log


@pytest.mark.parametrize("stream_row_first", [True, False], ids=["streamed", "seeded"])
@pytest.mark.parametrize("delay_s", [3.0, 9.05, 14.4])
def test_a_throttled_stream_that_catches_up_within_the_captured_delay_is_no_gap(
    delay_s: float, stream_row_first: bool
) -> None:
    log = catch_up_after(delay_s, stream_row_first=stream_row_first)
    assert all(state is not DataState.GAP for _, state, _, _ in log), log
    assert all(gate for _, _, _, gate in log)


def test_a_throttled_stream_that_never_catches_up_is_a_gap_after_the_grace() -> None:
    """The longer grace still finds a stream that is really behind (fail closed, 30 s later)."""
    log = catch_up_after(None, stream_row_first=True)
    gaps = [after for after, state, _, _ in log if state is DataState.GAP]
    assert gaps
    assert 30.0 <= gaps[0] <= 32.0  # the grace of data.verify_grace_throttled_ms, then a pass
    first = next(entry for entry in log if entry[1] is DataState.GAP)
    assert first[2] == (Reason.REST_AHEAD,)
    assert not first[3]
