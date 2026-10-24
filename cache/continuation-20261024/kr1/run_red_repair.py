"""Run only the root-authorized three failed nodes and affected legacy controls."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-kr1-risk"
OUT = ROOT / ".cache/continuation-20261024/kr1/failed-only-repair"
PYTHON = ROOT / ".venv/Scripts/python.exe"
stage = sys.argv[1]
assert stage in {"before", "after", "property-gate", "guard-after-lint"}
OUT.mkdir(exist_ok=True)
environment = {
    **os.environ,
    "PYTHONPATH": os.pathsep.join((str(WT / "src"), str(WT))),
    "PYTHONDONTWRITEBYTECODE": "1",
}
probe = subprocess.run(
    [str(PYTHON), "-B", "-c", "import trader_domain.risk_inputs as i, trader_domain.risk_money as m, json; print(json.dumps({'inputs':i.__file__,'money':m.__file__}))"],
    cwd=WT,
    env=environment,
    capture_output=True,
    text=True,
    encoding="utf-8",
    check=True,
)
imports = json.loads(probe.stdout)
assert all(Path(path).is_relative_to(WT / "src") for path in imports.values())
nodes = [
    "tests/unit/risk/test_inputs.py::test_no_input_field_has_a_default_or_a_float",
    "tests/unit/risk/test_inputs.py::test_the_input_fields_of_the_example_cover_every_field_of_the_inputs",
    "tests/unit/risk/test_risk_math_properties.py::test_p5_the_venue_rows_meet_their_own_maintenance_at_the_formula_price",
]
if stage == "after":
    nodes += [
        "tests/unit/risk/test_kraken_rows.py::test_new_optional_fields_preserve_legacy_risk_input_bytes",
        "tests/unit/risk/test_settlement.py::test_without_usd_every_legacy_amount_is_returned_byte_identically",
    ]
if stage == "property-gate":
    nodes = nodes[-1:]
if stage == "guard-after-lint":
    nodes = nodes[:1]
command = [
    str(PYTHON), "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
    "--hypothesis-profile=" + ("gate" if stage == "property-gate" else "dev"),
    "--hypothesis-seed=" + ("2026102404" if stage == "property-gate" else "2026102403"),
    f"--basetemp={OUT / (stage + '-temp')}",
    f"--junitxml={OUT / (stage + '.xml')}",
    *nodes,
]
with (OUT / (stage + ".log")).open("w", encoding="utf-8") as log:
    completed = subprocess.run(command, cwd=WT, env=environment, stdout=log, stderr=subprocess.STDOUT)
record = {
    "stage": stage,
    "pytest_exit": completed.returncode,
    "command": command,
    "imported_source": imports,
    "test_sha256": {
        path: hashlib.sha256((WT / path).read_bytes()).hexdigest()
        for path in ("tests/unit/risk/test_inputs.py", "tests/unit/risk/test_risk_math_properties.py")
    },
}
(OUT / (stage + ".json")).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record))
print((OUT / (stage + ".log")).read_text(encoding="utf-8")[-2600:])
