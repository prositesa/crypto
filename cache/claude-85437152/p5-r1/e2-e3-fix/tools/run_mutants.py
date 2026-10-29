"""Apply each mutant to a scratch overlay copy of trader_domain (OS temp), run tests, record.

The worktree source is never written. Each overlay = full copy of src/trader_domain with one
file mutated; PYTHONPATH = overlay;worktree/src so `trader` still comes from the worktree.
A trial already completed in an earlier output dir (MUT_REUSE) is reused, not re-run.
"""

import concurrent.futures as cf
import hashlib
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fix_mutants  # noqa: E402
import mutants  # noqa: E402

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-13")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
OUT = Path(sys.argv[1])
SELECT = set(sys.argv[2].split(",")) if len(sys.argv) > 2 and sys.argv[2] else None
WORKERS = int(os.environ.get("MUT_WORKERS", "4"))
REUSE = os.environ.get("MUT_REUSE")
SHORT_ROOT = WT / ".tmp-e2e3" / "m5f"
OUT.mkdir(parents=True, exist_ok=True)
SRC = WT / "src" / "trader_domain"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_blob(rel: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(WT), "show", f"HEAD:{rel}"], capture_output=True, check=True
    ).stdout


def run_one(m: dict) -> dict:
    try:
        return _run_one(m)
    except Exception as exc:  # recorded, never hidden
        return {"id": m["id"], "status": "HARNESS_ERROR", "error": repr(exc)[:400]}


def _parse(junit: Path) -> list[dict]:
    kills = []
    root = ET.parse(junit).getroot()
    for case in root.iter("testcase"):
        for tag in ("failure", "error"):
            for node in case.findall(tag):
                msg = (node.get("message") or "").strip().splitlines()
                kills.append({
                    "test": f"{case.get('classname')}::{case.get('name')}",
                    "kind": tag,
                    "message": (msg[0] if msg else "")[:240],
                })
    return kills


def _run_one(m: dict) -> dict:
    mid, fname = m["id"], m["file"]
    rel = f"src/trader_domain/{fname}"
    original = (SRC / fname).read_bytes()
    record = {"id": mid, "file": rel, "what": m["what"], "original_sha256": sha(original)}
    if original != git_blob(rel):
        record["status"] = "ABORT_WORKTREE_NOT_HEAD"
        return record
    text = original.decode("utf-8")
    count = text.count(m["old"])
    record["old_matches"] = count
    if count != 1:
        record["status"] = "NOT_APPLIED"
        return record
    mutated = text.replace(m["old"], m["new"], 1).encode("utf-8")
    record["mutant_sha256"] = sha(mutated)
    tests = m.get("tests") or mutants.TESTS[fname]
    record["tests"] = tests
    junit, log = OUT / f"{mid}.xml", OUT / f"{mid}.log"
    if REUSE and (Path(REUSE) / f"{mid}.xml").exists() and (Path(REUSE) / f"{mid}.log").exists():
        shutil.copy2(Path(REUSE) / f"{mid}.xml", junit)
        shutil.copy2(Path(REUSE) / f"{mid}.log", log)
        record["reused_from"] = REUSE
        text_log = log.read_text(encoding="utf-8")
        record["summary"] = (text_log.strip().splitlines() or [""])[-1]
        record["exit"] = 1 if " failed" in record["summary"] or " error" in record["summary"] else 0
    else:
        overlay = SHORT_ROOT / "ov" / m["short"]
        if overlay.exists():
            shutil.rmtree(overlay)
        shutil.copytree(SRC, overlay / "trader_domain",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (overlay / "trader_domain" / fname).write_bytes(mutated)
        env = dict(os.environ)
        env.update(
            PYTHONPATH=f"{overlay};{WT / 'src'}",
            PYTHONDONTWRITEBYTECODE="1",
            HYPOTHESIS_PROFILE="gate",
        )
        probe = subprocess.run(
            [PY, "-c", f"import trader_domain.{fname[:-3]} as m; print(m.__file__)"],
            cwd=WT, env=env, capture_output=True, text=True,
        )
        record["imported_from"] = probe.stdout.strip() or probe.stderr.strip()[-300:]
        if not record["imported_from"].startswith(str(overlay)):
            record["status"] = "ABORT_OVERLAY_NOT_IMPORTED"
            return record
        cmd = [
            PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=line", "-rfE",
            "--basetemp", str(SHORT_ROOT / "bt" / m["short"]), f"--junitxml={junit}", *tests,
        ]
        done = subprocess.run(cmd, cwd=WT, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=1800)
        log.write_text(done.stdout + done.stderr, encoding="utf-8")
        record["exit"] = done.returncode
        record["summary"] = (done.stdout.strip().splitlines() or [""])[-1]
        shutil.rmtree(overlay, ignore_errors=True)
    kills = _parse(junit) if junit.exists() else []
    record["failures"] = kills
    record["assertion_kills"] = sum(
        1 for k in kills if k["kind"] == "failure" and (
            k["message"].startswith("AssertionError") or k["message"].startswith("assert ")
            or "DID NOT RAISE" in k["message"] or k["message"].startswith("Failed:")
        )
    )
    if record["exit"] == 0:
        record["status"] = "SURVIVED"
    elif record["exit"] == 1 and kills:
        record["status"] = "KILLED"
    else:
        record["status"] = f"OTHER_EXIT_{record['exit']}"
    return record


def main() -> None:
    catalogue = mutants.BASELINE + mutants.NAMED + mutants.OWN + mutants.ROUND2 + fix_mutants.FIXES
    if os.environ.get("MUT_ROUND") == "1":
        catalogue = mutants.BASELINE + mutants.NAMED + mutants.OWN
    if os.environ.get("MUT_ROUND") == "2":
        catalogue = mutants.ROUND2
    if SELECT:
        catalogue = [m for m in catalogue if m["id"] in SELECT]
    for i, m in enumerate(catalogue):
        m["short"] = f"o{i:02d}"
    before = {f: sha((SRC / f).read_bytes()) for f in {m["file"] for m in catalogue}}
    results = []
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for rec in pool.map(run_one, catalogue):
            results.append(rec)
            print(rec["id"], rec.get("status"), rec.get("summary", ""), flush=True)
    after = {f: sha((SRC / f).read_bytes()) for f in before}
    status = subprocess.run(["git", "-C", str(WT), "status", "--porcelain"],
                            capture_output=True, text=True).stdout
    doc = {"worktree_head": subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"],
                                           capture_output=True, text=True).stdout.strip(),
           "source_unchanged": before == after, "git_status_porcelain": status,
           "hypothesis_profile": "gate", "python": PY, "results": results}
    (OUT / "results.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print("source_unchanged", before == after, "git_status_lines", len(status.splitlines()))


if __name__ == "__main__":
    main()
