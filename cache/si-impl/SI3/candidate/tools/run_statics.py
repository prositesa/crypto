"""SB-SI3-CONS: static checks 3 on the merged candidate tree (ruff check, ruff format --check,
mypy --strict), each with the tree's own pyproject.toml.

  windows  the laptop's .venv tools, cwd = a snapshot of candidate/tree
  linux    the gate runner image (python 3.14, the locked tools), no network, read-only snapshot,
           uid 1000; the same three commands; plus an INFORMATIONAL pass of the tracked HEAD
           hygiene and scope scanners (tests/architecture/rules) over the candidate's src files

Every run gets its own folder evidence/statics/<platform>-run-NNNN with the snapshot pins, the
raw stdout/stderr of each tool and a receipt. The candidate tree is never written.
Run: C:/Python314/python.exe -I run_statics.py windows|linux
"""

import hashlib
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
CRYPTO = CANDIDATE.parents[3]
assert CRYPTO.name == "CRYPTO"
TREE = CANDIDATE / "tree"
VENV = CRYPTO / ".venv" / "Scripts"
WORKTREE = CRYPTO / ".claude" / "worktrees" / "project-status-remaining-dd262f"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
TARGETS = ["src/trader_safebox", "tests/safebox"]
SCANNER_FILES = [
    "tests/__init__.py", "tests/architecture/__init__.py", "tests/architecture/rules/sources.py",
    "tests/architecture/rules/__init__.py", "tests/architecture/rules/hygiene.py",
    "tests/architecture/rules/scope.py", "tests/architecture/rules/imports.py",
    "tests/architecture/rules/clock.py",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pins(base: Path) -> dict[str, str]:
    return {p.relative_to(base).as_posix(): sha(p) for p in sorted(base.rglob("*")) if p.is_file()}


def write(path: Path, value: object) -> None:
    path.write_bytes((json.dumps(value, indent=1) + "\n").encode())


def next_run(platform: str) -> Path:
    base = CANDIDATE / "evidence" / "statics"
    base.mkdir(parents=True, exist_ok=True)
    number = 1 + max([int(p.name.rsplit("-", 1)[1]) for p in base.glob(f"{platform}-run-*")] or [0])
    out = base / f"{platform}-run-{number:04d}"
    out.mkdir()
    return out


def commands(root: str, python_tools: dict[str, str], cache: str) -> list[list[str]]:
    config = f"{root}/pyproject.toml"
    return [
        [python_tools["ruff"], "check", "--no-cache", "--config", config, *TARGETS],
        [python_tools["ruff"], "format", "--check", "--no-cache", "--config", config, *TARGETS],
        [python_tools["mypy"], "--strict", "--config-file", config, "--no-incremental",
         f"--cache-dir={cache}", *TARGETS],
    ]


def windows(out: Path, snapshot: Path) -> dict:
    tools = {"ruff": str(VENV / "ruff.exe"), "mypy": str(VENV / "mypy.exe")}
    rows = []
    for index, command in enumerate(commands(str(snapshot), tools, str(out / "mypy-cache"))):
        done = subprocess.run(command, cwd=snapshot, capture_output=True, check=False, timeout=600)
        (out / f"tool{index}.stdout.txt").write_bytes(done.stdout)
        (out / f"tool{index}.stderr.txt").write_bytes(done.stderr)
        rows.append({"command": command, "exit": done.returncode,
                     "stdout": done.stdout.decode("utf-8", "backslashreplace"),
                     "stderr": done.stderr.decode("utf-8", "backslashreplace")})
    versions = {
        name: subprocess.run([path, "--version"], capture_output=True, check=False)
        .stdout.decode().strip() for name, path in tools.items()
    }
    shutil.rmtree(out / "mypy-cache", ignore_errors=True)
    return {"tools": rows, "versions": versions, "hygiene_scope_informational": None}


INNER = r'''import ast, dataclasses, hashlib, json, os, platform, shutil, subprocess, sys, types
from pathlib import Path
root = Path("/tmp/source"); shutil.copytree("/source", root)
# A Windows bind mount shows every file as 0755; the gate's snapshot writes 0644/0755 (FILE_MODE,
# DIRECTORY_MODE). Normalise the same way, or ruff reports EXE002 for every file (run-0001).
for p in [root, *root.rglob("*")]:
    p.chmod(0o755 if p.is_dir() else 0o644)
pins = json.loads(Path("/control/tree-pins.json").read_bytes())
assert all(hashlib.sha256((root / p).read_bytes()).hexdigest() == h for p, h in pins.items())
os.chdir(root)
config = str(root / "pyproject.toml")
targets = ["src/trader_safebox", "tests/safebox"]
commands = [
    ["/opt/venv/bin/ruff", "check", "--no-cache", "--config", config, *targets],
    ["/opt/venv/bin/ruff", "format", "--check", "--no-cache", "--config", config, *targets],
    ["/opt/venv/bin/mypy", "--strict", "--config-file", config, "--no-incremental",
     "--cache-dir=/tmp/mypy", *targets],
]
rows = []
for command in commands:
    done = subprocess.run(command, capture_output=True, check=False)
    rows.append({"command": command, "exit": done.returncode,
                 "stdout": done.stdout.decode("utf-8", "backslashreplace"),
                 "stderr": done.stderr.decode("utf-8", "backslashreplace")})
versions = {n: subprocess.run(["/opt/venv/bin/" + n, "--version"], capture_output=True).stdout.decode().strip()
            for n in ("ruff", "mypy")}
# Informational only: the tracked HEAD hygiene/scope/clock scanners over the candidate's src files.
scan = {"error": None, "findings": []}
try:
    scanners = Path("/tmp/scanners"); shutil.copytree("/scanners", scanners)
    sys.path[:0] = [str(scanners)]
    meta = types.ModuleType("tests.conftest"); meta.PROJECT_ROOT = root
    meta.TESTS_ROOT = root / "tests"
    sys.modules["tests.conftest"] = meta
    from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
    from tests.architecture.rules.scope import scan_scope_law
    from tests.architecture.rules import clock as clockrules
    for path in sorted(p.relative_to(root).as_posix() for p in (root / "src").rglob("*.py")):
        text = (root / path).read_text(encoding="utf-8"); tree = ast.parse(text, filename=path)
        for name, items in (("HYG-import-time", scan_import_time_state(tree, path)),
                            ("SCOPE", scan_scope_law(tree, path)),
                            ("HYG-suppressions", scan_suppressions(text, path))):
            for item in items:
                scan["findings"].append({"scanner": name, "path": path,
                                         "finding": dataclasses.asdict(item) if dataclasses.is_dataclass(item) else repr(item)})
        host = getattr(clockrules, "scan_host_clock", None)
        if host is not None:
            for item in host(tree, path):
                scan["findings"].append({"scanner": "CLK", "path": path,
                                         "finding": dataclasses.asdict(item) if dataclasses.is_dataclass(item) else repr(item)})
except Exception as exc:  # informational pass: record, never hide
    scan["error"] = f"{type(exc).__name__}: {exc}"
print("SI3_CONS_STATICS " + json.dumps({"tools": rows, "versions": versions,
      "python": sys.version, "machine": platform.machine(), "uid": os.getuid(),
      "hygiene_scope_informational": scan}, sort_keys=True))
'''


def linux(out: Path, snapshot: Path) -> dict:
    scanners = out / "scanners"
    for relative in SCANNER_FILES:
        target = scanners / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(WORKTREE / relative, target)
    write(out / "scanner-pins.json", pins(scanners))
    (out / "run_inner.py").write_bytes(INNER.encode())
    command = [
        "docker", "run", "--rm", "--pull=never", "--name", "si3-cons-statics-" + uuid.uuid4().hex[:10],
        "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000",
        "--memory", "2g", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
        "--mount", f"type=bind,source={snapshot},target=/source,readonly",
        "--mount", f"type=bind,source={scanners},target=/scanners,readonly",
        "--mount", f"type=bind,source={out},target=/control,readonly",
        "--workdir", "/tmp", "--env", "LC_ALL=C.UTF-8", "--env", "HOME=/tmp",
        "--entrypoint", "/opt/venv/bin/python", IMAGE, "-I", "-B", "/control/run_inner.py",
    ]
    done = subprocess.run(command, capture_output=True, check=False, timeout=900)
    (out / "stdout.txt").write_bytes(done.stdout)
    (out / "stderr.txt").write_bytes(done.stderr)
    proof = None
    for line in done.stdout.splitlines():
        if line.startswith(b"SI3_CONS_STATICS "):
            proof = json.loads(line.split(b" ", 1)[1])
    if proof is None:
        return {"tools": [], "container_exit": done.returncode, "error": "no result line",
                "command": command}
    proof["container_exit"] = done.returncode
    proof["command"] = command
    proof["image"] = IMAGE
    return proof


def main() -> int:
    platform = sys.argv[1] if len(sys.argv) == 2 else ""
    if platform not in ("windows", "linux"):
        print("usage: run_statics.py windows|linux", file=sys.stderr)
        return 2
    tree_pins = json.loads((CANDIDATE / "tree-pins.json").read_bytes())
    assert pins(TREE) == tree_pins, "candidate tree differs from tree-pins.json"
    out = next_run(platform)
    snapshot = out / "source"
    shutil.copytree(TREE, snapshot)
    write(out / "tree-pins.json", tree_pins)
    result = windows(out, snapshot) if platform == "windows" else linux(out, snapshot)
    assert pins(snapshot) == tree_pins and pins(TREE) == tree_pins, "a tool changed the tree"
    exits = [row["exit"] for row in result["tools"]]
    receipt = {
        "task": "SB-SI3-CONS statics 3",
        "platform": platform,
        "runner_sha256": sha(Path(__file__)),
        "tree_pins_sha256": sha(CANDIDATE / "tree-pins.json"),
        "tree_unchanged": True,
        "exits": exits,
        "green": exits == [0, 0, 0],
        **result,
    }
    write(out / "receipt.json", receipt)
    shutil.rmtree(snapshot)
    print(json.dumps({"receipt": str(out / "receipt.json"), "sha256": sha(out / "receipt.json"),
                      "exits": exits, "green": receipt["green"],
                      "tool_stdout": [r["stdout"].strip()[-200:] for r in result["tools"]],
                      "informational": result.get("hygiene_scope_informational")}, indent=1))
    return 0 if receipt["green"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
