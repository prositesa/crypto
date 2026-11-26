"""H2 real-child stress slice; the original in-process adversary remains unchanged.

Two hundred actual pidfd SIGKILLs, two distinct child interpreters per case, a
surviving parent FakeBinance and one request log. Each kill/recovery pair reopens
the SAME FULL database inode throughout all200 cycles, with exact prior rows
and financial/audit prefixes retained. Native absence/quarantine settlement is
currently unavailable, so this original acceptance remains RED, not waived.
Full H2 CP4/4s/repair/protect-first/clock/power obligations remain OPEN.
"""

from pathlib import Path

import pytest

from tests.integration.execution.test_crash_kill import run_shared_campaign


@pytest.mark.soak
def test_two_hundred_actual_child_sigkills_preserve_parent_wire_truth(tmp_path: Path) -> None:
    run_shared_campaign(tmp_path, cycles=200)
