"""SB-SI1: copy the final verification logs into candidate/evidence/runs/ and write
candidate/evidence/verification.json (what ran, on which overlay, the exact observed numbers).

The logs are written by the runs themselves under <worktree>/.cache/claude-85437152/SI1/ (the
session's scratch); this tool never runs a test. Each log is pinned by sha256; a Linux log's
numbers come from its LINUX-GATE-RESULT line, a Windows log's from pytest's summary line.
Run: C:/Python314/python.exe -I collect_evidence.py
"""

import hashlib
import json
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
WORKTREE = CANDIDATE.parents[3]
assert WORKTREE.name == "project-status-remaining-dd262f", WORKTREE
SCRATCH = WORKTREE / ".cache" / "claude-85437152" / "SI1"
RUNS = CANDIDATE / "evidence" / "runs"
VENV = "C:/Users/NSDAA/CRYPTO/.venv/Scripts"
SUMMARY = re.compile(r"^(?:=+ )?(?P<text>\d+ (?:passed|failed).*? in [\d.]+s)(?: =+)?$", re.M)
GATE = re.compile(r"^LINUX-GATE-RESULT (?P<json>\{.*\})$", re.M)
VERDICT = re.compile(r"^(?P<verdict>GREEN|RED) adhoc: .*$", re.M)
# The known ledger failure (scripts/linux_ledger.json, IMP-3 pywin32 on Linux, owner L7), named by
# the task, with the ledger's fingerprint of how it fails.
KNOWN_LEDGER = {
    "tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries":
    "035b2369db979e3797d6801c5aa5b580e364a3614a25e266a84d92d2eb1e8e47",
}

# (log name in the scratch, what it is, the command, run from)
LOGS = (
    ("win-safebox-overlayvenv-1072c980.log", "Windows focused: tests/safebox on the overlay",
     "overlay-venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=... "
     "tests/safebox (overlay-venv: C:/Python314 venv whose .pth puts the overlay src first and "
     "the shared .venv site-packages second, so the frozen boundary test's `python -I` child "
     "imports the overlay)", "scratch-1072c980"),
    ("win-safebox-1072c980.log", "Windows focused, the instruction's PYTHONPATH form",
     "PYTHONPATH=<overlay>/src " + VENV + "/python.exe -m pytest -q -p no:cacheprovider "
     "--basetemp=... tests/safebox (ENVIRONMENT: the one failure is the frozen boundary test's "
     "`python -I` child, which ignores PYTHONPATH and imports the shared venv's editable "
     "trader_safebox at C:/Users/NSDAA/CRYPTO/src, where no guard package exists)",
     "scratch-1072c980"),
    ("win-guard-durations-1072c980.log", "Windows x64 durations of the two guard test files "
     "(for the ARM spot list)", "overlay-venv/Scripts/python.exe -m pytest -q <file> "
     "--durations=3, once per file", "scratch-1072c980"),
    ("ruff-1072c980.log", "ruff check + ruff format --check (candidate files)",
     VENV + "/ruff.exe check --no-cache <files>; " + VENV + "/ruff.exe format --check "
     "--no-cache <files>", "scratch-1072c980"),
    ("mypy-win-1072c980.log", "mypy --strict (candidate files, win32)",
     "PYTHONPATH=<overlay>/src " + VENV + "/mypy.exe --strict <files>", "scratch-1072c980"),
    ("mypy-linuxplatform-1072c980.log", "mypy --strict --platform linux (candidate files)",
     "PYTHONPATH=<overlay>/src " + VENV + "/mypy.exe --strict --platform linux <files>",
     "scratch-1072c980"),
    ("si2-crosscheck-1072c980.log", "guard tests with SB-SI2's kraken.json in place of the stub",
     "PYTHONPATH=<copy>/src " + VENV + "/python.exe -m pytest -c tests/safebox/pytest.ini "
     "--confcutdir tests/safebox -q tests/safebox/test_guard_rules.py "
     "tests/safebox/frozen/test_guard_properties.py", "si2-crosscheck-1072c980"),
    ("linux-safebox-B-1072c980.log", "Linux focused (x86_64 runner image), leg B",
     "C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- tests/safebox -q "
     "-p no:cacheprovider", "scratch-1072c980"),
    ("linux-broad-B-1072c980.log", "Linux broad (x86_64 runner image), leg B",
     "C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- tests/architecture "
     "tests/safebox -q -p no:cacheprovider", "scratch-1072c980"),
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def numbers(text: str) -> dict[str, object]:
    found: dict[str, object] = {}
    gate = GATE.search(text)
    if gate:
        result = json.loads(gate["json"])
        step = result["steps"].get("pytest-B", {})
        report = step.get("report", {})
        found["linux"] = {
            "machine": result.get("machine"),
            "python": result.get("python"),
            "started_utc": result.get("started_utc"),
            "snapshot_files": result["steps"].get("snapshot", {}).get("files"),
            "pytest_seconds": step.get("seconds"),
            "outcomes": report.get("outcomes"),
            "failures": [f["id"] for f in report.get("failures", [])],
            "fingerprints": [f.get("fingerprint") for f in report.get("failures", [])],
        }
        verdict = VERDICT.search(text)
        found["verdict"] = verdict["verdict"] if verdict else None
        linux = found["linux"]
        assert isinstance(linux, dict)
        known = set(linux["failures"]) <= set(KNOWN_LEDGER)
        found["only_known_ledger_failures"] = known and all(
            KNOWN_LEDGER[i] == p for i, p in zip(linux["failures"], linux["fingerprints"], strict=True)
        )
    summaries = SUMMARY.findall(text)
    if summaries:
        found["summary"] = summaries[-1]
    for marker in ("All checks passed!", "already formatted", "Success: no issues found"):
        lines = [line.strip() for line in text.splitlines() if marker in line]
        if lines:
            found.setdefault("tool", []).append(lines[-1])  # type: ignore[union-attr]
    return found


def main() -> int:
    RUNS.mkdir(parents=True, exist_ok=True)
    scratch_tree = json.loads((CANDIDATE / "evidence" / "scratch-tree.json").read_bytes())
    runs = []
    for name, what, command, cwd in LOGS:
        source = SCRATCH / name
        if not source.exists():
            runs.append({"log": name, "what": what, "status": "MISSING"})
            continue
        shutil.copyfile(source, RUNS / name)
        data = source.read_bytes()
        runs.append({"log": f"evidence/runs/{name}", "sha256": sha(data), "what": what,
                     "command": command, "cwd": f"<scratch>/{cwd}",
                     **numbers(data.decode("utf-8", "replace").replace("\r", ""))})  # fmt: skip
    mutations = {}
    for path in sorted((CANDIDATE / "evidence" / "mutations").glob("*.json")):
        record = json.loads(path.read_bytes())
        mutations[path.stem] = {"sha256": sha(path.read_bytes()), "counts": record["counts"],
                                "catalogue_sha256": record["catalogue_sha256"],
                                "baseline": record["baseline"]["summary"],
                                "after": record["after"]["summary"]}  # fmt: skip
    record = {
        "task": "SB-SI1 verification of the cache draft (no gate: the gates run after adoption)",
        "overlay": {"commit": scratch_tree["commit"], "scratch": scratch_tree["scratch"],
                    "archive_sha256": scratch_tree["archive_sha256"],
                    "candidate_files": len(scratch_tree["overlay"])},  # fmt: skip
        "scratch_root": str(SCRATCH),
        "runs": runs,
        "mutations": mutations,
        "tool_sha256": sha(Path(__file__).read_bytes()),
    }
    out = CANDIDATE / "evidence" / "verification.json"
    out.write_bytes((json.dumps(record, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    print(json.dumps({r["log"]: r.get("summary") or r.get("verdict") or r.get("status")
                      for r in runs}, indent=1))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
