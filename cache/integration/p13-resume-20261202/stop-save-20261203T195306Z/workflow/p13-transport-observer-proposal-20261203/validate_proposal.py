"""Static inspection of cache afterimages; no product imports or tests."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AUTHOR = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO/.cache/integration/p13-resume-20261202")
BASE = "dde46a2dd2cd93e32942a7f833fb29f41920cb9c"
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
PYTHON = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"


def call(args, source=None):
    result = subprocess.run(args, cwd=AUTHOR, input=source, text=True, encoding="utf-8", capture_output=True)
    return {"argv": args, "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}


manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
checks = []
for item in manifest["files"]:
    name = item["path"]
    raw = (ROOT / "afterimages" / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["after_sha256"]
    source = raw.decode("utf-8")
    compile(source, name, "exec")
    checks.append(call([RUFF, "check", "--no-cache", "--output-format", "concise", "--stdin-filename", name, "-"], source))
checks.append(call([RUFF, "format", "--check", "--no-cache", "--config", str(AUTHOR / "pyproject.toml"), *[str(ROOT / "afterimages" / item["path"]) for item in manifest["files"]]]))

http_name = "src/trader/adapters/base/transport/httpx2_transport.py"
old = subprocess.check_output(["git", "-C", str(AUTHOR), "show", f"{BASE}:{http_name}"]).decode("utf-8")
new = (ROOT / "afterimages" / http_name).read_text(encoding="utf-8")
old_cls = next(n for n in ast.parse(old).body if isinstance(n, ast.ClassDef) and n.name == "Httpx2Transport")
new_cls = next(n for n in ast.parse(new).body if isinstance(n, ast.ClassDef) and n.name == "Httpx2Transport")
untouched = []
for node in old_cls.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name not in {"send", "send_in_session"}:
        other = next(n for n in new_cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == node.name)
        assert ast.dump(node, include_attributes=False) == ast.dump(other, include_attributes=False), node.name
        untouched.append(node.name)

args = [PYTHON, "-m", "mypy", "--no-incremental", "--follow-imports=silent", "--cache-dir", "nul"]
existing = [item["path"] for item in manifest["files"] if item["before_git_blob"]]
for name in existing:
    args += ["--shadow-file", name, str(ROOT / "afterimages" / name)]
args += existing
args += [str(ROOT / "afterimages" / item["path"]) for item in manifest["files"] if not item["before_git_blob"]]
checks.append(call(args))
checks.append(call(["git", "apply", "--check", str(ROOT / "native-observer.patch")]))

source_unchanged = []
for item in manifest["files"]:
    path = AUTHOR / item["path"]
    if item["before_git_blob"]:
        current = subprocess.check_output(["git", "-C", str(AUTHOR), "hash-object", item["path"]]).decode().strip()
        assert current == item["before_git_blob"], item["path"]
        source_unchanged.append(item["path"])
    else:
        assert not path.exists(), item["path"]

for name in (
    "src/trader/adapters/base/transport/factory.py",
    "src/trader/adapters/base/transport/wire.py",
    "src/trader/sys/service/paper_service.py",
    "src/trader/sys/service/paper_clock.py",
):
    expected = subprocess.check_output(["git", "-C", str(AUTHOR), "rev-parse", f"{BASE}:{name}"]).decode().strip()
    current = subprocess.check_output(["git", "-C", str(AUTHOR), "hash-object", name]).decode().strip()
    assert current == expected, name
    source_unchanged.append(name)

report = {"status": "PROPOSAL_UNAPPLIED", "tests": "UNRUN", "source_import_execution": False, "compile": "PASS", "checks": checks, "httpx_unchanged_methods": untouched, "constructor_factory_security_unchanged": True, "author_files_unchanged": source_unchanged}
(ROOT / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"compile": "PASS", "checks": [{"tool": item["argv"][0], "exit_code": item["exit_code"], "output": item["stdout"] + item["stderr"]} for item in checks], "unchanged_httpx_methods": len(untouched)}, ensure_ascii=False))
