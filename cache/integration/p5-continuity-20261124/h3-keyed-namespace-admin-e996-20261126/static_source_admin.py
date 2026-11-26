"""Source-only static/render proof; never calls main or RouterLink."""

import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

D = Path(__file__).resolve().parent
R = D.parents[1]
P = D / "source_admin.py"
S = D / ("static-source-r" + sys.argv[1])
S.mkdir(exist_ok=False)
PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
name = "source_admin.py"
fmt = subprocess.run([PY, "-I", "-m", "ruff", "format", "--stdin-filename", name, "-"], input=P.read_bytes(), capture_output=True, cwd=R, timeout=90)
fmt.check_returncode()
P.write_bytes(fmt.stdout)
ast.parse(P.read_bytes())
checked = subprocess.run([PY, "-I", "-m", "ruff", "check", "--no-cache", "--stdin-filename", name, "-"], input=P.read_bytes(), capture_output=True, cwd=R, timeout=90)
(S / "ruff.stdout.txt").write_bytes(checked.stdout)
(S / "ruff.stderr.txt").write_bytes(checked.stderr)
report = {"source_only": True, "runtime": False, "host_AST": True, "host_Ruff": checked.returncode, "host_sha256": hashlib.sha256(P.read_bytes()).hexdigest()}
if not checked.returncode:
    spec = importlib.util.spec_from_file_location("e996_source_render_only", P)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    native = module.program()
    ast.parse(native)
    (D / "source_native_rendered.py").write_text(native, encoding="utf-8", newline="\n")
    cmd = module.command("census")
    units = len(subprocess.list2cmdline(["C:/Windows/System32/OpenSSH/ssh.exe", "172.31.0.5", cmd]).encode("utf-16-le")) // 2 + 1
    assert units < 32767
    report.update(native_AST=True, native_sha256=hashlib.sha256(native.encode()).hexdigest(), native_bytes=len(native.encode()), remote_command_bytes=len(cmd.encode()), sample_windows_utf16_including_NUL=units, target_calls=False)
(S / "report.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report))
if checked.returncode:
    print(checked.stdout.decode("utf-8", "replace"))
raise SystemExit(checked.returncode)
