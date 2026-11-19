"""DIAGNOSTIC ONLY (removed before qualification): the cold-interpreter R12 collection fault.

Runs the same script as tests/architecture/test_ctl_risk_scope.py's cold probe, with the
original risk engine fault labeller wrapped to print the exception it labels. It always
fails so that the captured traceback reaches the leg log.
"""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = (
    "import sys, traceback\n"
    f"sys.path[:0] = {[str(ROOT / 'src'), str(ROOT)]!r}\n"
    "from pathlib import Path\n"
    "from tempfile import TemporaryDirectory\n"
    "from tests.unit.ctl.risk_support import ScenarioRiskWiring,run_risk_check,scenario_intent\n"
    "from trader.risk import engine as native\n"
    "held = native._fault\n"
    "def labelled(intent, stage):\n"
    "    print('DIAG-FAULT stage=' + stage)\n"
    "    print(traceback.format_exc())\n"
    "    return held(intent, stage)\n"
    "native._fault = labelled\n"
    "with TemporaryDirectory() as directory:\n"
    "    path=Path(directory)/'intent.json'\n"
    "    path.write_text(scenario_intent().model_dump_json(),encoding='utf-8')\n"
    "    wiring=ScenarioRiskWiring()\n"
    "    code,out,err=run_risk_check(wiring,['check','--intent',str(path),"
    "'--wait-s','10','--equity','10000'])\n"
    "    print('DIAG-CODE', code)\n"
    "    print('DIAG-NOTES', [r.verdict.gates.notes for r in wiring.results])\n"
    "print('DIAG-MODULES', sorted(m for m in sys.modules if m.startswith('trader.sys')))\n"
)


def test_diag_cold_interpreter_risk_check_fault() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-c", SCRIPT],
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
        timeout=120,
        check=False,
    )
    pytest.fail(f"DIAG rc={result.returncode}\n{result.stdout}\n{result.stderr}")
