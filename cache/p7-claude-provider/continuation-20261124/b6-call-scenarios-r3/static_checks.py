"""Run development tools only, with all artifacts retained under this CACHE owner."""

import ast
import hashlib
import io
import json
import os
import subprocess
import tarfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p7-claude-provider/continuation-20261124/b6-call-scenarios-r3"
BASE = HERE.parent / "b6-composed-acceptance"
COMMIT = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
RUFF = ROOT / ".venv/Scripts/ruff.exe"
MYPY = ROOT / ".venv/Scripts/mypy.exe"
SHADOW = HERE / "shadow"
environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def command(args: list[str], *, cwd: Path, data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(args, cwd=cwd, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment, check=False)


if not SHADOW.exists():
    archive = command(["git", "archive", "--format=tar", COMMIT, "src", "tests", "scripts", "deploy", "tools", "pyproject.toml"], cwd=ROOT)
    assert archive.returncode == 0, archive.stderr.decode("utf-8")
    SHADOW.mkdir()
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as bundle:
        for member in bundle:
            target = SHADOW / member.name
            assert target.resolve().is_relative_to(SHADOW.resolve())
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                assert member.isfile(), member.name
                stream = bundle.extractfile(member)
                assert stream is not None
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(stream.read())

checks = []
paths = sorted(p.relative_to(HERE / "source").as_posix() for p in (HERE / "source").rglob("*.py"))
for name in paths:
    path = HERE / "source" / name
    result = command([str(RUFF), "format", "--no-cache", "--stdin-filename", name, "-"], cwd=ROOT, data=path.read_bytes())
    assert result.returncode == 0, result.stderr.decode("utf-8")
    path.write_bytes(result.stdout)

# The fixture pin belongs with the actual formatted fixture, never the pre-format text.
fixture_hash = hashlib.sha256((HERE / "source/tests/unit/deploy/test_brain_spawn_helper.py").read_bytes()).hexdigest()
root_control = HERE / "source/scripts/linux_si9_root_control.py"
source = root_control.read_text(encoding="utf-8")
tree = ast.parse(source)
pin_node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "B6_FIXTURE_SHA256" for t in n.targets))
lines = source.splitlines(keepends=True)
lines[pin_node.lineno - 1:pin_node.end_lineno] = [f'B6_FIXTURE_SHA256 = "{fixture_hash}"\n']
root_control.write_text("".join(lines), encoding="utf-8", newline="\n")

baseline = json.loads((BASE / "MANIFEST.json").read_text(encoding="utf-8"))
all_paths = [row["path"] for row in baseline["source_paths"]]
all_paths += [p for p in paths if p not in all_paths]
for name in all_paths:
    proposed = HERE / "source" / name
    origin = proposed if proposed.exists() else BASE / "source" / name
    target = SHADOW / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(origin.read_bytes())

sources = {}
for name in all_paths:
    data = (SHADOW / name).read_bytes()
    parsed = ast.parse(data)
    sources[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "ast": "PARSED"}
    for label, arguments in (
        ("ruff-check", ["check", "--no-cache", "--stdin-filename", name, "--output-format", "json", "-"]),
        ("ruff-format", ["format", "--no-cache", "--stdin-filename", name, "--check", "-"]),
    ):
        result = command([str(RUFF), *arguments], cwd=ROOT, data=data)
        checks.append({"tool": label, "path": name, "exit": result.returncode, "stdout": result.stdout.decode("utf-8"), "stderr": result.stderr.decode("utf-8")})

args = [str(MYPY), "--config-file", "pyproject.toml", "--cache-dir", str(HERE / "mypy-cache"), *all_paths]
result = command(args, cwd=SHADOW)
checks.append({"tool": "mypy-strict-normal-project-config", "command": args, "cwd": str(SHADOW), "exit": result.returncode, "stdout": result.stdout.decode("utf-8"), "stderr": result.stderr.decode("utf-8")})
report = {"format": "p7.b6.regular-calls.static.v1", "base_manifest_sha256": hashlib.sha256((BASE / "MANIFEST.json").read_bytes()).hexdigest(), "base_commit": COMMIT, "static_only": True, "product_imports_or_tests_executed": False, "source": sources, "checks": checks, "verdict": "GREEN" if all(c["exit"] == 0 for c in checks) else "RED"}
(HERE / "STATIC.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"verdict": report["verdict"], "checks": len(checks), "sources": len(sources), "failures": [c for c in checks if c["exit"] != 0]}, indent=2))
