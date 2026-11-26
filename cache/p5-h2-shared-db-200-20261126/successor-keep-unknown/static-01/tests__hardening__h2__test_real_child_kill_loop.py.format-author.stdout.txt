"""H2 same-DB real200 journal stress; broader original H2 remains OPEN.

One genuine native Risk/OMS CP1 kill/restart, then199 execution-only SENT kills,
each via actual pidfd and a fresh interpreter on the SAME FULL database/inode.
The parent venue/log survive all200. All SENT stay SENT/UNKNOWN; real prior
financial rows are retained, never reset or released to permit the next cycle.
Preapproved execution fixtures are not native Risk or financial200 acceptance.
Repeated native CP1/CP4/repair/protect-first/clock/power/host-boot remain OPEN.
"""

from pathlib import Path

import pytest

from tests.integration.execution.test_crash_kill import run_shared_campaign


@pytest.mark.soak
def test_two_hundred_actual_child_sigkills_preserve_parent_wire_truth(tmp_path: Path) -> None:
    run_shared_campaign(tmp_path, cycles=200)
