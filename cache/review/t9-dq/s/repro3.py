import sys
sys.path.insert(0, ".")
import trader_domain.market_quality as mq
from tests.unit.domain.quality_support import POLICY as P, S
from trader_domain.market_quality import LatencyTracker, LagStats


class NoExpire(LatencyTracker):
    """Mutant L16: baseline points never expire."""

    def stats(self, now_mono_ns):
        window = self._window.stats(now_mono_ns)
        if window.n == 0 or window.p50 is None:
            return LagStats(n=0, p50=None, p95=None, p99=None, trailing_min=None, excess_p50=None)
        floor = min([window.p50, *(median for _stamp, median in self._points)])
        return LagStats(n=window.n, p50=window.p50, p95=window.p95, p99=window.p99, trailing_min=floor, excess_p50=window.p50 - floor)


for cls in (LatencyTracker, NoExpire):
    t = cls(P.lag_window_s * S, P.lag_baseline_s * S)
    for i in range(5):
        t.add(i * S, 100.0)
    base = 3600 * S
    for i in range(5):
        t.add(base + i * S, 2000.0)
    st = t.stats(base + 5 * S)
    print(cls.__name__, "trailing_min", st.trailing_min, "excess", st.excess_p50)
