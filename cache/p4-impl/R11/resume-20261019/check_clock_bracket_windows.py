"""One isolated Windows run of reviewed bracket and synchronous snapshot tests."""
from __future__ import annotations
import argparse
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
FILES = ("src/trader_domain/clock.py", "tests/unit/clock/test_offset_bracket.py",
         "tests/unit/clock/test_offset_snapshot.py")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_new(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def pins() -> dict[str, str]:
    return {name: sha((ROOT / name).read_bytes()) for name in FILES}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pins", required=True)
    args = parser.parse_args()
    pin_path = Path(args.pins).resolve(strict=True)
    assert pin_path.is_relative_to(ROOT) and not pin_path.is_symlink()
    pin_bytes = pin_path.read_bytes()
    reviewed = json.loads(pin_bytes)
    assert isinstance(reviewed, dict) and set(FILES) <= set(reviewed)
    expected = {name: reviewed[name] for name in FILES}
    assert all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) for x in expected.values())
    before = pins()
    assert before == expected, "reviewed pins differ; nothing run"
    folder = HERE / ("clock-bracket-windows-" + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    child = r'''
import hashlib, importlib, json, platform, sys
from pathlib import Path
root=Path.cwd();folder=Path(sys.argv[1]);expected=json.loads(sys.argv[2])
assert platform.python_version()=='3.14.6' and sys.platform=='win32'
assert sys.dont_write_bytecode and not Path(sys.pycache_prefix).exists()
assert Path(sys.pycache_prefix)==folder/'fresh-cache'
sys.path[:0]=[str(root/'src'),str(root)]
clock=importlib.import_module('trader_domain.clock')
origin=Path(clock.__file__).resolve()
assert origin==root/'src/trader_domain/clock.py'
assert hashlib.sha256(origin.read_bytes()).hexdigest()==expected['src/trader_domain/clock.py']
proof={'python':sys.version,'platform':sys.platform,'executable':sys.executable,
       'dont_write_bytecode':sys.dont_write_bytecode,'pycache_prefix':sys.pycache_prefix,
       'production':{'trader_domain.clock':{'path':str(origin),'sha256':expected['src/trader_domain/clock.py']}},
       'collected':[],'test_modules':{}}
def write_new(name,value):
    with (folder/name).open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,indent=2);stream.write('\n')
import pytest
class Proof:
    def pytest_collection_finish(self,session):
        from hypothesis import settings
        active=settings()
        assert active.max_examples==500 and active.derandomize and active.database is None and active.deadline is None
        proof['hypothesis']={'max_examples':active.max_examples,'derandomize':active.derandomize,
                            'database_none':active.database is None,'deadline_none':active.deadline is None}
        for item in session.items:
            path=Path(item.module.__file__).resolve();name=path.relative_to(root).as_posix()
            assert name in expected and name.startswith('tests/unit/clock/')
            digest=hashlib.sha256(path.read_bytes()).hexdigest();assert digest==expected[name]
            proof['test_modules'][name]={'path':str(path),'sha256':digest}
            proof['collected'].append(item.nodeid)
        assert set(proof['test_modules'])==set(expected)-{'src/trader_domain/clock.py'}
        assert proof['collected']
        write_new('collection.json',proof)
code=None
try:
    code=pytest.main(['-q','-p','no:cacheprovider','--basetemp='+str(folder/'tmp'),
                     '--junitxml='+str(folder/'tests.xml'),'-o','faulthandler_timeout=60',
                     'tests/unit/clock/test_offset_bracket.py','tests/unit/clock/test_offset_snapshot.py'],plugins=[Proof()])
finally:
    proof['pytest_exit']=None if code is None else int(code)
    proof['source_hashes_after']={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in expected}
    write_new('identity.json',proof)
assert proof['source_hashes_after']==expected
raise SystemExit(code)
'''
    with (folder / "child.py").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(child)
    command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-B", "-X",
               "pycache_prefix=" + str(folder / "fresh-cache"), str(folder / "child.py"),
               str(folder), json.dumps(expected)]
    receipt = {"schema": "clock-bracket-windows-focused-v1", "utc": datetime.now(UTC).isoformat(),
               "helper_sha256": sha(Path(__file__).read_bytes()), "before": before,
               "pins_sha256": sha(pin_bytes), "command": command,
               "scope": "New pure bracket and complete synchronous snapshot module only; no async deselection, no phase acceptance"}
    env = dict(os.environ, HYPOTHESIS_PROFILE="gate", PYTHONHASHSEED="1", PYTHONUTF8="1")
    done = None
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="backslashreplace", env=env, timeout=240, check=False)
        stdout, stderr = done.stdout, done.stderr
        receipt["exit"] = done.returncode
    except Exception as exc:
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc)}
        stdout = getattr(exc, "stdout", None) or ""
        stderr = getattr(exc, "stderr", None) or ""
    for name, raw in (("stdout.txt", stdout), ("stderr.txt", stderr)):
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="backslashreplace")
        with (folder / name).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(raw)
    receipt["after"] = pins()
    receipt["unchanged"] = receipt["after"] == before and pin_path.read_bytes() == pin_bytes
    counts = None
    identities = False
    try:
        tree = ET.parse(folder / "tests.xml")
        cases = list(tree.iter("testcase"))
        counts = {"tests": len(cases), **{key: len(tree.findall(".//" + tag)) for key, tag in
                  (("failures", "failure"), ("errors", "error"), ("skipped", "skipped"))}}
        identity = json.loads((folder / "identity.json").read_bytes())
        collection = json.loads((folder / "collection.json").read_bytes())
        xml_ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"]
                   for case in cases]
        identities = (len(set(identity["collected"])) == counts["tests"] > 0
                      and len(set(xml_ids)) == counts["tests"]
                      and sorted(xml_ids) == sorted(identity["collected"])
                      and identity["collected"] == collection["collected"]
                      and identity["source_hashes_after"] == expected
                      and identity["pytest_exit"] == 0)
    except Exception as exc:
        receipt["proof_error"] = {"type": type(exc).__name__, "message": str(exc)}
    receipt["counts"] = counts
    receipt["identities_complete"] = identities
    passed = bool(done is not None and done.returncode == 0 and receipt["unchanged"] and identities
                  and counts and counts["failures"] == counts["errors"] == counts["skipped"] == 0)
    receipt["passed"] = passed
    write_new(folder / "receipt.json", receipt)
    print(json.dumps({"receipt": str(folder / "receipt.json"), "passed": passed, "counts": counts}))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
