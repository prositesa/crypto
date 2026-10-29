"""Write r2/summary.json from the round-2 logs and mutation tables (numbers read, not typed).

Usage: python write_summary.py <evidence r2 dir> <head sha>
"""

import json
import pathlib
import re
import sys

R2 = pathlib.Path(sys.argv[1])
HEAD = sys.argv[2]


def gate(log: str) -> dict[str, object]:
    path = R2 / log
    if not path.exists():
        return {"log": log, "status": "NOT RUN"}
    text = path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"^LINUX-GATE-RESULT (\{.*\})\s*$", text, re.M)
    verdict = re.search(r"^(GREEN|RED) (\S+)", text, re.M)
    if not match:
        return {"log": log, "status": "NO RESULT LINE", "tail": text[-400:]}
    result = json.loads(match.group(1))
    step = result["steps"].get("pytest-B", {})
    report = step.get("report", {})
    return {
        "log": log,
        "label": verdict.group(2) if verdict else None,
        "verdict": verdict.group(1) if verdict else None,
        "outcomes": report.get("outcomes"),
        "failed_ids": [f["id"] for f in report.get("failures", [])],
        "seconds": step.get("seconds"),
        "snapshot_files": result["steps"].get("snapshot", {}).get("files"),
    }


def windows(log: str) -> str:
    path = R2 / log
    if not path.exists():
        return "NOT RUN"
    lines = [
        ln
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines()
        if re.search(r"\d+ (passed|failed)", ln)
    ]
    return lines[-1].strip() if lines else "NO SUMMARY"


def mutants() -> dict[str, object]:
    rows: list[dict[str, object]] = []
    for group in ("rec", "cfg", "moj"):
        path = R2 / f"results-{group}.jsonl"
        if path.exists():
            rows += [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines()]
    real = [r for r in rows if not str(r["id"]).startswith("BASELINE")]
    return {
        "script": "r2/mutate.py (old/new text per mutant; scratch trees from git archive of the head)",
        "tables": ["r2/results-rec.jsonl", "r2/results-cfg.jsonl", "r2/results-moj.jsonl"],
        "baselines": {str(r["id"]): r.get("summary") for r in rows if str(r["id"]).startswith("BASELINE")},
        "total": len(real),
        "killed": sum(r["verdict"] == "KILLED" for r in real),
        "survived": [r["id"] for r in real if r["verdict"] == "SURVIVED"],
        "not_applied": [r["id"] for r in real if str(r["verdict"]).startswith("NOT-APPLIED")],
        "rows": {str(r["id"]): f"{r['verdict']}: {r.get('summary')}" for r in real},
    }


summary = {
    "slice": "P9-0-merge round 2 (review findings)",
    "branch": "codex/p9-ensemble",
    "head": HEAD,
    "windows_focused": windows("focused-windows.log"),
    "windows_mypy_strict_whole_tree": windows("mypy-full.log")
    if (R2 / "mypy-full.log").exists()
    else "NOT RUN",
    "linux_focused": gate("focused-linux.log"),
    "linux_broad": gate("broad-linux.log"),
    "mutations": mutants(),
}
mypy = R2 / "mypy-full.log"
if mypy.exists():
    summary["windows_mypy_strict_whole_tree"] = mypy.read_text(encoding="utf-8", errors="replace").strip()
(R2 / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: v for k, v in summary.items() if k != "mutations"}, indent=1))
print(json.dumps({k: v for k, v in summary["mutations"].items() if k != "rows"}, indent=1))
