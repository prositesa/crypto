"""Review probe (read-only): VEN-2 iteration forms."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.architecture.rules.sources import scan_text  # noqa: E402
from tests.architecture.test_venue_static import _scan_all  # noqa: E402

LABEL = "src/trader/marketdata/scratch_mv0.py"
for source in [
    "x = list(ContractVenue)\n",
    "x = [*ContractVenue]\n",
    "x = map(str, ContractVenue)\n",
    "x = dict(zip(ContractVenue, ('fapi', 'dapi')))\n",
    "x = reversed(ContractVenue)\n",
    "x = tuple(contract_family.ContractVenue)\n",
    "x = ContractVenue.__members__.values()\n",
]:
    print(f"{source.strip():48s} flagged={bool(scan_text(_scan_all, source, LABEL))}")
