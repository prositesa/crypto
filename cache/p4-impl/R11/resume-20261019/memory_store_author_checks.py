"""Narrow author checks; every invocation preserves its original candidate."""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[4]
BASE = pathlib.Path(__file__).resolve().parent
FILES = ("src/trader/risk/memory_store.py", "tests/unit/risk/test_memory_store.py")


def main():
    mode = sys.argv[1]
    out = BASE / ("memory-store-" + mode + "-" + uuid.uuid4().hex)
    out.mkdir()
    sources = {}
    for name in FILES:
        data = (ROOT / name).read_bytes()
        dest = out / pathlib.Path(name).name
        dest.write_bytes(data)
        sources[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    py = str(ROOT / ".venv/Scripts/python.exe")
    if mode == "statics":
        commands = [
            [py, "-I", "-m", "ruff", "format", *FILES],
            [py, "-I", "-m", "ruff", "check", *FILES],
            [py, "-I", "-m", "mypy", "--strict", FILES[0]],
        ]
    elif mode == "pytest":
        code = "import sys;sys.path[:0]=['src','.'];import pytest;raise SystemExit(pytest.main(sys.argv[1:]))"
        commands = [[py, "-I", "-B", "-X", "utf8", "-c", code,
                     FILES[1], "--basetemp", str(out / "tmp"), "--junitxml", str(out / "tests.xml")]]
    else:
        raise ValueError(mode)
    result = {"mode": mode, "sources_before": sources, "commands": [], "scope": "author focused only"}
    env = dict(os.environ, HYPOTHESIS_PROFILE="gate", PYTHONDONTWRITEBYTECODE="1")
    for index, argv in enumerate(commands):
        run = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
        (out / f"command-{index}.stdout.txt").write_text(run.stdout, encoding="utf-8")
        (out / f"command-{index}.stderr.txt").write_text(run.stderr, encoding="utf-8")
        result["commands"].append({"argv": argv, "exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr})
    result["sources_after"] = {name: {"sha256": hashlib.sha256((ROOT/name).read_bytes()).hexdigest(), "bytes": (ROOT/name).stat().st_size} for name in FILES}
    (out / "receipt.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(out)
    for item in result["commands"]:
        print(item["exit_code"], item["stdout"], item["stderr"])


if __name__ == "__main__":
    main()
