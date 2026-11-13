"""Preserve all cache preparation results; no product imports or runtime tests."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

evidence = Path(__file__).parent
work = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
logical = ["src/trader/store/repos/paper_risk.py", "src/trader/store/repos/paper.py", "src/trader/sys/service/paper_primary_effects.py"]
if len(sys.argv) > 2:
    logical = sys.argv[2:]
label = sys.argv[1] if len(sys.argv) > 1 else "E2_STATIC1"
assert not (evidence / (label + ".json")).exists()
receipts = []
for name in logical:
    path = evidence / "candidate" / name
    raw = path.read_bytes()
    archive = evidence / (label + "_raw") / name
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(raw)
    before = hashlib.sha256(raw).hexdigest()
    compile(ast.parse(raw.decode("utf-8")), name, "exec")
    for action in ("imports", "format", "check", "format_check"):
        args = (["check", "--select", "I", "--fix", "--output-format", "json"] if action == "imports" else ["format"] if action == "format" else ["check", "--output-format", "json"] if action == "check" else ["format", "--check"])
        argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "ruff", *args, "--config", str(work / "pyproject.toml"), "--stdin-filename", name, "-"]
        result = subprocess.run(argv, input=raw, cwd=work, capture_output=True, check=False)
        receipts.append({"logical": name, "action": action, "argv": argv, "exit": result.returncode, "before": hashlib.sha256(raw).hexdigest(), "stderr": result.stderr.decode("utf-8"), "findings": json.loads(result.stdout) if action == "check" else None})
        if action in ("imports", "format") and result.returncode == 0:
            raw = result.stdout
            path.write_bytes(raw)
        if action == "imports" and result.returncode != 0:
            break
    receipts[-1]["final_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    receipts[-1]["initial_sha256"] = before
(evidence / (label + ".json")).write_text(json.dumps(receipts, indent=2) + "\n", encoding="utf-8")
print(json.dumps([{"file": r["logical"], "action": r["action"], "exit": r["exit"], "findings": [(f["code"], f["location"]["row"], f["message"]) for f in (r["findings"] or [])]} for r in receipts if r["action"] in ("check", "format_check")]))
raise SystemExit(int(any(r["exit"] != 0 for r in receipts)))
