"""UNRUN genuine Linux child payload for Root's existing bounded subprocess helper.

Run once in a fresh original Linux interpreter with cwd=qualified snapshot root.
Root must use existing run_bounded/session cleanup and functional deadline.
This file is ignored review evidence; no target imports have run on Windows.
"""

import json
import sys
from pathlib import Path

project = Path.cwd()
assert (project / "src/trader/admin/ctl/paper_clock_binding.py").is_file()
sys.path.insert(0, str(project / "src"))

# Import the real defining module, not a fake ModuleType or platform substitute.
import trader.admin.ctl.paper_clock_binding as binding  # noqa: E402

assert "trader.admin.ctl.market_source" not in sys.modules
assert "trader.sys.service.paper_clock" not in sys.modules
original = binding.native_paper_market_bundle_values
calls = 0


def donated(_value: object) -> dict[str, object]:
    global calls  # noqa: PLW0603 -- Child-only bounded side-effect counter.
    calls += 1
    raise RuntimeError("E11_PREFIRSTIMPORT_DONATED_PUBLIC_VALUES")


binding.native_paper_market_bundle_values = donated
refusal: str | None = None
try:
    # Both are actual source modules. The consumer must use the defining
    # ORIGINAL helper even though its public export was replaced before import.
    from trader.admin.ctl.market_source import BinanceMarketSource  # noqa: E402
    from trader.sys.service.paper_clock import NativePaperClockBundle  # noqa: E402

    shell = object.__new__(NativePaperClockBundle)
    try:
        BinanceMarketSource(shell)
    except RuntimeError as error:
        refusal = str(error)
finally:
    binding.native_paper_market_bundle_values = original

print(json.dumps({"donated_calls": calls, "refusal": refusal}, sort_keys=True))
assert calls == 0, "donated public binding export ran before original construction refusal"
assert refusal == "PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED"
