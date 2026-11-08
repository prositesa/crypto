"""UNRUN real Linux fresh-child payload; sys.argv[1] selects one public export.

Use Root's existing bounded Popen/process-session cleanup, cwd=qualified tree.
No target imports or execution were performed during Windows preparation.
"""

import json
import sys
from pathlib import Path

project = Path.cwd()
assert (project / "src/trader/admin/ctl/paper_clock_binding.py").is_file()
assert len(sys.argv) == 2
export = sys.argv[1]
assert export in (
    "native_paper_market_bundle_values",
    "is_native_paper_market_bundle",
    "native_paper_market_owned_reader",
)
sys.path.insert(0, str(project / "src"))

import trader.admin.ctl.paper_clock_binding as binding  # noqa: E402

assert "trader.admin.ctl.market_source" not in sys.modules
assert "trader.sys.service.paper_clock" not in sys.modules
assert "trader.sys.service.paper_funding" not in sys.modules
original = getattr(binding, export)
calls = 0


def donated(_value: object) -> object:
    global calls  # noqa: PLW0603 -- Fresh-child bounded side-effect counter.
    calls += 1
    raise RuntimeError("E11_PREFIRSTIMPORT_DONATED_PUBLIC_EXPORT")


setattr(binding, export, donated)
refusal: str | None = None
cause: str | None = None
observed_type: type[BaseException] | None = None
cause_type: type[BaseException] | None = None
try:
    from trader.admin.ctl.market_source import BinanceMarketSource  # noqa: E402
    from trader.sys.service.paper_clock import NativePaperClockBundle  # noqa: E402

    shell = object.__new__(NativePaperClockBundle)
    if export == "native_paper_market_owned_reader":
        # Import this actual consumer AFTER replacing the defining public export.
        from trader.sys.service.paper_funding import (  # noqa: E402
            PaperFundingUnavailableError,
            _bundle_reader,
        )

        try:
            _bundle_reader(shell)
        except PaperFundingUnavailableError as error:
            refusal = str(error)
            observed_type = type(error)
            cause = None if error.__cause__ is None else str(error.__cause__)
            cause_type = None if error.__cause__ is None else type(error.__cause__)
    else:
        try:
            BinanceMarketSource(shell)
        except RuntimeError as error:
            refusal = str(error)
            observed_type = type(error)
finally:
    setattr(binding, export, original)

print(
    json.dumps(
        {"export": export, "donated_calls": calls, "refusal": refusal, "cause": cause},
        sort_keys=True,
    )
)
assert calls == 0, "donated public export ran before original construction refusal"
if export == "native_paper_market_owned_reader":
    assert observed_type is PaperFundingUnavailableError
    assert refusal == "PAPER_FUNDING_ORIGINAL_PUBLIC_OWNERS_REQUIRED"
    assert cause_type is RuntimeError
    assert cause == "PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED"
else:
    assert observed_type is RuntimeError
    assert refusal == "PAPER_CLOCK_ORIGINAL_CONSTRUCTION_REQUIRED"
