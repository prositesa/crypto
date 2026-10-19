"""Focused H1 checks only; invoke after root review and source/test hash freeze."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
SOURCE = "src/trader_domain/risk_reservations.py"
TEST = "tests/unit/risk/test_reservations.py"
PORTS = "src/trader_domain/risk_ports.py"
TARGETS = (SOURCE, TEST, PORTS)
LABEL = "crypto.r11.h1.owner"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_new(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def inventory() -> dict[str, str]:
    raw = subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", "ls-files", "-z"], cwd=ROOT
    )
    tracked = {name for name in raw.decode("utf-8").split("\0") if name}
    base = tracked - {SOURCE, TEST}
    if len(base) != 896:
        raise RuntimeError(f"expected896 tracked base paths; found {len(base)}")
    result = {}
    for name in sorted(tracked | {SOURCE, TEST}):
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"missing or nonregular input: {name}")
        result[name] = sha(path.read_bytes())
    if len(result) != 898:
        raise RuntimeError("complete inventory must contain896base+2new files")
    return result


def captured(command: list[str], timeout: int = 30) -> dict[str, object]:
    done = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="backslashreplace", timeout=timeout, check=False,
    )
    return {"command": command, "exit": done.returncode,
            "stdout": done.stdout, "stderr": done.stderr}


def owned_remove(container: str, token: str) -> dict[str, object]:
    inspected = captured(["docker", "inspect", container])
    if inspected["exit"] != 0:
        raise RuntimeError("cannot verify owned container before removal")
    rows = json.loads(str(inspected["stdout"]))
    if len(rows) != 1 or rows[0]["Id"] != container:
        raise RuntimeError("container identity changed; no removal")
    if rows[0]["Config"]["Labels"].get(LABEL) != token:
        raise RuntimeError("container owner mismatch; no removal")
    if rows[0]["Image"] != IMAGE:
        raise RuntimeError("container image mismatch; no removal")
    result = captured(["docker", "rm", "-f", container])
    if result["exit"] != 0:
        raise RuntimeError("owned container cleanup failed")
    return result


def linux(expected: dict[str, str], folder: Path, token: str, log: object) -> dict[str, object]:
    image = captured(["docker", "image", "inspect", IMAGE])
    if image["exit"] != 0:
        raise RuntimeError("pinned existing image unavailable; no pull permitted")
    image_rows = json.loads(str(image["stdout"]))
    if len(image_rows) != 1 or image_rows[0]["Id"] != IMAGE:
        raise RuntimeError("actual image identity differs")
    write_new(folder / "image.json", image_rows)
    child = r'''
import hashlib,importlib,json,platform,sys
from pathlib import Path
sys.path[:0]=['/repo/src','/repo']
expected=json.loads(sys.argv[1])
assert platform.python_version()=='3.14.8'
assert sys.platform=='linux'
assert Path(sys.executable).resolve()==Path('/opt/venv/bin/python').resolve()
assert sys.dont_write_bytecode
assert sys.pycache_prefix=='/tmp/h1-pycache'
assert not Path(sys.pycache_prefix).exists()
proof={'python':sys.version,'platform':sys.platform,'machine':platform.machine(),'executable':sys.executable,'pycache_prefix':sys.pycache_prefix,'production':{},'collected':[]}
for name,path in [('trader_domain.risk_reservations','src/trader_domain/risk_reservations.py'),('trader_domain.risk_ports','src/trader_domain/risk_ports.py')]:
    module=importlib.import_module(name)
    actual=Path(module.__file__).resolve()
    assert actual==Path('/repo')/path
    digest=hashlib.sha256(actual.read_bytes()).hexdigest()
    assert digest==expected[path]
    proof['production'][name]={'path':str(actual),'sha256':digest}
import pytest
class Proof:
    def pytest_collection_finish(self,session):
        from hypothesis import settings
        active=settings()
        assert active.max_examples==500 and active.derandomize and active.database is None and active.deadline is None
        proof['hypothesis']={'max_examples':active.max_examples,'derandomize':active.derandomize,'database_none':active.database is None,'deadline_none':active.deadline is None}
        for item in session.items:
            path=Path(item.module.__file__).resolve()
            assert path==Path('/repo/tests/unit/risk/test_reservations.py')
            assert hashlib.sha256(path.read_bytes()).hexdigest()==expected['tests/unit/risk/test_reservations.py']
            proof['collected'].append(item.nodeid)
        assert proof['collected']
code=pytest.main(['-q','-p','no:cacheprovider','--basetemp=/tmp/h1-pytest','--junitxml=/evidence/tests.xml','tests/unit/risk/test_reservations.py'],plugins=[Proof()])
proof['pytest_exit']=int(code)
proof['source_hashes_after']={p:hashlib.sha256((Path('/repo')/p).read_bytes()).hexdigest() for p in expected}
assert proof['source_hashes_after']==expected
with Path('/evidence/imports.json').open('x',encoding='utf-8') as stream:json.dump(proof,stream,indent=2)
raise SystemExit(code)
'''
    name = "crypto-r11-h1-" + token
    command = ["docker", "create", "--name", name, "--label", LABEL + "=" + token,
               "--network", "none", "--pull=never", "--tmpfs", "/tmp:rw,mode=1777",
               "--tmpfs", "/repo/.cache:rw,mode=1777", "-e", "HYPOTHESIS_PROFILE=gate",
               "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONHASHSEED=1",
               "-e", "PYTHONUTF8=1", "-e", "TZ=UTC", "-e", "LANG=C.UTF-8",
               "--mount", f"type=bind,source={ROOT},target=/repo,readonly",
               "--mount", f"type=bind,source={folder},target=/evidence", "-w", "/repo",
               IMAGE, "/opt/venv/bin/python", "-I", "-B", "-X",
               "pycache_prefix=/tmp/h1-pycache", "-c", child, json.dumps(expected)]
    write_new(folder / "request.json", {"command": command, "token": token,
              "image": IMAGE, "scope": "one test module;898inputs; no broad gate"})
    try:
        created = captured(command)
    except subprocess.TimeoutExpired:
        recovered = captured(["docker", "inspect", name])
        write_new(folder / "create-timeout-inspect.json", recovered)
        if recovered["exit"] == 0:
            rows = json.loads(str(recovered["stdout"]))
            if len(rows) != 1 or rows[0]["Config"]["Labels"].get(LABEL) != token:
                raise RuntimeError("ambiguous create ownership; no removal")
            write_new(folder / "create-timeout-cleanup.json", owned_remove(rows[0]["Id"], token))
        raise
    write_new(folder / "create.json", created)
    if created["exit"] != 0:
        raise RuntimeError("create failed; no name-based cleanup is authorized")
    container = str(created["stdout"]).strip()
    if not re.fullmatch(r"[0-9a-f]{64}", container):
        raise RuntimeError("create did not return an exact owned container ID")
    result: dict[str, object] = {"container_id": container}
    try:
        done = subprocess.run(["docker", "start", "-a", container], cwd=ROOT,
                              stdout=log, stderr=subprocess.STDOUT, timeout=330, check=False)
        result["exit"] = done.returncode
    finally:
        try:
            result["cleanup"] = owned_remove(container, token)
        finally:
            write_new(folder / "container.json", result)
    proof = json.loads((folder / "imports.json").read_bytes())
    tree = ET.parse(folder / "tests.xml")
    cases = list(tree.iter("testcase"))
    counts = {key: len(tree.findall(".//" + tag)) for key, tag in
              [("failures", "failure"), ("errors", "error"), ("skipped", "skipped")]}
    counts["tests"] = len(cases)
    result["junit_counts"] = counts
    result["collected_nodeids"] = proof["collected"]
    result["complete"] = (result["exit"] == 0 and proof["pytest_exit"] == 0
                          and counts["tests"] == len(proof["collected"]) > 0
                          and counts["failures"] == counts["errors"] == counts["skipped"] == 0)
    return result


def statics(folder: Path, log: object) -> dict[str, object]:
    ruff = str(ROOT / ".venv/Scripts/ruff.exe")
    mypy = str(ROOT / ".venv/Scripts/mypy.exe")
    commands = [[ruff, "--version"], [mypy, "--version"],
                [ruff, "check", "--no-cache", *TARGETS],
                [ruff, "format", "--check", "--no-cache", *TARGETS],
                [mypy, "--strict", "--cache-dir", str(folder / "mypy-cache"), *TARGETS]]
    results = []
    for command in commands:
        result = captured(command, 180)
        results.append(result)
        log.write(json.dumps(result) + "\n")
        log.flush()
    write_new(folder / "static-tools.json", results)
    return {"steps": results, "complete": all(x["exit"] == 0 for x in results)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("leg", choices=["linux", "statics"])
    for name in ["source", "test", "ports"]:
        parser.add_argument("--" + name + "-sha256", required=True)
    args = parser.parse_args()
    expected = dict(zip(TARGETS, [args.source_sha256, args.test_sha256, args.ports_sha256], strict=True))
    if not all(re.fullmatch(r"[0-9a-f]{64}", h) for h in expected.values()):
        raise RuntimeError("all reviewed SHA256 pins are required")
    before = inventory()
    if any(before[p] != h for p, h in expected.items()):
        raise RuntimeError("reviewed source/test/ports pins differ; nothing run")
    token = uuid.uuid4().hex
    folder = HERE / ("h1-" + args.leg + "-" + token)
    folder.mkdir(exist_ok=False)
    started = datetime.now(timezone.utc).isoformat()
    result: dict[str, object] = {}
    error = None
    try:
        with (folder / "run.log").open("x", encoding="utf-8", newline="\n") as log:
            result = linux(expected, folder, token, log) if args.leg == "linux" else statics(folder, log)
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    try:
        after = inventory()
    except Exception as exc:
        after = None
        error = {"type": type(exc).__name__, "message": str(exc)}
    complete = bool(result.get("complete")) and error is None and before == after
    receipt = {"schema": "r11-h1-focused-v1", "started_utc": started,
               "finished_utc": datetime.now(timezone.utc).isoformat(), "leg": args.leg,
               "helper_sha256": sha(Path(__file__).read_bytes()), "expected": expected,
               "hashes_before": before, "hashes_after": after, "watched_count": len(before),
               "files_unchanged": before == after, "error": error, "result": result,
               "focused_acceptance": complete, "phase_acceptance": False,
               "scope": "onlyH1focused test OR3file statics; no source edits/phase gate"}
    write_new(folder / "receipt.json", receipt)
    print(json.dumps({"receipt": str(folder / "receipt.json"), "complete": complete, "error": error}))
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
