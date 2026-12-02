"""Execute the currently bound BT12 kernels without inventing a complete lab worker.

No UID change, subprocess, file writer or supervisor lives here. The caller keeps
the original registered JobSpec and streams. Complete strategy-job sealing still
requires the explicit bindings reported by ReplayResult; a kernel run is not a
completed backtest, a producer of eligibility metrics or a phase acceptance.
"""

from collections.abc import Iterable, Sequence

from trader_domain.replay_events import ReplayEvent
from trader_lab.runner import AddressedCase, BacktestRunner, ReplayResult


def run_bound_kernels(
    runner: BacktestRunner,
    streams: Sequence[Iterable[ReplayEvent]],
    cases: tuple[AddressedCase, ...],
) -> ReplayResult:
    """Execute real available kernels; keep missing runtime facts visible to Core."""
    if type(runner) is not BacktestRunner:
        raise TypeError("kernel job execution requires its exact BACKTEST runner")
    return runner.replay(streams, cases)
