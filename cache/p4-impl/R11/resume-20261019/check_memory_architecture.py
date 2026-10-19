"""One focused architecture check for the two new R11 application modules."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
FILES = (
    "src/trader/risk/memory_store.py",
    "src/trader/risk/reservations.py",
    "tests/architecture/test_risk_static.py",
    "tests/architecture/test_tripwires.py",
)
CASES = (
    "tests/architecture/test_risk_static.py::test_the_risk_code_has_no_network_chance_clock_environment_or_benchmark",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
    "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",
)


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}


def main():
    folder = HERE / ("memory-architecture-" + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    before = hashes()
    child = """
import json, platform, sys
from pathlib import Path
sys.path[:0] = [str(Path.cwd() / 'src'), str(Path.cwd())]
assert platform.python_version() == '3.14.6' and sys.platform == 'win32'
import pytest
class Proof:
    def pytest_collection_finish(self, session):
        collected = [item.nodeid for item in session.items]
        assert collected == json.loads(sys.argv[2])
        Path(sys.argv[1]).write_text(json.dumps({'python':sys.version,'collected':collected},indent=2),encoding='utf-8')
raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','--basetemp='+sys.argv[3],'--junitxml='+sys.argv[4],*json.loads(sys.argv[2])],plugins=[Proof()]))
"""
    command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-B", "-c", child,
               str(folder / "collection.json"), json.dumps(CASES), str(folder / "tmp"),
               str(folder / "tests.xml")]
    error = None
    done = None
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="backslashreplace", timeout=60, check=False)
        (folder / "stdout.txt").write_text(done.stdout, encoding="utf-8")
        (folder / "stderr.txt").write_text(done.stderr, encoding="utf-8")
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
        if isinstance(exc, subprocess.TimeoutExpired):
            for label, output in (("stdout", exc.stdout), ("stderr", exc.stderr)):
                if isinstance(output, bytes):
                    output = output.decode("utf-8", errors="backslashreplace")
                (folder / (label + ".txt")).write_text(output or "", encoding="utf-8")
    after = hashes()
    counts = None
    if (folder / "tests.xml").is_file():
        tree = ET.parse(folder / "tests.xml")
        counts = {"tests": len(tree.findall(".//testcase")),
                  **{key: len(tree.findall(".//" + tag)) for key, tag in
                     (("failures", "failure"), ("errors", "error"), ("skipped", "skipped"))}}
    passed = (error is None and done is not None and done.returncode == 0 and before == after
              and counts == {"tests": 3, "failures": 0, "errors": 0, "skipped": 0})
    receipt = {"scope": "three existing architecture source checks for new R11 memory/factory; no phase acceptance",
               "command": command, "before": before, "after": after, "error": error,
               "exit": None if done is None else done.returncode, "counts": counts, "passed": passed}
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps({"receipt": str(folder / "receipt.json"), "passed": passed}))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
