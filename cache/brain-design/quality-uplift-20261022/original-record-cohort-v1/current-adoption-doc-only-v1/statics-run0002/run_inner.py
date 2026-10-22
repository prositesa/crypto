"""Normalize copied file modes as the original runner did; execute static tools only."""

import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys


assert platform.python_version() == "3.14.8"
assert platform.machine() == "x86_64"
assert os.getuid() == os.getgid() == 1000
assert os.path.expanduser("~") == "/home/tester"
source = Path("/tmp/source")
shutil.copytree("/prototype", source)
for path in source.rglob("*"):
    path.chmod(0o755 if path.is_dir() else 0o644)
source.chmod(0o755)
pins = json.loads(Path("/control/pins.json").read_bytes())
for relative, expected in pins.items():
    assert hashlib.sha256((source / relative).read_bytes()).hexdigest() == expected
os.chdir(source)
assert sys.argv[1] in ("/opt/venv/bin/ruff", "/opt/venv/bin/mypy")
assert "src/trader_domain/brain_calibration_cohort.py" in sys.argv[2:]
result = subprocess.run(sys.argv[1:], check=False)
for relative, expected in pins.items():
    assert hashlib.sha256((source / relative).read_bytes()).hexdigest() == expected
raise SystemExit(result.returncode)
