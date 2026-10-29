"""Read-only probe: which import-linter contracts break for leaks through trader.obs (PR #27)."""

import sys
import tempfile
from pathlib import Path

from tests.architecture.rules.linter import build_fixture_project, run_import_linter

CASES = {
    "obs imports sqlite3": {"trader/obs/leak.py": "import sqlite3\n"},
    "obs imports win32cred": {"trader/obs/leak.py": "import win32cred\n"},
    "obs imports hazmat ciphers": {
        "trader/obs/leak.py": "import cryptography.hazmat.primitives.ciphers\n"
    },
    "obs imports trader.execution": {"trader/obs/leak.py": "import trader.execution\n"},
    "obs imports trader_dash": {"trader/obs/leak.py": "import trader_dash\n"},
    "risk imports obs": {"trader/risk/leak.py": "import trader.obs\n"},
    "marketdata imports obs": {"trader/marketdata/leak.py": "import trader.obs\n"},
    "intel imports obs": {"trader/intel/leak.py": "import trader.obs\n"},
    "plans imports obs": {"trader/plans/leak.py": "import trader.obs\n"},
    "agent imports obs": {"trader/agent/leak.py": "import trader.obs\n"},
    "domain imports obs": {"trader_domain/leak.py": "import trader.obs\n"},
    "sbox imports obs": {"trader_safebox/leak.py": "import trader.obs\n"},
}

for label, files in CASES.items():
    with tempfile.TemporaryDirectory(prefix="p27probe-") as tmp:
        run = run_import_linter(build_fixture_project(Path(tmp), files))
        broken = sorted(name for name, verdict in run.verdicts.items() if verdict != "KEPT")
        print(f"{label}: rc={run.returncode} broken={broken}")
sys.stdout.flush()
