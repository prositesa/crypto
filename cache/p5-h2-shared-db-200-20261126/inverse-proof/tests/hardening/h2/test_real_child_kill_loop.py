"""H2 real-child stress slice; the original in-process adversary remains unchanged.

Two hundred actual pidfd SIGKILLs, two distinct child interpreters per case, a
surviving parent FakeBinance and one request log. Each kill/recovery pair reopens
its exact FULL database inode. Full H2 remains OPEN: one shared financial DB over
all 200 cycles, CP4/4s/repair, real absence settlement, protect-first, clock-jump
and power-loss durability are separate unmet obligations.
"""

from pathlib import Path

import pytest

from tests.integration.execution.test_crash_kill import run_real_campaign


@pytest.mark.soak
def test_two_hundred_actual_child_sigkills_preserve_parent_wire_truth(tmp_path: Path) -> None:
    run_real_campaign(tmp_path, cycles=200)
