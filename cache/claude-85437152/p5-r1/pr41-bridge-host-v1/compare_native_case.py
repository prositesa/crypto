"""Scratch check: the legacy family pools passed by native_case never leak into the case.

Compares the original native_case (saved copy) with the edited one on every native
source the PAPER bridge files build at prices where the original still works.
"""

import importlib.util
import sys
from decimal import Decimal

ROOT = sys.argv[1]
OLD = sys.argv[2]
sys.path[:0] = [ROOT, ROOT + "/src"]

from tests.unit.risk import test_paper_native_boundaries as b  # noqa: E402
from tests.unit.risk import test_paper_native_inputs as new  # noqa: E402
from tests.unit.sim import frame  # noqa: E402
from trader_domain.exchange_models import TimeInForce  # noqa: E402

spec = importlib.util.spec_from_file_location("old_native_inputs", OLD)
assert spec is not None and spec.loader is not None
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
D = Decimal


def inverse_frame(s: b._Scenario, mark: str = "20000") -> object:
    return frame(
        now=s.clock.now_utc_ns(),
        mark=mark,
        contract=mark,
        bids=((str(int(mark) - 1), "100"),),
        asks=((mark, "100"),),
    )


def priced_pending() -> object:
    s = b._scenario(wallet="1", collateral="0.01", inverse=True)
    core = s.cores[0]
    core.observe(inverse_frame(s))
    s.submit(0, b._paper_order(core.profile, price="19000", tif=TimeInForce.GTC), D(18000))
    return s.capture("MARKET")


def pooled() -> object:
    s = b._scenario(wallet="0.01", collateral="0.01", inverse=True, pooled=True)
    for index, core in enumerate(s.cores):
        core.observe(inverse_frame(s))
        s.submit(index, b._paper_order(core.profile, serial=index + 1), D(18000))
    for index, core in enumerate(s.cores):
        s.clock.advance_ns(1_000_000)
        core.funding("PUBLIC-POOLED-FUNDING-" + str(index + 1), D("1.9995"), utc_ns=s.clock.now_utc_ns())
        s.capture("FUNDING")
    return s.capture("MARKET")


def linear_flow() -> object:
    s = b._scenario(wallet="100000", collateral="20")
    core = s.cores[0]
    core.observe(frame(now=s.clock.now_utc_ns()))
    s.submit(0, b._paper_order(core.profile), D(90))
    return s.capture("MARKET")


sources = {
    "default-genesis": new.native_source(),
    "inverse-priced-pending-20000": priced_pending(),
    "inverse-pooled-20000": pooled(),
    "inverse-pending-market-20000": b._pending_market_source()[3],
    "linear-flow-100": linear_flow(),
}
for extra in sys.argv[3:]:
    module_name, _, function = extra.partition(":")
    module = importlib.import_module(module_name)
    sources[extra] = getattr(module, function)()

failures = 0
for name, source in sources.items():
    for serial in (1, 2):
        before = old.native_case(source, serial=serial)
        after = new.native_case(source, serial=serial)
        same = before == after
        failures += not same
        print(f"{name} serial={serial}: {'IDENTICAL' if same else 'DIFFERENT'}")
        if not same:
            for index, (x, y) in enumerate(zip(before, after, strict=True)):
                if x != y:
                    print("   differs at element", index, type(x).__name__)
print("RESULT", "ALL_IDENTICAL" if failures == 0 else f"{failures}_DIFFERENT")
sys.exit(1 if failures else 0)
