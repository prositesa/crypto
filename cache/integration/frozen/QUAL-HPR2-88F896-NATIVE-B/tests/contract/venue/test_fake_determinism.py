"""Three actual child processes honour PYTHONHASHSEED; equal trace bytes are the oracle.

The trace holds the FakeBinance, FakeBybit and FakeOKX scenarios (E6, mv-design MV11).
"""

import json
import os
import subprocess
import sys
from pathlib import Path


def test_wire_truth_is_identical_under_three_actual_hash_seeds() -> None:
    root = Path(__file__).resolve().parents[3]
    records: list[dict[str, object]] = []
    for seed in ("0", "1", "4242"):
        # Closed child environment, not a copy of the user's runtime credentials.
        child_env = {
            "PYTHONHASHSEED": seed,
            "PYTHONPATH": os.pathsep.join((str(root), str(root / "src"))),
        }
        result = subprocess.run(
            [sys.executable, "-P", "-m", "tests.contract.venue.determinism_child"],
            cwd=root,
            env=child_env,
            capture_output=True,
            timeout=30,
            check=True,
        )
        assert not result.stderr
        record = json.loads(result.stdout)
        assert isinstance(record, dict)
        records.append(record)
    assert len({record["hash_probe"] for record in records}) == 3
    assert len({record["sha256"] for record in records}) == 1
    assert records[0]["trace"] == records[1]["trace"] == records[2]["trace"]
    venues = json.loads(str(records[0]["trace"]))
    assert sorted(venues) == ["binance", "bybit", "okx"]
    assert all(venues[name] for name in venues)
