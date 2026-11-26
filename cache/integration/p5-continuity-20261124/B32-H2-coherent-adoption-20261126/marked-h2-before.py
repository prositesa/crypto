"""Original H2 200 actual core deaths on one FULL dispatch DB and surviving venue.

The original SIMULATION ExecEngine fixtures and six-point/outage schedule are
used across independent owned child interpreters. NativeRisk/OMS kill pairs,
filled protection, SafeBox and physical host power loss remain separate evidence.
"""

from pathlib import Path

import pytest

from tests.integration.execution.h2_simulation_campaign import run_original_simulation_campaign


@pytest.mark.soak
def test_two_hundred_actual_child_sigkills_preserve_parent_wire_truth(tmp_path: Path) -> None:
    run_original_simulation_campaign(tmp_path / "original-simulation-200")
