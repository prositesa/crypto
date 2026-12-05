"""Bounded static checks only; never import or run product/test code."""

import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent
AUTHOR = ROOT.parent / "p13-resume-20261202"
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
PYTHON = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
checks = []


def run(label: str, argv: list[str], source: str | None = None) -> None:
    print(json.dumps({"start": label}), flush=True)
    try:
        result = subprocess.run(
            argv,
            cwd=AUTHOR,
            input=source,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=120,
        )
        record = {"label": label, "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    except subprocess.TimeoutExpired as error:
        # subprocess.run kills and waits for its direct child before returning this error.
        record = {"label": label, "timeout": True, "stdout": str(error.stdout or ""), "stderr": str(error.stderr or "")}
    checks.append(record)
    print(json.dumps(record), flush=True)


for item in manifest["files"]:
    name = item["path"]
    raw = (ROOT / "afterimages" / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["after_sha256"], name
    compile(raw.decode("utf-8"), name, "exec")
    run("ruff:" + name, [RUFF, "check", "--no-cache", "--output-format", "concise", "--stdin-filename", name, "-"], raw.decode("utf-8"))
run("format", [RUFF, "format", "--check", "--no-cache", "--config", str(AUTHOR / "pyproject.toml"), *[str(ROOT / "afterimages" / item["path"]) for item in manifest["files"]]])
args = [PYTHON, "-m", "mypy", "--no-incremental", "--follow-imports=silent", "--cache-dir", "nul", "--no-sqlite-cache"]
existing = [item["path"] for item in manifest["files"] if item["before_git_blob"]]
for name in existing:
    args += ["--shadow-file", name, str(ROOT / "afterimages" / name)]
args += existing
args += [str(ROOT / "afterimages" / item["path"]) for item in manifest["files"] if not item["before_git_blob"]]
run("mypy4", args)
for item in manifest["files"]:
    assert hashlib.sha256((ROOT / "afterimages" / item["path"]).read_bytes()).hexdigest() == item["after_sha256"], item["path"]
report = {"status": "PROPOSAL_UNAPPLIED", "source_unchanged": True, "source_import_execution": False, "tests": "UNRUN", "compile": "PASS", "checks": checks}
(ROOT / "static-validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"terminal": True, "checks": [{"label": item["label"], "exit_code": item.get("exit_code"), "timeout": item.get("timeout", False)} for item in checks]}), flush=True)
