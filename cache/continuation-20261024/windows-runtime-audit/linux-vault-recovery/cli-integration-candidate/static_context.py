"""Actual-source static context; never import/test product or alter tracked paths."""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = Path(__file__).resolve().parent
CONTEXT = BASE / "static-context"
CONTEXT.mkdir(exist_ok=True)
rows = json.loads((BASE.parent / "cli-integration-proposal/proposal.json").read_bytes())["proposed_ROOT_cli_claim_exact_15_paths"]
for folder in ("src", "tests"):
    for source in (ROOT / folder).rglob("*.py"):
        target = CONTEXT / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copyfile(source, target)
for name in ("pyproject.toml", "mypy.ini"):
    if (ROOT / name).exists():
        shutil.copyfile(ROOT / name, CONTEXT / name)
for parent in [BASE.parent / "format-key-candidate/source", BASE.parent / "transaction-owner-candidate", ROOT / ".cache/continuation-20261024/linux-runtime-reconciliation/process-guard-candidate/source"]:
    for folder in ("src", "tests"):
        if (parent / folder).exists():
            for source in (parent / folder).rglob("*.py"):
                target = CONTEXT / source.relative_to(parent)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
for row in rows:
    target = CONTEXT / row["path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BASE / "source" / row["path"], target)

proof = BASE / "statics-r2"
proof.mkdir(exist_ok=True)
paths = [row["path"] for row in rows]
command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "ruff", "check", "--fix", "--output-format", "json", *paths]
run = subprocess.run(command, cwd=CONTEXT, capture_output=True, text=True, encoding="utf-8")
(proof / "ruff-check-fix.json").write_text(run.stdout, encoding="utf-8")
(proof / "ruff-check-fix.stderr").write_text(run.stderr, encoding="utf-8")
for row in rows:
    shutil.copyfile(CONTEXT / row["path"], BASE / "source" / row["path"])
details = json.loads(run.stdout) if run.stdout.startswith("[") else []
summary = {"exit_code": run.returncode, "diagnostics": [{"path": str(Path(d["filename"]).relative_to(CONTEXT)), "code": d["code"], "line": d["location"]["row"], "message": d["message"]} for d in details]}
(proof / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2))
