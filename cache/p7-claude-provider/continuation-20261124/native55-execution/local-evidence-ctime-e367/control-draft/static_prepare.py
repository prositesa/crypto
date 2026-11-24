"""Static-only additive test preparation; never imports prepared product or tests."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
NAME = "tests/unit/scaffold/test_linux_cli_incident_lock_contract.py"
BASE = "e36773bbba3a79642f21e4544bee3b059f586bd0"
raw = subprocess.run(["git", "show", BASE + ":" + NAME], cwd=ROOT, check=True, capture_output=True).stdout
text = raw.decode().replace("import ast\n", "import ast\nimport errno\n").replace("import stat\n", "import stat\nimport sys\nfrom types import SimpleNamespace\nfrom typing import TYPE_CHECKING, cast\n")
text = text.replace("from scripts import linux_cli_incident_retire as incident\n", "from scripts import linux_cli_incident_retire as incident\n\nif TYPE_CHECKING:\n    from pathlib import Path\n")
text += "\n\n" + (OUT / "append_controls.py").read_text(encoding="utf-8")
ast.parse(text)
ruff = str(ROOT / ".venv/Scripts/ruff.exe")
fixed = subprocess.run([ruff, "check", "--stdin-filename", NAME, "--fix", "-"], cwd=ROOT, input=text.encode(), capture_output=True)
assert fixed.returncode in (0, 1), fixed.stderr
formatted = subprocess.run([ruff, "format", "--stdin-filename", NAME, "-"], cwd=ROOT, input=fixed.stdout, capture_output=True, check=True)
checked = subprocess.run([ruff, "check", "--stdin-filename", NAME, "-"], cwd=ROOT, input=formatted.stdout, capture_output=True)
path = OUT / "source" / NAME
path.parent.mkdir(parents=True, exist_ok=True)
path.write_bytes(formatted.stdout)
record = {"base": BASE, "ast": "PASS", "ruff_exit": checked.returncode, "stdout": checked.stdout.decode(), "stderr": checked.stderr.decode(), "sha256": hashlib.sha256(formatted.stdout).hexdigest(), "runtime": "UNRUN"}
(OUT / "STATIC.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
