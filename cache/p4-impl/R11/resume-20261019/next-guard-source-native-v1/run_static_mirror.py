"""Pin and type-check cache candidates without importing or editing product code."""

import argparse
import ast
import datetime
import hashlib
import json
import shutil
import subprocess
from pathlib import Path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", required=True)
    parser.add_argument("--inputs-sha256", required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    inputs = Path(args.inputs).resolve()
    assert digest(inputs) == args.inputs_sha256
    plan = json.loads(inputs.read_text(encoding="utf-8"))
    assert plan["status"] == "CACHE_ONLY_STATIC_INPUTS"
    before = {row["path"]: digest(root / row["path"]) for row in plan["actualProtected"]}
    assert all(before[row["path"]] == row["sha256"] for row in plan["actualProtected"])
    rows = plan["candidates"]
    assert len({row["canonical"] for row in rows}) == len(rows)
    assert all(digest(root / row["candidate"]) == row["sha256"] for row in rows)
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%S%fZ")
    output = inputs.parent / ("combined-statics-" + stamp)
    output.mkdir()
    mirror = output / "mirror"
    mirror.mkdir()
    shutil.copy2(root / "pyproject.toml", mirror / "pyproject.toml")
    for directory in ("src", "tests"):
        for source in (root / directory).rglob("*.py"):
            target = mirror / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
    for row in rows:
        data = (root / row["candidate"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == row["sha256"]
        ast.parse(data)
        target = mirror / row["canonical"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    targets = plan["targets"]
    assert set(targets).issubset({row["canonical"] for row in rows})
    python = str(root / ".venv/Scripts/python.exe")
    commands = (
        [python, "-I", "-m", "ruff", "check", "--config", "pyproject.toml", *targets],
        [python, "-I", "-m", "ruff", "format", "--check", "--config", "pyproject.toml", *targets],
        [python, "-I", "-m", "mypy", "--strict", "--follow-imports=silent", *targets],
    )
    results = []
    for index, argv in enumerate(commands):
        completed = subprocess.run(argv, cwd=mirror, capture_output=True, check=False)
        stdout, stderr = output / f"{index}.stdout", output / f"{index}.stderr"
        stdout.write_bytes(completed.stdout)
        stderr.write_bytes(completed.stderr)
        results.append({
            "argv": argv, "exit": completed.returncode,
            "stdout": str(stdout), "stdoutSha256": digest(stdout),
            "stderr": str(stderr), "stderrSha256": digest(stderr),
        })
    after = {row["path"]: digest(root / row["path"]) for row in plan["actualProtected"]}
    candidates_unchanged = all(digest(root / row["candidate"]) == row["sha256"] for row in rows)
    receipt = {
        "status": "PASS" if all(r["exit"] == 0 for r in results) and before == after and candidates_unchanged else "RED",
        "inputs": str(inputs), "inputsSha256": args.inputs_sha256,
        "actualBefore": before, "actualAfter": after,
        "actualProtectedUnchanged": before == after,
        "candidatesUnchanged": candidates_unchanged,
        "results": results, "productImports": False, "functionalTests": False,
    }
    path = output / "receipt.json"
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(path), "sha256": digest(path), "status": receipt["status"],
                      "exits": [r["exit"] for r in results]}, ensure_ascii=True))


if __name__ == "__main__":
    main()
