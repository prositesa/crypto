"""SB-SI2: apply every mutation of mutations.json to a scratch copy of the overlay, one at a time.

si-design 5.2 mutation discipline: each listed mutation is applied by this scratch script, alone;
the named tests must go RED; the file is restored byte for byte (sha256 checked) and the named
tests of the whole list run GREEN on the restored tree; the list runs ROUNDS times (the verifier
reruns it twice). Nothing outside the scratch copy is edited.

The scratch copy is .cache/claude-85437152/si2/mut/tree (copied fresh from the overlay that
evidence/overlay.json names). Writes .cache/si-impl/SI2/evidence/mutation-run-NNNN/
{plan.json, results.json, <id>-r<round>.txt}.
Run: C:/Python314/python.exe -I run_mutations.py [ROUNDS]
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SI2 = HERE.parent
# The PR #4 worktree, named explicitly (the base checkout's copy of this tool must not use main).
WORKTREE = Path(os.environ.get(
    "SI2_WORKTREE", "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"))
PYTHON = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe")
SCRATCH = WORKTREE / ".cache" / "claude-85437152" / "si2" / "mut"
SUMMARY = re.compile(
    rb"(?m)^(?:=+ )?(?P<text>[0-9]+ (?:passed|failed|errors?|deselected)[^\n]*?) in [0-9.]+s"
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def helpers(doc: dict[str, Any]) -> dict[str, Any]:
    def row(row_id: str) -> dict[str, Any]:
        return next(item for item in doc["rows"] if item["id"] == row_id)

    def spec(row_id: str, name: str) -> dict[str, Any]:
        found: dict[str, Any] = row(row_id)["params"][name]
        return found

    def rule(row_id: str, why: str) -> dict[str, Any]:
        (found,) = [item for item in row(row_id)["rules"] if item["why"].startswith(why)]
        return found

    return {"doc": doc, "row": row, "spec": spec, "rule": rule}


def apply(tree: Path, edit: dict[str, str]) -> None:
    path = tree / edit["file"]
    original = path.read_bytes()
    if edit["type"] == "text":
        text = original.decode("utf-8")
        occurrence = int(edit.get("occurrence", "0"))
        if occurrence:
            start = -1
            for _ in range(occurrence):
                start = text.index(edit["old"], start + 1)
            text = text[:start] + edit["new"] + text[start + len(edit["old"]):]
        else:
            assert text.count(edit["old"]) == 1, (edit["file"], edit["old"][:80])
            text = text.replace(edit["old"], edit["new"])
        path.write_bytes(text.encode("utf-8"))
        return
    doc = json.loads(original.decode("utf-8"))
    exec(edit["python"], helpers(doc))  # noqa: S102 - the scratch driver's own edit list
    path.write_bytes((json.dumps(doc, indent=1, ensure_ascii=True) + "\n").encode("utf-8"))
    assert path.read_bytes() != original, edit["python"]


def pytest(tree: Path, tests: list[str], log: Path) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST", "PYTHON"))}
    env["PYTHONPATH"] = str(tree / "src")
    env["PYTHONUTF8"] = "1"
    done = subprocess.run(
        [str(PYTHON), "-m", "pytest", "-p", "no:cacheprovider", "-q",
         f"--basetemp={SCRATCH / 'basetemp'}", *tests],
        cwd=tree, env=env, capture_output=True, check=False, timeout=900)
    log.write_bytes(done.stdout + b"\n--- stderr ---\n" + done.stderr)
    match = SUMMARY.search(done.stdout)
    return done.returncode, match["text"].decode() if match else "no summary"


def main() -> int:
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    overlay = json.loads((SI2 / "evidence" / "overlay.json").read_bytes())
    source = WORKTREE / overlay["scratch"]
    plan = json.loads((SI2 / "mutations.json").read_bytes())
    tree = SCRATCH / "tree"
    if tree.exists():
        shutil.rmtree(tree)
    shutil.copytree(source, tree, ignore=shutil.ignore_patterns("__pycache__"))
    for relative, digest in overlay["candidate"].items():
        assert sha((tree / relative).read_bytes()) == digest, relative
    base = SI2 / "evidence"
    number = 1 + max([int(p.name.split("-")[2]) for p in base.glob("mutation-run-*")] or [0])
    out = base / f"mutation-run-{number:04d}"
    out.mkdir()
    (out / "plan.json").write_bytes(json.dumps(plan, indent=1).encode("utf-8"))
    every_test = sorted({test for item in plan["mutations"] for test in item["tests"]})
    results: dict[str, Any] = {"overlay_commit": overlay["commit"], "rounds": [],
                               "mutations_sha256": sha((SI2 / "mutations.json").read_bytes())}
    code, summary = pytest(tree, every_test, out / "baseline.txt")
    results["baseline"] = {"returncode": code, "summary": summary}
    assert code == 0, f"baseline not GREEN: {summary}"
    for round_number in range(1, rounds + 1):
        round_results = []
        for item in plan["mutations"]:
            files = sorted({edit["file"] for edit in item["edits"]})
            originals = {name: (tree / name).read_bytes() for name in files}
            for edit in item["edits"]:
                apply(tree, edit)
            code, summary = pytest(tree, item["tests"], out / f"{item['id']}-r{round_number}.txt")
            for name, data in originals.items():
                (tree / name).write_bytes(data)
                assert sha((tree / name).read_bytes()) == sha(data)
            killed = code != 0 and ("failed" in summary or "error" in summary)
            round_results.append({"id": item["id"], "killed": killed, "returncode": code,
                                  "summary": summary})
            print(f"round {round_number} {item['id']}: {'KILLED' if killed else 'SURVIVED'} "
                  f"({summary})", flush=True)
        code, summary = pytest(tree, every_test, out / f"restored-r{round_number}.txt")
        results["rounds"].append({"round": round_number, "mutations": round_results,
                                  "restored": {"returncode": code, "summary": summary}})
        assert code == 0, f"restored tree not GREEN: {summary}"
    survivors = [m["id"] for r in results["rounds"] for m in r["mutations"] if not m["killed"]]
    results["survivors"] = survivors
    results["killed_per_round"] = [sum(m["killed"] for m in r["mutations"])
                                   for r in results["rounds"]]
    results["tool_sha256"] = sha(Path(__file__).read_bytes())
    (out / "results.json").write_bytes((json.dumps(results, indent=1) + "\n").encode("utf-8"))
    print(json.dumps({"run": out.name, "killed_per_round": results["killed_per_round"],
                      "total": len(plan["mutations"]), "survivors": survivors}))
    return 1 if survivors else 0


if __name__ == "__main__":
    raise SystemExit(main())
