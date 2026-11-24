"""Static development tooling only; no product import or test execution."""

import ast
import hashlib
import io
import json
import os
import subprocess
import tarfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p7-claude-provider/continuation-20261124/b6-special-scenarios-r4/status-admission"
R3 = HERE.parent.parent / "b6-call-scenarios-r3"
R1 = HERE.parent.parent / "b6-composed-acceptance"
BASE = "f6f239c02184088cefeafcc9753ea1f789212484"
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def run(args: list[str], cwd: Path, data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(args, cwd=cwd, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, check=False)


shadow = HERE / "shadow"
if not shadow.exists():
    packed = run(["git", "archive", "--format=tar", BASE, "src", "tests", "scripts", "deploy", "tools", "pyproject.toml"], ROOT)
    assert packed.returncode == 0
    shadow.mkdir()
    with tarfile.open(fileobj=io.BytesIO(packed.stdout), mode="r:") as archive:
        for member in archive:
            path = shadow / member.name
            assert path.resolve().is_relative_to(shadow.resolve())
            if member.isdir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                assert member.isfile()
                content = archive.extractfile(member)
                assert content is not None
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content.read())

assert hashlib.sha256((R3 / "MANIFEST.json").read_bytes()).hexdigest() == "0e1388397941076167835db68be3ecd2c223e5dba584616001b7e55a17dc8d4d"
for packet in (R1, R3):
    manifest = json.loads((packet / "MANIFEST.json").read_text(encoding="utf-8"))
    for row in manifest["source_paths"]:
        data = (packet / "source" / row["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == row["after_sha256"]
        target = shadow / row["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

names = sorted(p.relative_to(HERE / "source").as_posix() for p in (HERE / "source").rglob("*.py"))
ruff = str(ROOT / ".venv/Scripts/ruff.exe")
checks = []
sources = {}
for name in names:
    path = HERE / "source" / name
    formatted = run([ruff, "format", "--no-cache", "--stdin-filename", name, "-"], ROOT, path.read_bytes())
    assert formatted.returncode == 0
    path.write_bytes(formatted.stdout)
    data = path.read_bytes()
    ast.parse(data)
    (shadow / name).parent.mkdir(parents=True, exist_ok=True)
    (shadow / name).write_bytes(data)
    sources[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "AST": "PARSED"}
    for label, arguments in (
        ("ruff-check", ["check", "--no-cache", "--stdin-filename", name, "--output-format", "json", "-"]),
        ("ruff-format", ["format", "--no-cache", "--stdin-filename", name, "--check", "-"]),
    ):
        result = run([ruff, *arguments], ROOT, data)
        checks.append({"tool": label, "path": name, "exit": result.returncode, "stdout": result.stdout.decode("utf-8"), "stderr": result.stderr.decode("utf-8")})
mypy_args = [str(ROOT / ".venv/Scripts/mypy.exe"), "--config-file", "pyproject.toml", "--cache-dir", str(HERE / "mypy-cache"), *names]
result = run(mypy_args, shadow)
checks.append({"tool": "normal-project-strict-mypy", "command": mypy_args, "cwd": str(shadow), "exit": result.returncode, "stdout": result.stdout.decode("utf-8"), "stderr": result.stderr.decode("utf-8")})
report = {"format": "p7.r4.status-admission.static.v1", "base": BASE, "source": sources, "checks": checks, "static_only": True, "product_imports_or_tests_executed": False, "verdict": "GREEN" if all(check["exit"] == 0 for check in checks) else "RED"}
(HERE / "STATIC.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"verdict": report["verdict"], "sources": len(sources), "checks": len(checks), "failures": [check for check in checks if check["exit"] != 0]}, indent=2))
