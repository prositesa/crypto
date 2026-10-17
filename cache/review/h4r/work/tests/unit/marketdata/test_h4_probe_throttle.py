"""H4 probe (review copy only): a !bookTicker row that arrives within the captured throttle delay.

Captured (dq-rules ws_c2, ws-streams w1, 2026-10-10): the all-symbol !bookTicker delivered a change
of a symbol up to 14.4 s (ETHUSDT_270326), 12.4 s (PUNDIXUSDT) after the per-symbol stream did.
The REST lastUpdateId equals the per-symbol stream's u (D12), so a REST read can be ahead of a
!bookTicker-fed top for longer than data.verify_grace_throttled_ms (8 s).
"""

from tests.unit.marketdata.hubrig import HubRig, make_hub, run_hub
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import DataState, InputKind

S = NS_PER_S
TSLA = "TSLAUSDT"
STEP_S = 0.25


def top_state(rig: HubRig) -> tuple[DataState, bool]:
    verdict = rig.hub.view.verdict(TSLA)
    top = next(item for item in verdict.inputs if item.kind is InputKind.BOOK_TOP)
    return top.state, verdict.gate_open


async def until_before_pass(rig: HubRig, lead_s: float) -> None:
    """Hold until ``lead_s`` seconds before the next USD-M reconcile pass."""
    due = rig.hub._reconciler.next_pass_mono_ns(ContractVenue.USD_M)
    now = rig.clock.monotonic_ns()
    wait = (due - now) / S - lead_s
    if wait > 0:
        await rig.hold(wait)


def run_case(
    delay_after_read_s: float, *, stream_row_first: bool
) -> tuple[list[tuple[float, DataState, bool]], bool]:
    """REST moves to id 9000 just before a read; the !bookTicker row follows ``delay`` after it."""
    rig = make_hub()
    log: list[tuple[float, DataState, bool]] = []
    flags: list[bool] = []

    async def main() -> None:
        await rig.hold(15)
        if stream_row_first:
            rig.rest.set_top(TSLA, 5_000)
            rig.push_top(TSLA, 5_000)  # a !bookTicker row: the top is THROTTLED now
        await rig.hold(70)
        snapshot = rig.hub.view.symbol(TSLA)
        assert snapshot is not None
        flags.append(snapshot.top_throttled)
        await until_before_pass(rig, 0.5)
        rig.rest.set_top(TSLA, 9_000)  # the exchange changed the top just before the read
        read_at: int | None = None
        pushed = False
        for _ in range(int(60 / STEP_S)):
            await rig.hold(STEP_S, step_s=STEP_S)
            now = rig.clock.monotonic_ns()
            if read_at is None:
                proofs = [p for p in rig.hub._reconciler.proofs(TSLA) if p.rest_update_id == 9_000]
                if proofs:
                    read_at = proofs[-1].verified_at_mono_ns
            if read_at is not None and not pushed and now - read_at >= delay_after_read_s * S:
                rig.push_top(TSLA, 9_000)  # the throttled stream delivers the same change
                pushed = True
            if read_at is not None:
                state, gate = top_state(rig)
                log.append(((now - read_at) / S, state, gate))

    run_hub(rig, main)
    return log, flags[0]


def summary(log: list[tuple[float, DataState, bool]]) -> str:
    gap = [t for t, s, _ in log if s is DataState.GAP]
    closed = [t for t, _, g in log if not g]
    if not gap:
        return f"no GAP; gate closed {len(closed) * STEP_S:.2f} s"
    return (
        f"GAP shown from {min(gap):.2f} s to {max(gap):.2f} s after the read "
        f"({len(gap) * STEP_S:.2f} s); gate closed {len(closed) * STEP_S:.2f} s"
    )


def test_matrix() -> None:
    rows = []
    for first in (True, False):
        for delay in (3.0, 4.5, 7.0, 9.0, 12.0, 14.0):
            log, throttled = run_case(delay, stream_row_first=first)
            rows.append(f"top_throttled={throttled!s:5} stream row {delay:4.1f} s after the read: {summary(log)}")
    print()
    print("\n".join(rows))
