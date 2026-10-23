"""Windows evidence on a scratch tree: pytest (project config and the safebox suite's own ini) and
the three statics (ruff check, ruff format --check, mypy --strict) on this packet's sources.

Usage: C:/Python314/python.exe -I run_windows.py PACKET_DIR SCRATCH_TREE RUN_NAME

The scratch tree is only read (the project venv cannot write there); TMP, TEMP, the mypy cache and
the junit reports live under PACKET_DIR. Writes PACKET_DIR/runs/RUN_NAME/ with the raw outputs and
receipt.json (exits, counts, the sha256 of every packet source as found in the tree before and
after). PYTHONPATH points at the tree's src, because the venv's editable install points at the
original checkout; the receipt records which file each module was imported from.
"""

import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

VENV = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts")
TESTS = ("tests/safebox/mail", "tests/safebox/approve")
STATIC_PATHS = (
    "src/trader_safebox/mail",
    "src/trader_safebox/approve",
    "tests/safebox/mail",
    "tests/safebox/approve",
)
MODULES = (
    "trader_safebox.mail.sanitize",
    "trader_safebox.mail.templates",
    "trader_safebox.mail.core_budget",
    "trader_safebox.approve.fingerprints",
)


def pins(packet: Path, tree: Path) -> dict[str, str]:
    source = packet / "source"
    return {
        p.relative_to(source).as_posix(): hashlib.sha256(
            (tree / p.relative_to(source)).read_bytes()
        ).hexdigest()
        for p in sorted(source.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def run(command: list[str], tree: Path, env: dict[str, str], folder: Path, name: str) -> dict:
    done = subprocess.run(command, cwd=tree, env=env, capture_output=True, check=False)
    (folder / f"{name}.stdout.txt").write_bytes(done.stdout)
    (folder / f"{name}.stderr.txt").write_bytes(done.stderr)
    return {
        "name": name,
        "command": command,
        "exit": done.returncode,
        "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(),
        "stderr_sha256": hashlib.sha256(done.stderr).hexdigest(),
    }


def junit(path: Path) -> dict:
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    by_file: dict[str, int] = {}
    for case in cases:
        name = case.get("classname", "").rsplit(".", 1)[-1]
        by_file[name] = by_file.get(name, 0) + 1
    return {
        "cases": len(cases),
        "failures": len(list(root.iter("failure"))),
        "errors": len(list(root.iter("error"))),
        "skipped": len(list(root.iter("skipped"))),
        "cases_by_module": by_file,
    }


def main() -> int:
    packet, tree = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    folder = packet / "runs" / sys.argv[3]
    folder.mkdir(parents=True)
    temp = packet / "tmp"
    temp.mkdir(exist_ok=True)
    env = {
        **os.environ,
        "TMP": str(temp),
        "TEMP": str(temp),
        "PYTHONPATH": str(tree / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
    }
    before = pins(packet, tree)
    python = str(VENV / "python.exe")
    where = [python, "-c", "import importlib,json,sys;print(json.dumps({m: "
             "importlib.import_module(m).__file__ for m in sys.argv[1:]}))", *MODULES]  # fmt: skip
    located = subprocess.run(where, cwd=tree, env=env, capture_output=True, text=True, check=True)
    modules = json.loads(located.stdout)
    assert all(Path(f).resolve().is_relative_to(tree) for f in modules.values()), modules
    steps = []
    project_xml = folder / "pytest-project.xml"
    steps.append(run([python, "-m", "pytest", "-p", "no:cacheprovider", "-q",
                      f"--junitxml={project_xml}", *TESTS], tree, env, folder, "pytest-project"))  # fmt: skip
    suite_xml = folder / "pytest-safebox-ini.xml"
    steps.append(run([python, "-m", "pytest", "-c", "tests/safebox/pytest.ini",
                      "--confcutdir=tests/safebox", "-q", f"--junitxml={suite_xml}", *TESTS],
                     tree, env, folder, "pytest-safebox-ini"))  # fmt: skip
    steps.append(run([str(VENV / "ruff.exe"), "check", "--no-cache", *STATIC_PATHS], tree, env,
                     folder, "ruff-check"))  # fmt: skip
    steps.append(run([str(VENV / "ruff.exe"), "format", "--check", "--no-cache", *STATIC_PATHS],
                     tree, env, folder, "ruff-format"))  # fmt: skip
    steps.append(run([str(VENV / "mypy.exe"), "--strict", "--no-incremental", "--cache-dir",
                      str(temp / "mypy"), *STATIC_PATHS], tree, env, folder, "mypy-strict"))  # fmt: skip
    after = pins(packet, tree)
    receipt = {
        "platform": "win32 (development screen; Linux legs are the authority)",
        "python": subprocess.run([python, "-VV"], capture_output=True, text=True, check=True).stdout.strip(),
        "tree": str(tree),
        "modules_imported_from": modules,
        "steps": steps,
        "pytest_project": junit(project_xml),
        "pytest_safebox_ini": junit(suite_xml),
        "sources_in_tree_before": before,
        "sources_in_tree_after": after,
        "unchanged": before == after,
    }
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    summary = {s["name"]: s["exit"] for s in steps}
    print(json.dumps({"summary": summary, "project": receipt["pytest_project"]["cases"],
                      "safebox_ini": receipt["pytest_safebox_ini"]["cases"]}))  # fmt: skip
    return int(any(s["exit"] != 0 for s in steps) or before != after)


if __name__ == "__main__":
    raise SystemExit(main())
