"""AST/Ruff only; never imports/executes either admin program or product runtime."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

D = Path(__file__).resolve().parent
R = D.parents[1]
S = D / ("static-prefix-r" + sys.argv[1])
S.mkdir(exist_ok=False)
PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
result = []
for name in ("prefix_admin.py", "prefix_native.py"):
    p = D / name
    fmt_args = [PY, "-I", "-m", "ruff", "format", "--stdin-filename", name, "-"]
    formatted = subprocess.run(fmt_args, cwd=R, input=p.read_bytes(), capture_output=True, timeout=90)
    (S / (name + ".format.stderr.txt")).write_bytes(formatted.stderr)
    formatted.check_returncode()
    p.write_bytes(formatted.stdout)
    ast.parse(p.read_bytes())
    args = [PY, "-I", "-m", "ruff", "check", "--no-cache", "--stdin-filename", name, "-"]
    checked = subprocess.run(args, cwd=R, input=p.read_bytes(), capture_output=True, timeout=90)
    (S / (name + ".ruff.stdout.txt")).write_bytes(checked.stdout)
    (S / (name + ".ruff.stderr.txt")).write_bytes(checked.stderr)
    row = {"path": name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "AST": True, "Ruff": checked.returncode, "ruff_args": args, "runtime": False}
    result.append(row)
    if checked.returncode:
        print(name)
        print(checked.stdout.decode("utf-8", "replace"))
(S / "report.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result))
raise SystemExit(int(any(row["Ruff"] for row in result)))
